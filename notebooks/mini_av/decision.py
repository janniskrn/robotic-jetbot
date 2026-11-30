"""Decision: the state machine (Task 6). Picks the robot's state from what perception sees.

States, highest priority first (table and diagram: STATE_MACHINE.md, keep it in step with this file):
    HALT                the run ends (recovery failed, a cup in the way of the swerve)
    OBSTACLE_AVOIDANCE  a cup close ahead: swerve around it on the inside of the oval (AVOID_PHASES)
    LINE_RECOVERY       the lane is lost: find_lane.py looks for it, drive.py runs it
    ROAD_RECOVERY       after the swerve: steer onto the lane until it is centered and aligned
    LEAVE_PARKING       a run started in the lot: back out into the lane, turn onto it (LEAVE_PHASES)
    PARKING             armed and the lot near: on until beside it, turn to it, drive in, stop (PARK_PHASES)
    STOP                stop_only mode: wait in front of the cup until it is gone
    SLOW_DOWN           sharp curve, a cup ahead, or the lot ahead while armed: lane following with the speed capped
    ROAD_FOLLOWING      normal lane following
Planned: TURN_LEFT / TURN_RIGHT (intersection + sign), STOP for a STOP sign.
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
AVOID_PHASES = ('brake', 'turn_out', 'arc', 'turn_in')  # the swerve (AVOID3), in this order
TURN_BACK = 'turn_back'  # extra phase: turn_in went past the lane, turn the other way (TURN1)
STOP_PHASES = ('brake', 'back', 'wait')  # standing in front of a cup: back up once if it is too close
PARK_PHASES = ('pass', 'brake', 'turn', 'align', 'enter')  # on until beside the lot, stand, turn to it, square up,
                                                          # drive in (PARK1, PARK3, PARK4)
# off-center after squaring up, the phases turn_back and shift run between align and turn (PARK7); next_park_phase
# only steps through PARK_PHASES
LEAVE_PHASES = ('back', 'align', 'turn', 'square')  # out of the lot backwards, square to the line, turn onto the lane,
                                                    # square along it (PARK6, PARK15, PARK21)
PHASE_LIMITS = {'brake': config.AVOID_BRAKE, 'turn_out': config.TURN_OUT_MAX, 'arc': config.ARC_MAX,
                'turn_in': config.TURN_IN_MAX, TURN_BACK: config.TURN_BACK_MAX}  # seconds before the lane counts as lost


# --- what the camera shows, as yes/no tests (HYBRID: the models recognize, the color masks measure) ---

def sees_lane(percept):
    return percept['lane_visible'] >= config.LANE_VISIBLE_THRESHOLD


def band_cm(band):
    """Distance in cm to a red band (x, row, pixels) from its size (OBST9). Cut off by the image edge: 0, right in front"""
    return 0.0 if band[1] >= config.BAND_CUT_ROW else config.CUP_SIZE_CM / math.sqrt(band[2])


def cup_ahead(percept):
    """The nearest red band in the robot's way (in the lane, or straight ahead: a close cup hides the lane), or None"""
    for band in percept['cup_bands']:  # nearest first
        if abs(band[0]) < config.CUP_DEAD_AHEAD or (sees_lane(percept)
                                                     and abs(band[0] - percept['lane_x']) < config.CUP_IN_LANE):
            return band
    return None


def cup_close(percept, cm=config.OBSTACLE_CM):
    """True if the obstacle model sees a cup and the nearest one in the way is within cm (the stop's or the swerve's)"""
    cup = cup_ahead(percept)
    return (percept['cup_visible'] >= config.OBSTACLE_VISIBLE_THRESHOLD
            and cup is not None and band_cm(cup) <= cm)


def cup_near(percept):
    """True if a cup in the way is within the approach distance (cup mask alone: the model misses far cups, OBST8)"""
    cup = cup_ahead(percept)
    return cup is not None and band_cm(cup) <= config.APPROACH_CM


def cup_gone(percept):
    """True if no red band is within the clear distance anywhere (the cup can hide the lane, so no lane needed)"""
    return all(band_cm(band) > config.OBSTACLE_CLEAR_CM for band in percept['cup_bands'])


def near_band(percept):
    """The nearest red band close enough to be the cup being passed, or None"""
    bands = percept['cup_bands']
    return bands[0] if bands and band_cm(bands[0]) <= config.CUP_NEAR_CM else None


def cup_left_view(last_x, band, toward):
    """True if the cup was last seen at the image edge away from the turn and is gone now: about 70-85 degrees turned"""
    return band is None and last_x is not None and -toward * last_x >= config.CUP_EDGE


def cup_beside_curve(band, toward):
    """True if the cup is in view on the side the curve bends to (or in front): drive straight past it first"""
    return band is not None and -toward * band[0] > -0.1


def cup_in_the_way(band):
    """True if a band is very close in the middle of the image during the curve: stop rather than hit it"""
    return band is not None and band_cm(band) <= config.ARC_STOP_CM and abs(band[0]) < config.ARC_STOP_X


def reached_horizontal(angle, direction, early):
    """True if a turn (direction -1 left, +1 right) brought the lane edge ahead to within `early` degrees before
    horizontal. A window, not a limit: a line leaning the other way must not end the turn"""
    return angle is not None and 0 <= direction * angle <= early


def edge_left_view(last, angle, direction):
    """True if the lane edge, last seen close to horizontal, has left the image (gone, or another steeper piece now)"""
    return (reached_horizontal(last, direction, config.TURN_LOST)
            and (angle is None or direction * angle > direction * last + config.TURN_JUMP))


def lane_found(percept, centered=config.RECOVER_CENTERED):
    """True if the lane is seen within `centered` of the middle and the robot points along it (two-line check)"""
    return sees_lane(percept) and percept['lane_aligned'] and abs(percept['lane_x']) < centered


def lane_near(percept):
    """True if the lane model is sure and sees the lane near the middle, without the two-line check (curves fail it)"""
    return percept['lane_visible'] >= config.TURN_BACK_SURE and abs(percept['lane_x']) < config.TURN_IN_CENTERED


def bends_our_way(percept, direction):
    """True if the curve model sees the lane bend the way the robot drives the oval (DIR1): it is our lane"""
    probs, turn = percept['curve_probs'], percept['curve_dir']
    return (direction is not None and probs[1] + probs[2] >= 0.5 and abs(turn) >= config.DIRECTION_MIN_DIR
            and (turn > 0) == (direction == 'cw'))


def middle_row(angle):
    """Far border row at which a straight swerve turns in: earlier when the robot crosses the lane steeply (the long turn
    in rolls it on), later when it comes in flat (ARC14, both sides ARC15); TAPE_MIDDLE_ROW without an angle"""
    if angle is None:
        return config.TAPE_MIDDLE_ROW
    steep, flat = config.MIDDLE_ANGLES
    share = min(1.0, max(0.0, (abs(angle) - steep) / (flat - steep)))
    low, high = config.MIDDLE_ROWS
    return low + share * (high - low)


def line_angle(percept):
    """The angle of the lane line ahead once it is fully in view (its lowest tape above LEAVE_LINE_ROW, flatter than
    LEAVE_LINE_ANGLE: at the image's bottom edge it jumps), else None (PARK23, PARK24)"""
    angle, row = percept['tape_angle'], percept['tape_row']
    if angle is None or not 0 < row <= config.LEAVE_LINE_ROW or abs(angle) >= config.LEAVE_LINE_ANGLE:
        return None
    return angle


def lot_seen(percept):
    """True if the yellow tape is there (mask) and the park model says it is the parking lot (PARK1)"""
    return percept['lot'] is not None and percept['lot_visible'] >= config.PARK_VISIBLE_THRESHOLD


def lot_near(percept):
    """True if the lot is seen and its nearest tape has come down to PARK_NEAR_ROW: the pass beside it starts"""
    return lot_seen(percept) and percept['lot'][1] >= config.PARK_NEAR_ROW


def in_lot(percept):
    """True if the robot stands in the parking lot: the park model sees it, its tape reaches the image's bottom,
    and no lane is in view"""
    return (lot_seen(percept) and percept['lot'][1] >= config.PARK_INSIDE_ROW
            and percept['lane_visible'] < config.LANE_VISIBLE_THRESHOLD)


def curve_inside(percept):
    """'left' or 'right': the inside of the curve the curve model sees, or None on a straight (PASS3)"""
    probs, turn = percept['curve_probs'], percept['curve_dir']
    if probs[1] + probs[2] < 0.5 or abs(turn) < config.DIRECTION_MIN_DIR:
        return None
    return 'left' if turn < 0 else 'right'


def count(frames, condition):
    """Steps in a row with the condition true"""
    return frames + 1 if condition else 0


class Decision(object):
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
        self.nudge_time = config.PARK_NUDGE[1]  # seconds of the next nudge: longer while nudges do not move it (PARK17)
        self.nudge_angle = None   # the angle when the last nudge started
        self.park_tries = 0       # times lined up again in this parking
        self.shift = 0.0          # seconds to drive along the lane: + forward, - backward
        self.leave_phase = LEAVE_PHASES[0]
        self.line_under = False   # backing out: the lane's near line has come into view at the bottom
        self.back_error = 0.0     # backing out: the lane line's angle, 0 until it is in view (+: turn right, PARK23)
        self.heading = 0.0        # driving in: the lane line's angle, 0 once it is out of view (+: turn right, PARK24)
        self.turn_angle = None    # the turn to the lot: (last lane edge angle, time) for the turn rate (PARK25)
        self.turn_coming = False  # the turn to the lot: the edge was seen on the side the turn comes from
        self.line_recovery = line_recovery
        self.stop_only = stop_only
        self.fixed_side = pass_side
        self.state = ROAD_FOLLOWING
        self.state_since = 0.0
        self.lost_since = None    # time the lane was last lost (short gaps are bridged)
        self.close_frames = 0     # steps in a row with a close cup
        self.clear_frames = 0     # steps in a row with the cup gone (STOP)
        self.centered_frames = 0  # steps in a row with the lane found (ROAD_RECOVERY)
        self.recover_seen_at = None  # last time the lane was seen in ROAD_RECOVERY (RECOV3)
        self.direction = None     # 'cw' or 'ccw', from the first sharp curve, kept for the run (DIR1)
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
        self.curve_side = None    # the inside of the curve the cup stands in, None on a straight (PASS3)
        self.cup_in_curve = False  # the cup stands in a curve bending toward the pass side (ARC3)
        self.crossed_at = None    # time the lane's border was crossed in the curve (ARC4)
        self.last_tape_row = 0.0  # tape_row at the last step of the curve (ARC12)
        self.far_angle = None     # last tape angle seen after the crossing: the far border (ARC14)
        self.past_from = None     # the curve has ended: straight on until ARC_PAST after this time (ARC2, ARC4)
        self.turn_lane_at = None  # last time the lane was seen in turn_in
        self.turn_unfound = False  # the turn in had a step without the lane found (ARC13)
        # the stop (stop_only)
        self.stop_phase = STOP_PHASES[0]
        self.backed = False       # backed up once in this stop

    def pass_side(self):
        """Side to pass a cup on: in a curve always its inside (PASS3), else the inside of the oval (PASS), left until
        the direction is known"""
        if self.fixed_side:
            return self.fixed_side
        if self.curve_side:
            return self.curve_side
        return 'right' if self.direction == 'cw' else 'left'

    def avoid_action(self):
        """What the wheels do in this swerve phase: the phase, or 'pass' while the curve is paused"""
        return 'pass' if self.avoid_phase == 'arc' and self.go_straight else self.avoid_phase

    def enter(self, state, now):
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
            self.park_phase, self.phase_since, self.edge_angle, self.turn_angle = PARK_PHASES[0], now, None, None
            self.turn_coming = False
            self.park_tries = 0

    def short_gap(self, now):
        """True if ROAD_RECOVERY saw the lane within LANE_LOST_TIMEOUT: a flicker, held into the curve like in
        following, not the search turn away from the pass side (RECOV3)"""
        return self.recover_seen_at is not None and now - self.recover_seen_at <= config.LANE_LOST_TIMEOUT

    def lane_gone(self, now):
        """The lane is lost: find it again, or end the run"""
        self.enter(LINE_RECOVERY if self.line_recovery else HALT, now)

    def line_recovery_done(self, found, now):
        """Called by drive.py when the search has ended. The driving direction is kept"""
        self.enter(ROAD_FOLLOWING if found else HALT, now)
        self.lost_since, self.close_frames = None, 0

    def update(self, percept, now):
        """Returns the state for this frame"""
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
        trigger = config.OBSTACLE_CM if self.stop_only else config.AVOID_CM  # the swerve starts closer (AVOID5)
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
        """A short lane gap keeps the last steering; a longer one: the lane is lost.
        drive.py starts only with the lane in sight (FIX1: one weak first frame used to end the run here)"""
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
        """Sets the driving direction at the first sharp curve: on an oval all curves bend the same way, right = cw"""
        turn = percept['curve_dir']
        if percept['curve_probs'][2] < config.DIRECTION_SHARP or abs(turn) < config.DIRECTION_MIN_DIR:
            self.sharp_steps = 0
            return
        sign = 1 if turn > 0 else -1
        self.sharp_steps = self.sharp_steps + sign if self.sharp_steps * sign >= 0 else sign
        if abs(self.sharp_steps) >= config.DIRECTION_FRAMES:
            self.direction = 'cw' if sign > 0 else 'ccw'

    def update_stop_only(self, percept, now):
        """Stops for a close cup, drives on once it is gone and the lane is in sight (a hand can hide both)"""
        self.clear_frames = count(self.clear_frames, cup_gone(percept) and sees_lane(percept))
        if self.state == STOP and self.clear_frames >= config.OBSTACLE_CLEAR_FRAMES:
            self.enter(ROAD_FOLLOWING, now)
        elif self.state != STOP and self.close_frames >= config.OBSTACLE_FRAMES:
            self.enter(STOP, now)
        if self.state == STOP:
            self.update_stop(percept, now)
            self.lost_since = None  # standing still is not losing the lane

    def update_stop(self, percept, now):
        """Brake pulse, then wait; if the cup is closer than BACKUP_CM, back up once to BACKUP_TARGET_CM"""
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

    def update_parking(self, percept, now):
        """pass: lane following on for PARK_PASS, the lot slides past at the side; brake: stand still; turn: in place
        toward the lot until the lane edge ahead looks horizontal (about 90 degrees, as the swerve's turn out); enter:
        slowly forward, steered to the lot tape's center, until the top of the P comes down to PARK_STOP_TOP (PARK3).
        Disarmed in the pass: drive on. A cup close ahead in the pass: stop, never swerve at the lot"""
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
            if self.turn_done(angle, toward, now) or edge_left_view(self.edge_angle, angle, toward):
                self.start_square_up(now)
                self.next_park_phase(now)
            elif elapsed >= config.PARK_TURN_MAX:
                self.park_halt('parking: the turn did not find the lane edge', now)
            self.edge_angle = angle
        elif phase == 'align':
            if self.square_up(percept['tape_angle'], elapsed, now):
                self.line_up(percept['lot'], percept['tape_angle'], now)
        elif phase == 'turn_back':
            if elapsed >= config.TURN_BACK_MIN and lane_found(percept, config.TURN_IN_CENTERED):
                self.park_phase, self.phase_since = 'shift', now
            elif elapsed >= config.LEAVE_TURN_MAX:
                self.park_halt('parking: the turn back did not find the lane', now)
        elif phase == 'shift':
            if elapsed >= abs(self.shift):
                self.park_phase, self.phase_since, self.edge_angle, self.turn_angle = 'turn', now, None, None
                self.turn_coming = False
        else:  # enter: hold the heading on the lane line while it is in view, then straight on (PARK24)
            self.heading = line_angle(percept) or 0.0
            lot = percept['lot']
            if lot_seen(percept):  # the park model too: a stray yellow spot must not end the park
                self.lot_seen_at = now
            if lot_seen(percept) and lot[3] >= config.PARK_STOP_TOP:
                self.park_halt('parked', now)
            elif now - self.lot_seen_at >= config.PARK_LOST:
                self.park_halt('parking: lost the lot while driving in', now)
            elif elapsed >= config.PARK_ENTER_MAX:
                self.park_halt('parking: the P did not come near', now)

    def turn_done(self, angle, toward, now):
        """The turn to the lot ends when the lane edge ahead will be horizontal after it rolls on PARK_TURN_LEAD: angle
        + turn rate * lead has reached it (turning left the angle rises to 0, turning right it falls). The rate comes
        from the last two angles; steep angles are another piece of tape, and so is a line seen first past the
        horizontal (after a line-up shift the far lane line, PARK25)"""
        if angle is None or abs(angle) >= config.LEAVE_LINE_ANGLE:
            self.turn_angle = None
            return False
        self.turn_coming = self.turn_coming or toward * angle > 0  # first seen on the side the turn comes from
        rate = 0.0
        if self.turn_angle is not None and abs(angle - self.turn_angle[0]) < config.TURN_JUMP * 3:
            rate = (angle - self.turn_angle[0]) / max(now - self.turn_angle[1], 1e-3)
        self.turn_angle = (angle, now)
        return self.turn_coming and toward * (angle + rate * config.PARK_TURN_LEAD) <= 0

    def start_square_up(self, now):
        self.nudge, self.nudge_since, self.nudge_time, self.nudge_angle = 0, now, config.PARK_NUDGE[1], None

    def square_up(self, angle, elapsed, now):
        """Small turns in place until the lane edge ahead is within PARK_ALIGN_DEG of horizontal: the robot then
        stands at a right angle to the lane, facing the lot (PARK4). Each nudge is followed by standing still, so the
        angle is read without the motion and the camera lag. A tilted edge (angle > 0) needs a turn right"""
        if self.nudge and now - self.nudge_since >= self.nudge_time:
            self.nudge, self.nudge_since = 0, now
        elif not self.nudge and now - self.nudge_since >= config.PARK_NUDGE_WAIT:
            if angle is None or abs(angle) <= config.PARK_ALIGN_DEG or elapsed >= config.PARK_ALIGN_MAX:
                return True
            size = 2 if abs(angle) > config.PARK_FINE_DEG else 1  # far off: both wheels, near: one (PARK14)
            stuck, step, longest = config.PARK_NUDGE_LONGER
            moved = self.nudge_angle is None or abs(angle - self.nudge_angle) >= stuck
            self.nudge_time = config.PARK_NUDGE[1] if moved else min(longest, self.nudge_time + step)
            self.nudge, self.nudge_since, self.nudge_angle = (size if angle > 0 else -size), now, angle
        return False

    def line_up(self, lot, angle, now):
        """Squared up: drive in if the lot is straight ahead; else turn back along the lane, shift by its offset and
        turn to it again (PARK7). Facing a lot on the left (clockwise), the lane runs on to the right: a lot right of
        center is further along it, so the shift goes forward"""
        if lot is None or lot[4] is None:  # never drive in blind
            self.park_halt('parking: the lot is not in view after the turn', now)
            return
        offset = lot[4] - config.PARK_MID_PER_DEG * (angle or 0.0) - config.PARK_MID_X  # sideways only (PARK14)
        if abs(offset) <= config.PARK_OFF:
            self.lot_seen_at = now
            self.next_park_phase(now)
        elif self.park_tries < config.PARK_RETRIES:
            self.park_tries += 1
            forward = (offset > 0) == (self.park_side == 'left')
            self.shift = min(config.PARK_SHIFT_MAX, abs(offset) * config.PARK_SHIFT_PER_X) * (1 if forward else -1)
            self.park_phase, self.phase_since = 'turn_back', now
        else:
            self.park_halt('parking: could not line up with the lot', now)

    def leave_lot(self, direction, now):
        """Called by drive.py at the start of a run in the lot: direction 'cw' or 'ccw' is the way round the lap"""
        self.direction = direction
        self.leave_phase, self.line_under = LEAVE_PHASES[0], False
        self.back_error = 0.0
        self.enter(LEAVE_PARKING, now)
        self.phase_since = now

    def update_leaving(self, percept, now):
        """back: straight backwards until the lane's near line, which comes into view at the bottom, is up at
        LEAVE_LANE_ROW (the robot stands in the lane's middle); align: square up to that line as before driving in
        (crossing the tape turned the robot 7-16 degrees, PARK15); turn: in place toward the driving direction
        (clockwise: right, the lot is on the left of the lap) until the lane model first sees a hint of the lane;
        square: nudges on lane_x until the robot points along the lane, then ROAD_FOLLOWING (PARK21, PARK22)"""
        elapsed, row = now - self.phase_since, percept['tape_row']
        if self.leave_phase == 'back':
            self.back_error = line_angle(percept) or 0.0  # straight back until the lane line is in view (PARK23)
            self.line_under = self.line_under or row >= config.TAPE_PAST_ROW
            if self.line_under and 0 < row <= config.LEAVE_LANE_ROW:
                self.leave_phase, self.phase_since = 'align', now
                self.start_square_up(now)
            elif elapsed >= config.LEAVE_BACK_MAX:
                self.park_halt('leaving: the lane line did not come into view', now)
        elif self.leave_phase == 'align':
            if self.square_up(percept['tape_angle'], elapsed, now):
                self.leave_phase, self.phase_since = 'turn', now
        elif self.leave_phase == 'turn':
            if elapsed >= config.LEAVE_TURN_MIN and percept['lane_visible'] >= config.LEAVE_LANE_HINT:
                self.leave_phase, self.phase_since = 'square', now
                self.start_square_up(now)
            elif elapsed >= config.LEAVE_TURN_MAX:
                self.lane_gone(now)
        else:  # square: lane_x as an angle; without the lane in view the turn rolled past it: back (PARK22)
            back = -10.0 if self.direction == 'cw' else 10.0
            error = config.LEAVE_X_DEG * percept['lane_x'] if sees_lane(percept) else back
            if self.square_up(error, elapsed, now) and lane_found(percept, config.LEAVE_ALIGN_X):
                # ROAD_RECOVERY turned away from the pass side without the lane and took it the other way round (PARK18)
                self.lost_since = None
                self.enter(ROAD_FOLLOWING, now)
            elif elapsed >= config.LEAVE_SQUARE_MAX:
                self.lost_since = None
                self.enter(ROAD_FOLLOWING, now)  # as it stands: lane following steers on

    def next_park_phase(self, now):
        self.park_phase, self.phase_since = PARK_PHASES[PARK_PHASES.index(self.park_phase) + 1], now

    def park_halt(self, reason, now):
        self.halt_reason = reason
        self.enter(HALT, now)

    # --- ROAD_RECOVERY ---

    def update_recovery(self, percept, now):
        self.close_frames = count(self.close_frames, cup_close(percept, config.AVOID_CM))
        if self.close_frames >= config.OBSTACLE_FRAMES:  # the swerve did not get past the cup: swerve again (RECOV2)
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

    def update_avoidance(self, percept, now):
        """Passing on the left (right is mirrored): stand still; turn left about 90 degrees; curve right around the cup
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
        return elapsed >= config.AVOID_BRAKE

    def turn_out_done(self, percept, now, elapsed, toward):
        """The cup has left the image sideways, or without a cup: the lane edge looks horizontal or has left the image"""
        angle, band = percept['tape_angle'], near_band(percept)
        done = cup_left_view(self.turn_cup_x, band, toward) or (band is None and (
            reached_horizontal(angle, toward, config.TURN_EARLY) or edge_left_view(self.edge_angle, angle, toward)))
        self.edge_angle = angle
        if band is not None:
            self.turn_cup_x = band[0]
        return done

    def arc_done(self, percept, now, elapsed, toward):
        """The lane's border was crossed, the lane is found, or the edge ahead looks horizontal or has left the image;
        then straight on until the far border comes as near as from the lane's middle (ARC7), at most ARC_PAST after the
        border crossing (ARC2, ARC4, ARC5); in a curve ARC_PAST_CURVE after it, and not at all with the far line ahead
        (ARC8: in a curve neither the far border mark nor an edge leaving the image, both turned in on the edge).
        On a straight only after about 90 degrees of curve (ARC1: before that a line ahead is another one) or once the
        crossing brought the far border that near (ARC7); with the cup in a curve bending toward the pass side the road
        comes back early, so the earlier marks count (ARC3)"""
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
        coming = row + max(0.0, row - self.last_tape_row)  # where the far border will be one step on (ARC12)
        self.last_tape_row = row
        if self.crossed_at is not None and percept['tape_angle'] is not None:
            self.far_angle = percept['tape_angle']
        middle = (not self.cup_in_curve and self.crossed_at is not None  # straights only: in a curve too early (ARC8)
                  and coming >= middle_row(self.far_angle))  # far border near (ARC7, ARC14)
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
        if self.cup_in_curve:  # an edge leaving the image is the near border under the nose: wait for the crossing (ARC8)
            ended = crossed or (lane and elapsed >= config.ARC_LANE_MIN) or (ahead and elapsed >= config.ARC_MIN)
        else:
            ended = middle or (turned and (crossed or lane or facing))  # crossed into the lane's middle: done (ARC7)
        if ended and ahead and self.cup_in_curve:
            return True  # in a curve the far line is ahead: the robot is in the lane already (ARC4)
        if ended:
            self.past_from = now if self.crossed_at is None else self.crossed_at  # counted from the border (ARC4)
            self.go_straight = True
            return middle or now - self.past_from >= past
        return False

    def turn_in_done(self, percept, now, elapsed, toward):
        """The lane is found along it, or seen sure and bending our way (TURN2). Lost again after it was seen: the
        robot turned past it and turns the other way (TURN_BACK)"""
        if sees_lane(percept):
            self.turn_lane_at = now
        elif (self.turn_lane_at is not None and elapsed >= config.TURN_IN_MIN
              and now - self.turn_lane_at >= config.TURN_PAST):
            self.avoid_phase, self.phase_since = TURN_BACK, now
            return False
        found = lane_found(percept, config.TURN_IN_CENTERED)
        # at the start the lane can look found while the robot crosses it at an angle: then only after TURN_IN_MIN;
        # found again after a step without it, the turn ends at once instead of turning past it (ARC13)
        if found and self.turn_unfound:
            return True
        self.turn_unfound = self.turn_unfound or not found
        return elapsed >= config.TURN_IN_MIN and (found or (lane_near(percept) and bends_our_way(percept, self.direction)))

    def turn_back_done(self, percept, now, elapsed, toward):
        """The lane is just behind the turn, so the first lane near the middle is the right one"""
        return lane_near(percept)
