"""Decision layer: a finite-state machine that picks the robot's state for every camera frame.

Input: the percept dictionary from perception.py (lane, curve, cup and lot measurements; the neural networks recognize,
the color masks measure geometry) and the time in seconds. Output: Decision.update returns the state name. Beside it
the Decision object holds what control.py needs to turn that state into wheel speeds: avoid_action() and pass_side()
(swerve), stop_phase, park_phase, park_side, nudge, slide_time and lot_error (parking), leave_phase and back_error
(leaving the lot).
This module never computes a wheel speed. The full table of entry and exit conditions and the diagram are in
STATE_MACHINE.md (keep it in step with this file).

States by priority (1 = highest, as in STATE_MACHINE.md; within update_driving a close cup is checked before the lot):
    1 HALT                the run ends: recovery failed, a cup in the way of the swerve, parking done or failed
    2 OBSTACLE_AVOIDANCE  a cup close ahead: swerve around it on the inside of the oval (AVOID_PHASES)
    2 LINE_RECOVERY       the lane is lost: find_lane.py looks for it, drive.py runs it
    2 ROAD_RECOVERY       after the swerve: steer onto the lane until it is centered and aligned
    3 STOP                stop_only mode: wait in front of the cup until it is gone
    3 PARKING             armed and the lot near: on until beside it, turn to it, drive in, stop (PARK_PHASES)
    3 LEAVE_PARKING       a run started in the lot: back out into the lane, turn onto it (LEAVE_PHASES), or park again
    4 SLOW_DOWN           sharp curve, a cup ahead, or the lot ahead while armed: lane following with the speed capped
    5 ROAD_FOLLOWING      normal lane following
Not in this version: TURN_LEFT / TURN_RIGHT (intersection + sign, Tasks 3 and 4), STOP for a STOP sign.

Transitions in short:
    ROAD_FOLLOWING <-> SLOW_DOWN   p_sharp above SLOW_DOWN_ENTER, or a cup or the lot ahead; back below SLOW_DOWN_EXIT
                                   (hysteresis, so the state does not flicker at one threshold)
    ROAD_FOLLOWING, SLOW_DOWN -> OBSTACLE_AVOIDANCE   a cup within AVOID_CM for OBSTACLE_FRAMES steps in a row
    ROAD_FOLLOWING, SLOW_DOWN -> STOP                 the same cup in stop_only mode (within OBSTACLE_CM)
    ROAD_FOLLOWING, SLOW_DOWN -> PARKING              parking armed and the lot near for PARK_FRAMES steps
    OBSTACLE_AVOIDANCE -> ROAD_RECOVERY -> ROAD_FOLLOWING   the swerve ended on the lane, then it is centered
    any lane-following state -> LINE_RECOVERY         the lane is lost for LANE_LOST_TIMEOUT, or a swerve phase
                                                      misses its mark (HALT instead when line recovery is off)
    LINE_RECOVERY -> ROAD_FOLLOWING or HALT           reported back by drive.py (line_recovery_done)
    LEAVE_PARKING -> ROAD_FOLLOWING                   the lane is found after backing out and turning onto it
    LEAVE_PARKING -> PARKING                          park again: backed out and squared up, it checks the offset
    PARKING -> HALT                                   parked, or a mark was not found

Priority and one state per frame:
- update() runs only the handler of the current state, so there is exactly one state per frame. States that run for
  many frames (swerve, stop, parking, leaving) are sequences of phases, and a phase ends on a camera measurement or on
  its time limit (no encoders).
- HALT wins over everything and is never left. Battery low, a frozen camera, Ctrl-C and a missing lane at the start are
  checked in drive.py and end the run the same way.
- In ROAD_FOLLOWING, SLOW_DOWN and STOP the checks run in this order and the first hit returns: a close cup (swerve or
  stop), the lot (parking), the curve (SLOW_DOWN), the driving direction, the lane lost.
- LINE_RECOVERY and HALT are not updated here: drive.py runs the search and reports the result.
"""

import math

import config

ROAD_FOLLOWING = 'ROAD_FOLLOWING'
SLOW_DOWN = 'SLOW_DOWN'
OBSTACLE_AVOIDANCE = 'OBSTACLE_AVOIDANCE'
ROAD_RECOVERY = 'ROAD_RECOVERY'
LINE_RECOVERY = 'LINE_RECOVERY'
STOP = 'STOP'
PARKING = 'PARKING'
LEAVE_PARKING = 'LEAVE_PARKING'
HALT = 'HALT'
FOLLOWING = (ROAD_FOLLOWING, SLOW_DOWN)  # the states that follow the lane with the normal controller
AVOID_PHASES = ('brake', 'turn_out', 'arc', 'turn_in')  # the swerve, in this order
TURN_BACK = 'turn_back'  # extra phase: turn_in went past the lane, turn the other way
STOP_PHASES = ('brake', 'back', 'wait')  # standing in front of a cup: back up once if it is too close
PARK_PHASES = ('pass', 'brake', 'turn', 'align', 'center', 'enter')  # on until beside the lot, stand, turn to it,
                                                                    # square up, check the offset, drive in
SLIDE_PHASES = ('slide_turn', 'slide')  # extra phases between center and align: off the lot's center line, turn away
                                        # from the side to go to and back up, then square up and check again
LEAVE_PHASES = ('back', 'align', 'turn', 'square')  # out of the lot backwards, square to the line, turn onto the lane,
                                                    # square along it
PHASE_LIMITS = {'brake': config.AVOID_BRAKE, 'turn_out': config.TURN_OUT_MAX, 'arc': config.ARC_MAX,
                'turn_in': config.TURN_IN_MAX, TURN_BACK: config.TURN_BACK_MAX}  # seconds a phase may take


# --- what the camera shows, as yes/no tests (the networks recognize, the color masks measure) ---
# Positions: x -1 = left image edge, 0 = middle, 1 = right edge; rows 0 = top, 1 = bottom of the image.
# A red band is a tuple (x, lower edge row, pixels), see perception.py.

def sees_lane(percept):
    """True if the lane model's probability (0..1) for a visible lane is at least LANE_VISIBLE_THRESHOLD"""
    return percept['lane_visible'] >= config.LANE_VISIBLE_THRESHOLD


def band_cm(band):
    """Distance in cm to a red band (x, row, pixels) from its pixel count: CUP_SIZE_CM / sqrt(pixels), so a bigger band
    is closer. A band cut off by the image's bottom edge (its row at BAND_CUT_ROW or lower) is 0: right in front"""
    return 0.0 if band[1] >= config.BAND_CUT_ROW else config.CUP_SIZE_CM / math.sqrt(band[2])


def cup_ahead(percept):
    """The nearest red band in the robot's way (in the lane, or straight ahead: a close cup hides the lane), or None"""
    for band in percept['cup_bands']:  # nearest first
        if abs(band[0]) < config.CUP_DEAD_AHEAD or (sees_lane(percept)
                                                     and abs(band[0] - percept['lane_x']) < config.CUP_IN_LANE):
            return band
    return None


def cup_close(percept, cm=config.OBSTACLE_CM):
    """True if the obstacle model sees a cup and the nearest one in the way is within cm (the stop's or the swerve's).
    The distance comes from the mask band, because the model's own distance was wrong with people behind the cup"""
    cup = cup_ahead(percept)
    return (percept['cup_visible'] >= config.OBSTACLE_VISIBLE_THRESHOLD
            and cup is not None and band_cm(cup) <= cm)


def cup_near(percept):
    """True if a cup in the way is within APPROACH_CM (cup mask alone: the obstacle model misses far cups)"""
    cup = cup_ahead(percept)
    return cup is not None and band_cm(cup) <= config.APPROACH_CM


def cup_gone(percept):
    """True if no red band is within OBSTACLE_CLEAR_CM anywhere (the cup can hide the lane, so no lane needed)"""
    return all(band_cm(band) > config.OBSTACLE_CLEAR_CM for band in percept['cup_bands'])


def near_band(percept):
    """The nearest red band if it is within CUP_NEAR_CM, close enough to be the cup being passed, else None"""
    bands = percept['cup_bands']
    return bands[0] if bands and band_cm(bands[0]) <= config.CUP_NEAR_CM else None


def cup_left_view(last_x, band, toward):
    """True if the cup was last seen at the image edge away from the turn (|x| at least CUP_EDGE, toward -1 left or
    +1 right) and is gone now: the turn is at about 70-85 degrees"""
    return band is None and last_x is not None and -toward * last_x >= config.CUP_EDGE


def cup_beside_curve(band, toward):
    """True if the cup is in view on the side the curve bends to (or in front, x within 0.1): drive straight past it"""
    return band is not None and -toward * band[0] > -0.1


def cup_in_the_way(band):
    """True if a band is within ARC_STOP_CM and in the middle of the image (|x| below ARC_STOP_X) during the curve:
    stop rather than hit it"""
    return band is not None and band_cm(band) <= config.ARC_STOP_CM and abs(band[0]) < config.ARC_STOP_X


def reached_horizontal(angle, direction, early):
    """True if a turn (direction -1 left, +1 right) brought the lane edge ahead to within `early` degrees before
    horizontal (angle in degrees, 0 = horizontal). A window, not a limit: a line leaning the other way must not end
    the turn"""
    return angle is not None and 0 <= direction * angle <= early


def edge_left_view(last, angle, direction):
    """True if the lane edge, last seen within TURN_LOST degrees of horizontal, has left the image (gone, or another,
    steeper piece now: the angle jumped by more than TURN_JUMP degrees)"""
    return (reached_horizontal(last, direction, config.TURN_LOST)
            and (angle is None or direction * angle > direction * last + config.TURN_JUMP))


def lane_found(percept, centered=config.RECOVER_CENTERED):
    """True if the lane is seen within `centered` of the middle (|lane_x|, -1..1) and the robot points along it
    (two-line check: two tape lines about one lane width apart)"""
    return sees_lane(percept) and percept['lane_aligned'] and abs(percept['lane_x']) < centered


def lane_near(percept):
    """True if the lane model is sure (TURN_BACK_SURE) and sees the lane near the middle (|lane_x| below
    TURN_IN_CENTERED), without the two-line check (curves fail it)"""
    return percept['lane_visible'] >= config.TURN_BACK_SURE and abs(percept['lane_x']) < config.TURN_IN_CENTERED


def bends_our_way(percept, direction):
    """True if the curve model sees the lane bend the way the robot drives the oval ('cw' or 'ccw'): it is our lane.
    Needs gentle + sharp probability of at least 0.5 and |curve_dir| of at least DIRECTION_MIN_DIR"""
    probs, turn = percept['curve_probs'], percept['curve_dir']
    return (direction is not None and probs[1] + probs[2] >= 0.5 and abs(turn) >= config.DIRECTION_MIN_DIR
            and (turn > 0) == (direction == 'cw'))


def middle_row(angle):
    """Image row (0..1) of the far border at which a straight swerve turns in. Earlier (MIDDLE_ROWS low) when the robot
    crosses the lane steeply, because the long turn in rolls it on; later (high) when it comes in flat. Linear in the
    far border's tape angle between MIDDLE_ANGLES (degrees); TAPE_MIDDLE_ROW without an angle"""
    if angle is None:
        return config.TAPE_MIDDLE_ROW
    steep, flat = config.MIDDLE_ANGLES
    share = min(1.0, max(0.0, (abs(angle) - steep) / (flat - steep)))
    low, high = config.MIDDLE_ROWS
    return low + share * (high - low)


def line_angle(percept):
    """Angle in degrees of the lane line ahead once it is fully in view (its lowest tape row above LEAVE_LINE_ROW and
    flatter than LEAVE_LINE_ANGLE, because at the image's bottom edge the angle jumps), else None"""
    angle, row = percept['tape_angle'], percept['tape_row']
    if angle is None or not 0 < row <= config.LEAVE_LINE_ROW or abs(angle) >= config.LEAVE_LINE_ANGLE:
        return None
    return angle


def lot_seen(percept):
    """True if the yellow tape is there (mask) and the park model says it is the parking lot (probability 0..1 at least
    PARK_VISIBLE_THRESHOLD)"""
    return percept['lot'] is not None and percept['lot_visible'] >= config.PARK_VISIBLE_THRESHOLD


def lot_near(percept):
    """True if the lot is seen and its lowest tape row (0..1) is at PARK_NEAR_ROW or lower: the pass beside it starts"""
    return lot_seen(percept) and percept['lot'][1] >= config.PARK_NEAR_ROW


def lot_offset(percept):
    """Sideways offset of the robot from the lot's center line while it stands squared up in front of the lot: the
    lot's middle (park_mask.lot_middle, -1..1, > 0: the center line is to the right) minus its share from the lane edge's
    angle (PARK_MID_PER_DEG per degree). None while the lot is not seen from side to side"""
    lot = percept['lot']
    if lot is None or lot[4] is None:
        return None
    return lot[4] - config.PARK_MID_PER_DEG * (percept['tape_angle'] or 0.0)


def in_lot(percept):
    """True if the robot stands in the parking lot: the park model sees it, its tape reaches the image's bottom
    (row 0..1 at least PARK_INSIDE_ROW), and no lane is in view"""
    return (lot_seen(percept) and percept['lot'][1] >= config.PARK_INSIDE_ROW
            and percept['lane_visible'] < config.LANE_VISIBLE_THRESHOLD)


def curve_inside(percept):
    """'left' or 'right': the inside of the curve the curve model sees, or None on a straight (gentle + sharp
    probability below 0.5, or |curve_dir| below DIRECTION_MIN_DIR)"""
    probs, turn = percept['curve_probs'], percept['curve_dir']
    if probs[1] + probs[2] < 0.5 or abs(turn) < config.DIRECTION_MIN_DIR:
        return None
    return 'left' if turn < 0 else 'right'


def count(frames, condition):
    """Steps in a row with the condition true: frames + 1 while it holds, 0 as soon as it fails (a debounce)"""
    return frames + 1 if condition else 0


class Decision(object):
    """The state machine. update(percept, now) is called once per frame and returns the state; the other public
    attributes and methods tell control.py and drive.py the phase, the side and the direction to act on"""

    def __init__(self, stop_only=False, pass_side=None, line_recovery=False, park_armed=None):
        """stop_only: wait in front of a cup (STOP) instead of avoiding it.
        pass_side: 'left' or 'right' to fix the side; None takes the inside of the oval.
        line_recovery: find a lost lane again (LINE_RECOVERY) instead of ending the run (HALT).
        park_armed: a threading.Event the cockpit sets and clears while the robot drives: set, the robot parks at
        the next lot it sees (PARKING); None or clear, the lot is ignored."""
        self.park_armed = park_armed
        self.park_phase = PARK_PHASES[0]
        self.near_frames = 0      # steps in a row with the lot near (armed)
        self.halt_reason = None   # why PARKING ended the run
        self.park_side = 'left'   # where the lot is: the side the robot turns to
        self.lot_seen_at = None   # last time the lot's tape was in view while driving in
        self.nudge = 0            # squaring up: turn left (-1 one wheel, -2 both), right (+1, +2), 0 standing to look
        self.nudge_since = 0.0
        self.nudge_time = config.PARK_NUDGE[1]  # seconds of the next nudge: longer while nudges do not move the robot
        self.nudge_angle = None   # the angle when the last nudge started
        self.leave_phase = LEAVE_PHASES[0]
        self.line_under = False   # backing out: the lane's near line has come into view at the bottom
        self.leave_slow = False   # the turn onto the lane: a first trace of the lane is seen, turn slowly
        self.back_error = 0.0     # backing out: the lane line's angle in degrees, 0 until it is in view (+: turn right)
        self.repark = False       # a run started in the lot backs out and parks again instead of driving a lap
        self.lot_error = 0.0      # driving in: the lot's middle, -1..1, 0 while not seen side to side (+: turn right)
        self.slides = 0           # sideways corrections done in this park
        self.slide_side = 1       # the side a correction goes to: +1 right, -1 left
        self.offset = 0.0         # the offset that started the correction
        self.slide_time = 0.0     # seconds the correction backs up
        self.line_recovery = line_recovery
        self.stop_only = stop_only
        self.fixed_side = pass_side
        self.state = ROAD_FOLLOWING
        self.state_since = 0.0
        self.lost_since = None    # time the lane was last lost (short gaps are bridged)
        self.close_frames = 0     # steps in a row with a close cup
        self.clear_frames = 0     # steps in a row with the cup gone (STOP)
        self.centered_frames = 0  # steps in a row with the lane found (ROAD_RECOVERY)
        self.recover_seen_at = None  # last time the lane was seen in ROAD_RECOVERY (short gaps are held into the curve)
        self.direction = None     # 'cw' or 'ccw', from the first sharp curve, kept for the run
        self.sharp_steps = 0      # steps in a row with a sharp curve the same way: + right, - left
        # the swerve
        self.avoid_phase = AVOID_PHASES[0]
        self.phase_since = 0.0
        self.edge_angle = None    # last tape angle seen
        self.turn_cup_x = None    # last x of the cup in the turn out
        self.go_straight = False  # the curve is paused ('pass'): the cup is beside it, or it took long
        self.tape_under = False   # the lane's border has been under the robot's nose during the curve
        self.arc_turned = 0.0     # seconds the curve has actually curved (ARC_TURN_MIN)
        self.arc_last = 0.0       # time of the last step in the curve
        self.curve_side = None    # the inside of the curve the cup stands in, None on a straight
        self.cup_in_curve = False  # the cup stands in a curve bending toward the pass side
        self.crossed_at = None    # time the lane's border was crossed in the curve
        self.last_tape_row = 0.0  # tape_row at the last step of the curve, to see how fast the far border comes down
        self.far_angle = None     # last tape angle seen after the crossing: the far border's angle
        self.past_from = None     # the curve has ended: straight on until ARC_PAST after this time
        self.turn_lane_at = None  # last time the lane was seen in turn_in
        self.turn_unfound = False  # the turn in had a step without the lane found
        # the stop (stop_only)
        self.stop_phase = STOP_PHASES[0]
        self.backed = False       # backed up once in this stop

    def pass_side(self):
        """Side to pass a cup on: in a curve always its inside, else the inside of the oval, left until the
        direction is known (a fixed side from the constructor wins over both)"""
        if self.fixed_side:
            return self.fixed_side
        if self.curve_side:
            return self.curve_side
        return 'right' if self.direction == 'cw' else 'left'

    def avoid_action(self):
        """What the wheels do in this swerve phase: the phase, or 'pass' while the curve is paused"""
        return 'pass' if self.avoid_phase == 'arc' and self.go_straight else self.avoid_phase

    def enter(self, state, now):
        """Switches to a state at time now and resets the variables of its phases"""
        self.state, self.state_since = state, now
        if state == OBSTACLE_AVOIDANCE:
            self.avoid_phase, self.phase_since, self.edge_angle = AVOID_PHASES[0], now, None
            self.turn_cup_x, self.go_straight, self.tape_under = None, False, False
            self.turn_lane_at, self.cup_in_curve, self.crossed_at, self.past_from = None, False, None, None
            self.last_tape_row, self.turn_unfound, self.far_angle = 0.0, False, None
            self.curve_side = None  # decided at the end of the brake
        if state == STOP:
            self.stop_phase, self.phase_since, self.backed = STOP_PHASES[0], now, False
        if state == ROAD_RECOVERY:
            self.recover_seen_at = None
        if state == PARKING:
            self.park_phase, self.phase_since, self.edge_angle = PARK_PHASES[0], now, None
            self.slides, self.lot_error = 0, 0.0

    def short_gap(self, now):
        """True if ROAD_RECOVERY saw the lane within LANE_LOST_TIMEOUT seconds: a flicker, held into the curve like in
        following, not the search turn away from the pass side"""
        return self.recover_seen_at is not None and now - self.recover_seen_at <= config.LANE_LOST_TIMEOUT

    def lane_gone(self, now):
        """The lane is lost: find it again (LINE_RECOVERY), or end the run (HALT) without line recovery"""
        self.enter(LINE_RECOVERY if self.line_recovery else HALT, now)

    def line_recovery_done(self, found, now):
        """Called by drive.py when the search has ended: back to ROAD_FOLLOWING if the lane was found, else HALT.
        The driving direction is kept"""
        self.enter(ROAD_FOLLOWING if found else HALT, now)
        self.lost_since, self.close_frames = None, 0

    def update(self, percept, now):
        """Returns the state for this frame (now in seconds): runs the handler of the current state, which may switch
        it. LINE_RECOVERY and HALT have no handler: drive.py runs the search and reports back"""
        if self.state == OBSTACLE_AVOIDANCE:
            self.update_avoidance(percept, now)
        elif self.state == ROAD_RECOVERY:
            self.update_recovery(percept, now)
        elif self.state == PARKING:
            self.update_parking(percept, now)
        elif self.state == LEAVE_PARKING:
            self.update_leaving(percept, now)
        elif self.state not in (HALT, LINE_RECOVERY):  # those two: drive.py runs the search and reports back
            self.update_driving(percept, now)
        return self.state

    # --- ROAD_FOLLOWING, SLOW_DOWN, STOP ---

    def update_driving(self, percept, now):
        """Handler of ROAD_FOLLOWING, SLOW_DOWN and (stop_only) STOP, the states that drive on the lane.
        Entry: ROAD_FOLLOWING at the start (lane in view), after recovery, after a stop and after a curve; SLOW_DOWN
        from ROAD_FOLLOWING. Action: lane following (PD steering with curve feedforward), SLOW_DOWN with the speed
        capped at SPEED_SHARP. Checks, in this order, first hit returns:
        1. a close cup for OBSTACLE_FRAMES steps (within AVOID_CM, within OBSTACLE_CM in stop_only mode):
           -> OBSTACLE_AVOIDANCE, or -> STOP in stop_only mode (STOP stays until update_stop_only lets go);
        2. parking armed and the lot near for PARK_FRAMES steps -> PARKING;
        3. ROAD_FOLLOWING -> SLOW_DOWN when p_sharp > SLOW_DOWN_ENTER, a cup is within APPROACH_CM, or armed and the
           lot is seen; SLOW_DOWN -> ROAD_FOLLOWING when p_sharp < SLOW_DOWN_EXIT and none of those holds;
        4. the driving direction is learned while it is unknown;
        5. the lane lost for LANE_LOST_TIMEOUT -> LINE_RECOVERY (HALT without line recovery)"""
        trigger = config.OBSTACLE_CM if self.stop_only else config.AVOID_CM  # the swerve starts closer than the stop
        self.close_frames = count(self.close_frames, cup_close(percept, trigger))
        if self.stop_only:
            self.update_stop_only(percept, now)
            if self.state == STOP:
                return
        elif self.close_frames >= config.OBSTACLE_FRAMES:
            self.enter(OBSTACLE_AVOIDANCE, now)
            return
        armed = self.armed()
        self.near_frames = count(self.near_frames, armed and lot_near(percept))
        if self.near_frames >= config.PARK_FRAMES:
            self.near_frames = 0
            self.park_side = 'left' if percept['lot'][0] < 0 else 'right'
            self.enter(PARKING, now)
            return
        p_sharp, near = percept['curve_probs'][2], cup_near(percept) or (armed and lot_seen(percept))
        if self.state == ROAD_FOLLOWING and (p_sharp > config.SLOW_DOWN_ENTER or near):
            self.enter(SLOW_DOWN, now)
        elif self.state == SLOW_DOWN and p_sharp < config.SLOW_DOWN_EXIT and not near:
            self.enter(ROAD_FOLLOWING, now)
        if self.direction is None:
            self.learn_direction(percept)
        self.watch_lane(percept, now)

    def watch_lane(self, percept, now):
        """A short lane gap keeps the last steering; a longer one (LANE_LOST_TIMEOUT): the lane is lost.
        drive.py starts only with the lane in sight, so one weak first frame cannot end the run here"""
        if sees_lane(percept):
            self.lost_since = None
        elif self.lost_since is None:
            self.lost_since = now
        elif now - self.lost_since >= config.LANE_LOST_TIMEOUT:
            self.lane_gone(now)

    def armed(self):
        """True while the cockpit's "Park at next lot" is on"""
        return self.park_armed is not None and self.park_armed.is_set()

    def learn_direction(self, percept):
        """Sets the driving direction at the first sharp curve: on an oval all curves bend the same way, right = cw.
        Needs DIRECTION_FRAMES steps in a row with p_sharp at least DIRECTION_SHARP and |curve_dir| at least
        DIRECTION_MIN_DIR, all bending the same way"""
        turn = percept['curve_dir']
        if percept['curve_probs'][2] < config.DIRECTION_SHARP or abs(turn) < config.DIRECTION_MIN_DIR:
            self.sharp_steps = 0
            return
        sign = 1 if turn > 0 else -1
        self.sharp_steps = self.sharp_steps + sign if self.sharp_steps * sign >= 0 else sign
        if abs(self.sharp_steps) >= config.DIRECTION_FRAMES:
            self.direction = 'cw' if sign > 0 else 'ccw'

    def update_stop_only(self, percept, now):
        """Handler of STOP (stop_only mode). Entry: a close cup for OBSTACLE_FRAMES steps from ROAD_FOLLOWING or
        SLOW_DOWN. Action: update_stop runs the brake, wait and back phases. Exit: no band within OBSTACLE_CLEAR_CM
        anywhere and the lane in sight for OBSTACLE_CLEAR_FRAMES steps (a hand in front of the camera hides both)
        -> ROAD_FOLLOWING"""
        self.clear_frames = count(self.clear_frames, cup_gone(percept) and sees_lane(percept))
        if self.state == STOP and self.clear_frames >= config.OBSTACLE_CLEAR_FRAMES:
            self.enter(ROAD_FOLLOWING, now)
        elif self.state != STOP and self.close_frames >= config.OBSTACLE_FRAMES:
            self.enter(STOP, now)
        if self.state == STOP:
            self.update_stop(percept, now)
            self.lost_since = None  # standing still is not losing the lane

    def update_stop(self, percept, now):
        """Phases of STOP. brake: a short reverse pulse (BRAKE) so the robot does not roll on; wait: motors off.
        Once per stop, if the nearest band is closer than BACKUP_CM, back: slowly backwards until it is further than
        BACKUP_TARGET_CM or BACKUP_MAX seconds have passed, then wait again"""
        bands = percept['cup_bands']
        cm = band_cm(bands[0]) if bands else float('inf')
        elapsed = now - self.phase_since
        if self.stop_phase == 'brake' and elapsed >= config.BRAKE[1]:
            self.stop_phase, self.phase_since = 'wait', now
        elif self.stop_phase == 'wait' and not self.backed and cm <= config.BACKUP_CM:
            self.stop_phase, self.phase_since, self.backed = 'back', now, True
        elif self.stop_phase == 'back' and (cm > config.BACKUP_TARGET_CM or elapsed >= config.BACKUP_MAX):
            self.stop_phase, self.phase_since = 'wait', now

    # --- PARKING ---
    # Parking is a sequence of phases (PARK_PHASES). Each ends on a camera measurement or its time limit:
    #   pass   lane following at SPEED_SHARP for PARK_PASS[side] seconds, so the robot ends up beside the lot. The time
    #          is a measured, side-dependent constant: the lot slides out of view at the side while the robot passes.
    #   brake  stand still for AVOID_BRAKE (control adds a reverse pulse), so the turn starts from standstill.
    #   turn   one move in place toward the lot at a steady speed (PARK_TURN_SPEED, after a kick). It ends when the lane
    #          edge ahead is within PARK_TURN_EARLY degrees before horizontal (the robot rolls on 11-14 degrees after
    #          the motors stop) or the edge has just left the image; PARK_TURN_MAX seconds without it: HALT.
    #   align  nudges, short turns in place with standing still between them so the angle is read without motion
    #          and camera lag, until the edge ahead is within PARK_ALIGN_DEG of horizontal (the robot then faces the
    #          lot at a right angle to the lane) or PARK_ALIGN_MAX has passed. The lot must be in view, else HALT:
    #          the robot never drives in blind.
    #   center standing still, the offset from the lot's center line (lot_offset). Within PARK_CENTERED, or after
    #          PARK_SLIDES corrections: enter; the lot not in view: HALT. Else a sideways correction (SLIDE_PHASES):
    #            slide_turn  nudges until the edge ahead is PARK_SLIDE_DEG off horizontal, turned away from the side
    #                        to go to (to go right the robot turns left, so backing up moves it right)
    #            slide       straight backwards for offset * PARK_SLIDE_PER_X / sin(angle) seconds, then a brake
    #                        pulse; then align (square up again) and center (check again)
    #   enter  slowly forward (PARK_SPEED), steering on the lot's middle all the way in (lot_error), straight on while
    #          the lot is not seen from side to side. Ends with HALT 'parked' when the lot's highest tape row (the top
    #          of the P) comes down to PARK_STOP_TOP; HALT when the lot is out of view for PARK_LOST or PARK_ENTER_MAX
    #          has passed.

    def update_parking(self, percept, now):
        """Handler of PARKING. Entry: armed, and the lot near for PARK_FRAMES steps (update_driving); park_side is the
        side of the lot's x. Action: the phases described above. Exits: disarmed in the pass -> ROAD_FOLLOWING (once
        the pass is over only a stop cancels); a cup within AVOID_CM in the pass -> HALT (never swerve at the lot);
        lane lost in the pass, a turn or align that fails, the lot lost, or 'parked' -> HALT with halt_reason"""
        if self.park_phase == 'pass' and not self.armed():
            self.enter(ROAD_FOLLOWING, now)
            return
        elapsed, phase = now - self.phase_since, self.park_phase
        if phase == 'pass':
            if cup_close(percept, config.AVOID_CM):
                self.park_halt('a cup in the way of parking', now)
                return
            self.watch_lane(percept, now)
            if self.state == LINE_RECOVERY:  # back on the lane, a new pass would start from the wrong place
                self.park_halt('parking: lane lost in the pass beside the lot', now)
            elif self.state == PARKING and elapsed >= config.PARK_PASS[self.park_side]:
                self.next_park_phase(now)
        elif phase == 'brake':
            if elapsed >= config.AVOID_BRAKE:
                self.next_park_phase(now)
        elif phase == 'turn':
            toward = -1 if self.park_side == 'left' else 1
            angle = percept['tape_angle']
            if reached_horizontal(angle, toward, config.PARK_TURN_EARLY) or edge_left_view(self.edge_angle, angle, toward):
                self.start_square_up(now)
                self.next_park_phase(now)
            elif elapsed >= config.PARK_TURN_MAX:
                self.park_halt('parking: the turn did not find the lane edge', now)
            self.edge_angle = angle
        elif phase == 'align':
            if self.square_up(percept['tape_angle'], elapsed, now):
                if percept['lot'] is None:  # never drive in blind
                    self.park_halt('parking: the lot is not in view after the turn', now)
                else:
                    self.next_park_phase(now)
        elif phase == 'center':
            if percept['lot'] is None:  # never drive in blind
                self.park_halt('parking: the lot is not in view in front of it', now)
            else:
                self.center(lot_offset(percept), now)
        elif phase == 'slide_turn':
            angle = percept['tape_angle']
            if angle is None:  # no lane edge to turn by: no more corrections, look at the lot and drive in
                self.slides = config.PARK_SLIDES
                self.park_phase, self.phase_since = 'center', now
            elif self.square_up(angle - self.slide_side * config.PARK_SLIDE_DEG, elapsed, now):
                turned = math.radians(abs(angle))  # the angle reached, read standing still
                # backing up at a shallow angle would go far back for little sideways: then square up and look again
                sideways = abs(self.offset) * config.PARK_SLIDE_PER_X / math.sin(turned) if abs(angle) >= 10.0 else 0.0
                self.slide_time = min(config.PARK_SLIDE_MAX, sideways)
                self.park_phase, self.phase_since = 'slide', now
        elif phase == 'slide':
            if elapsed >= self.slide_time + config.BRAKE[1]:  # backed up, and the brake pulse is over
                self.start_square_up(now)
                self.park_phase, self.phase_since = 'align', now
        else:  # enter: steer on the lot's middle, straight on while the lot is not seen from side to side
            lot = percept['lot']
            self.lot_error = lot[4] if lot is not None and lot[4] is not None else 0.0
            if lot_seen(percept):  # the park model too: a stray yellow spot must not end the park
                self.lot_seen_at = now
            if lot_seen(percept) and lot[3] >= config.PARK_STOP_TOP:
                self.park_halt('parked', now)
            elif now - self.lot_seen_at >= config.PARK_LOST:
                self.park_halt('parking: lost the lot while driving in', now)
            elif elapsed >= config.PARK_ENTER_MAX:
                self.park_halt('parking: the P did not come near', now)

    def center(self, offset, now):
        """Phase center: drive in when the offset from the lot's center line (lot_offset; None: not measured) is
        within PARK_CENTERED or PARK_SLIDES corrections are used up; else start a sideways correction toward it"""
        if offset is None or abs(offset) <= config.PARK_CENTERED or self.slides >= config.PARK_SLIDES:
            self.lot_seen_at = now
            self.park_phase, self.phase_since = 'enter', now
            return
        self.slides += 1
        self.offset, self.slide_side = offset, (1 if offset > 0 else -1)
        self.start_square_up(now)
        self.park_phase, self.phase_since = 'slide_turn', now

    def start_square_up(self, now):
        """Resets the nudge state before a squaring-up phase (parking align, leaving align and square)"""
        self.nudge, self.nudge_since, self.nudge_time, self.nudge_angle = 0, now, config.PARK_NUDGE[1], None

    def square_up(self, angle, elapsed, now):
        """Small turns in place until the lane edge ahead is within PARK_ALIGN_DEG of horizontal: the robot then
        stands at a right angle to the lane, facing the lot. Each nudge is followed by standing still (PARK_NUDGE_WAIT),
        so the angle is read without the motion and the camera lag. A tilted edge (angle > 0) needs a turn right.
        Sets self.nudge (-2, -1, 0, 1, 2) for control.py; a nudge that did not move the angle makes the next one longer.
        Returns True when the angle is small enough (or None, or PARK_ALIGN_MAX seconds are used up)"""
        if self.nudge and now - self.nudge_since >= self.nudge_time:
            self.nudge, self.nudge_since = 0, now
        elif not self.nudge and now - self.nudge_since >= config.PARK_NUDGE_WAIT:
            if angle is None or abs(angle) <= config.PARK_ALIGN_DEG or elapsed >= config.PARK_ALIGN_MAX:
                return True
            size = 2 if abs(angle) > config.PARK_FINE_DEG else 1  # far off: both wheels, near: one
            stuck, step, longest = config.PARK_NUDGE_LONGER
            moved = self.nudge_angle is None or abs(angle - self.nudge_angle) >= stuck
            self.nudge_time = config.PARK_NUDGE[1] if moved else min(longest, self.nudge_time + step)
            self.nudge, self.nudge_since, self.nudge_angle = (size if angle > 0 else -size), now, angle
        return False

    # --- LEAVE_PARKING ---
    # Leaving the lot is a sequence of phases (LEAVE_PHASES), each ending on a camera measurement or its time limit:
    #   back    straight backwards, steered on the lane line's angle (back_error) once it is in view. Ends when the
    #           lane's near line, which comes into view at the bottom, is up at LEAVE_LANE_ROW: the robot stands in
    #           the lane's middle. LEAVE_BACK_MAX seconds without it: HALT.
    #   align   a forward brake pulse (control), then nudges (square_up) until that line is within PARK_ALIGN_DEG
    #           of horizontal. Crossing the lot's tape turns the robot 7-16 degrees, so it is squared up again.
    #   turn    in place toward the driving direction (clockwise: right, the lot is on the left of the lap). Fast
    #           (TURN_BACK_SPEED) until the lane model first sees a hint of the lane (LEAVE_SLOW_HINT), then at
    #           TURN_SPEED, because the fast turn rolls on 5-13 degrees. Ends when the lane model reaches
    #           LEAVE_LANE_HINT after LEAVE_TURN_MIN (facing out of the lot it sees no lane); LEAVE_TURN_MAX: lane lost.
    #   square  nudges on lane_x (times LEAVE_X_DEG, as degrees) until lane following can take over. Ends when the
    #           lane is found within LEAVE_ALIGN_X, or after LEAVE_SQUARE_MAX seconds: lane following steers on.

    def leave_lot(self, direction, now):
        """Called by drive.py at the start of a run in the lot: direction 'cw' or 'ccw' is the way round the lap;
        'park' backs out and parks again (the retry of a park that stands off the lot's center line)"""
        self.repark = direction == 'park'
        self.direction = None if self.repark else direction
        self.leave_phase, self.line_under, self.leave_slow = LEAVE_PHASES[0], False, False
        self.back_error = 0.0
        self.enter(LEAVE_PARKING, now)
        self.phase_since = now

    def update_leaving(self, percept, now):
        """Handler of LEAVE_PARKING. Entry: leave_lot, called by drive.py when a run starts in the lot (in_lot). Action:
        the phases described above. Exits: square done or timed out -> ROAD_FOLLOWING; park again: align done ->
        PARKING (phase center); back out for LEAVE_BACK_MAX without the lane line -> HALT; turn longer than
        LEAVE_TURN_MAX -> LINE_RECOVERY (HALT without line recovery)"""
        elapsed, row = now - self.phase_since, percept['tape_row']
        if self.leave_phase == 'back':
            self.back_error = line_angle(percept) or 0.0  # straight back until the lane line is in view
            self.line_under = self.line_under or row >= config.TAPE_PAST_ROW
            if self.line_under and 0 < row <= config.LEAVE_LANE_ROW:
                self.leave_phase, self.phase_since = 'align', now
                self.start_square_up(now)
            elif elapsed >= config.LEAVE_BACK_MAX:
                self.park_halt('leaving: the lane line did not come into view', now)
        elif self.leave_phase == 'align':
            if self.square_up(percept['tape_angle'], elapsed, now):
                if self.repark:  # in front of the lot, squared up: check the offset and drive in again
                    self.enter(PARKING, now)
                    self.park_phase = 'center'
                else:
                    self.leave_phase, self.phase_since = 'turn', now
        elif self.leave_phase == 'turn':
            self.leave_slow = self.leave_slow or percept['lane_visible'] >= config.LEAVE_SLOW_HINT
            if elapsed >= config.LEAVE_TURN_MIN and percept['lane_visible'] >= config.LEAVE_LANE_HINT:
                self.leave_phase, self.phase_since = 'square', now
                self.start_square_up(now)
            elif elapsed >= config.LEAVE_TURN_MAX:
                self.lane_gone(now)
        else:  # square: lane_x as an angle; without the lane: short of it while the near line is still ahead, else past
            onward = 10.0 if self.direction == 'cw' else -10.0  # a fixed error above PARK_ALIGN_DEG: keep nudging
            if sees_lane(percept):
                error = config.LEAVE_X_DEG * percept['lane_x']
            else:
                error = onward if line_angle(percept) is not None else -onward
            if self.square_up(error, elapsed, now) and lane_found(percept, config.LEAVE_ALIGN_X):
                # ROAD_FOLLOWING, not ROAD_RECOVERY: without the lane that state turns away from the pass side, which
                # takes the lane the wrong way round here
                self.lost_since = None
                self.enter(ROAD_FOLLOWING, now)
            elif elapsed >= config.LEAVE_SQUARE_MAX:
                self.lost_since = None
                self.enter(ROAD_FOLLOWING, now)  # as it stands: lane following steers on

    def next_park_phase(self, now):
        """Moves PARKING on to the next phase of PARK_PHASES"""
        self.park_phase, self.phase_since = PARK_PHASES[PARK_PHASES.index(self.park_phase) + 1], now

    def park_halt(self, reason, now):
        """Ends the run with HALT; reason is shown in the cockpit (drive.py halt_reason)"""
        self.halt_reason = reason
        self.enter(HALT, now)

    # --- ROAD_RECOVERY ---

    def update_recovery(self, percept, now):
        """Handler of ROAD_RECOVERY. Entry: the swerve ended (turn_in or turn_back found the lane). Action: with the
        lane in view normal steering brings the robot back to the middle (the swerve can end off-center); without it,
        slowly forward and gently away from the pass side (control.recover). Exits: the lane found (aligned, within
        RECOVER_CENTERED) for RECOVER_FRAMES steps in a row -> ROAD_FOLLOWING (a distant or crosswise lane does not
        count); a cup close ahead for OBSTACLE_FRAMES steps (the swerve did not get past it) -> OBSTACLE_AVOIDANCE, a
        new swerve; RECOVER_TIMEOUT seconds without success -> LINE_RECOVERY (HALT without line recovery)"""
        self.close_frames = count(self.close_frames, cup_close(percept, config.AVOID_CM))
        if self.close_frames >= config.OBSTACLE_FRAMES:
            self.enter(OBSTACLE_AVOIDANCE, now)
            return
        self.centered_frames = count(self.centered_frames, lane_found(percept))
        if sees_lane(percept):
            self.recover_seen_at = now
        if self.centered_frames >= config.RECOVER_FRAMES:
            self.lost_since, self.close_frames = None, 0
            self.enter(ROAD_FOLLOWING, now)
        elif now - self.state_since > config.RECOVER_TIMEOUT:
            self.lane_gone(now)

    # --- OBSTACLE_AVOIDANCE: each phase ends on a camera mark (no encoders), or after its time limit ---
    # The swerve (AVOID_PHASES), passing on the left; passing on the right is mirrored. Each phase ends on a camera
    # measurement; when it reaches its time limit (PHASE_LIMITS) the mark was not seen and lane_gone is called, because
    # the robot must not drive on blind.
    #   brake      stand still for AVOID_BRAKE (control adds a reverse pulse), so the turn does not start while the
    #              robot rolls. At its end the curve model decides whether the cup stands in a curve (curve_side,
    #              cup_in_curve), which sets the pass side and the end marks of the arc.
    #   turn_out   turn in place toward the pass side, about 90 degrees. Ends when the cup has left the image sideways
    #              (cup_left_view); without a cup in view, when the lane edge ahead is within TURN_EARLY degrees before
    #              horizontal or has just left the image after being within TURN_LOST degrees of horizontal.
    #   arc        curve away from the pass side around the cup (ARC_WHEELS); 'pass' drives straight while the cup is
    #              beside the curve. Ends on the first of: the lane's border crossed (lowest tape row reached
    #              TAPE_UNDER_ROW, then back above TAPE_PAST_ROW), the lane found, the edge ahead horizontal (facing
    #              the lane). Then straight on until the far border is as near as from the lane's middle (middle_row),
    #              or ARC_PAST after the crossing at the latest. On a straight the arc may end only after ARC_TURN_MIN
    #              seconds of curving, about 90 degrees; before that a line ahead is another one.
    #   turn_in    turn in place toward the pass side again until the lane is found (lane_found, within
    #              TURN_IN_CENTERED), or seen sure and bending our way. Then the state is ROAD_RECOVERY.
    #   turn_back  extra phase: the lane was seen in turn_in and lost for TURN_PAST, so the robot turned past it. Turn
    #              the other way until the lane model is sure and the lane near the middle (lane_near).

    def update_avoidance(self, percept, now):
        """Handler of OBSTACLE_AVOIDANCE. Entry: a cup within AVOID_CM for OBSTACLE_FRAMES steps (update_driving or
        update_recovery). Action: the phases described above, one per frame; the lane-lost rule is ignored. Exits:
        turn_in or turn_back done -> ROAD_RECOVERY; a phase longer than its limit -> LINE_RECOVERY (HALT without line
        recovery); during the arc a band within ARC_STOP_CM and ARC_STOP_X of the middle -> HALT.
        Passing on the left (right is mirrored): stand still; turn left about 90 degrees; curve right around the cup
        until about 90 degrees back and facing the lane; turn left until the lane is found, along it"""
        phase, elapsed = self.avoid_phase, now - self.phase_since
        toward = -1 if self.pass_side() == 'left' else 1  # turn direction toward the pass side
        done = {'brake': self.brake_done, 'turn_out': self.turn_out_done, 'arc': self.arc_done,
                'turn_in': self.turn_in_done, TURN_BACK: self.turn_back_done}[phase](percept, now, elapsed, toward)
        if self.state != OBSTACLE_AVOIDANCE or self.avoid_phase != phase:  # the phase itself switched (HALT, TURN_BACK)
            return
        if done and phase in ('turn_in', TURN_BACK):
            self.centered_frames = self.close_frames = 0  # the cup that started this swerve does not count again
            self.enter(ROAD_RECOVERY, now)
        elif done:
            if phase == 'brake':  # standing still before the turn: the curve model sees where the cup stands
                self.curve_side = curve_inside(percept)
                self.cup_in_curve = self.curve_side is not None and self.pass_side() == self.curve_side
            self.avoid_phase = AVOID_PHASES[AVOID_PHASES.index(phase) + 1]
            self.phase_since = self.arc_last = now
            self.arc_turned = 0.0
        elif elapsed >= PHASE_LIMITS[phase]:
            self.lane_gone(now)  # a stall, or the mark was not seen: do not drive on blind

    def brake_done(self, percept, now, elapsed, toward):
        """brake ends on time: AVOID_BRAKE seconds standing still"""
        return elapsed >= config.AVOID_BRAKE

    def turn_out_done(self, percept, now, elapsed, toward):
        """The cup has left the image sideways, or without a cup: the lane edge looks horizontal or left the image"""
        angle, band = percept['tape_angle'], near_band(percept)
        done = cup_left_view(self.turn_cup_x, band, toward) or (band is None and (
            reached_horizontal(angle, toward, config.TURN_EARLY) or edge_left_view(self.edge_angle, angle, toward)))
        self.edge_angle = angle
        if band is not None:
            self.turn_cup_x = band[0]
        return done

    def arc_done(self, percept, now, elapsed, toward):
        """True when the curve around the cup is over and the turn in may start. The curve ends when the lane's border
        was crossed, the lane is found, or the edge ahead looks horizontal or has left the image; then straight on
        until the far border comes as near as from the lane's middle (middle_row), at most ARC_PAST after the border
        crossing; in a curve ARC_PAST_CURVE after it, and not at all with the far line ahead (in a curve neither the
        far border mark nor an edge leaving the image counts: both turn in on the edge).
        On a straight only after about 90 degrees of curve (ARC_TURN_MIN: before that a line ahead is another one) or
        once the crossing brought the far border that near; with the cup in a curve bending toward the pass side the
        road comes back early, so the earlier marks count. A band within ARC_STOP_CM in the middle -> HALT"""
        angle, band = percept['tape_angle'], near_band(percept)
        if cup_in_the_way(band):
            self.enter(HALT, now)
            return False
        past = config.ARC_PAST_CURVE if self.cup_in_curve else config.ARC_PAST
        under = percept['tape_row'] >= config.TAPE_UNDER_ROW
        self.tape_under = self.tape_under or (under and elapsed >= config.ARC_MIN)  # at the start it is the old lane
        crossed = self.tape_under and percept['tape_row'] < config.TAPE_PAST_ROW
        if crossed and self.crossed_at is None:
            self.crossed_at = now
        row = percept['tape_row']
        coming = row + max(0.0, row - self.last_tape_row)  # where the far border will be one step on
        self.last_tape_row = row
        if self.crossed_at is not None and percept['tape_angle'] is not None:
            self.far_angle = percept['tape_angle']
        middle = (not self.cup_in_curve and self.crossed_at is not None  # straights only: in a curve too early
                  and coming >= middle_row(self.far_angle))  # far border near
        if self.past_from is not None:
            return middle or now - self.past_from >= past
        if not self.go_straight:  # the wheels curved since the last step
            self.arc_turned += now - self.arc_last
        self.arc_last = now
        turned = self.arc_turned >= config.ARC_TURN_MIN
        self.go_straight = cup_beside_curve(band, toward) or (
            elapsed >= config.ARC_STRAIGHT_AFTER and (turned or self.cup_in_curve))
        lane = lane_found(percept, config.TURN_IN_CENTERED)
        ahead = reached_horizontal(angle, -toward, config.ARC_EARLY)
        facing = ahead or edge_left_view(self.edge_angle, angle, -toward)
        self.edge_angle = angle
        if self.cup_in_curve:  # an edge leaving the image is the near border under the nose: wait for the crossing
            ended = crossed or (lane and elapsed >= config.ARC_LANE_MIN) or (ahead and elapsed >= config.ARC_MIN)
        else:
            ended = middle or (turned and (crossed or lane or facing))  # crossed into the lane's middle: done
        if ended and ahead and self.cup_in_curve:
            return True  # in a curve the far line is ahead: the robot is in the lane already
        if ended:
            self.past_from = now if self.crossed_at is None else self.crossed_at  # counted from the border
            self.go_straight = True
            return middle or now - self.past_from >= past
        return False

    def turn_in_done(self, percept, now, elapsed, toward):
        """True when the lane is found along it, or seen sure and bending our way. Not before TURN_IN_MIN seconds,
        unless the lane was lost for a step and is found again. Lost again after it was seen (for TURN_PAST seconds,
        after TURN_IN_MIN): the robot turned past it and switches to turn_back"""
        if sees_lane(percept):
            self.turn_lane_at = now
        elif (self.turn_lane_at is not None and elapsed >= config.TURN_IN_MIN
              and now - self.turn_lane_at >= config.TURN_PAST):
            self.avoid_phase, self.phase_since = TURN_BACK, now
            return False
        found = lane_found(percept, config.TURN_IN_CENTERED)
        # at the start the lane can look found while the robot crosses it at an angle: then only after TURN_IN_MIN;
        # found again after a step without it, the turn ends at once instead of turning past it
        if found and self.turn_unfound:
            return True
        self.turn_unfound = self.turn_unfound or not found
        return elapsed >= config.TURN_IN_MIN and (found or (lane_near(percept) and bends_our_way(percept, self.direction)))

    def turn_back_done(self, percept, now, elapsed, toward):
        """The lane is just behind the turn, so the first lane near the middle is the right one"""
        return lane_near(percept)
