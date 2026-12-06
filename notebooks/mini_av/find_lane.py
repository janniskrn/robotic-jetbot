"""LINE_RECOVERY: finds the lane again after the robot has left it, from the quick method to the thorough one.

Input: the camera, the perception output (lane_visible, lane_x, lane_aligned, cup_bands), and the recent wheel commands
(dt, left, right) that drive.py keeps. Output: a result, one of FOUND (the lane is found) or 'again' (not found),
with the robot standing on the lane. The robot moves in short pulses and stands still with the motors off while it
looks: the models and the color masks (lane_mask.py, situation.py) decide, never a timed maneuver alone.

    python3 find_lane.py     # the full search alone, for a robot put down off the lane

    1. undo: drive the last 1.5 s of wheel commands backwards (only right after following, at most twice in a row).
    2. sweep: turn about 100 degrees to each side, first toward where the lane should be.
    3. search, in small steps with the motors off between them: one full turn looking for the lane; not found: turn to
       the nearest tape and drive across it, then the next round. Right after following, a lane facing the wrong way
       only counts in the last round. Never a forward pulse toward a close cup.

A lane counts as found only when several frames in a row agree (CONFIRM_FRAMES). Saves every stop (PNG) and a
stops.csv to usb/images/datasets/<time>_find_lane. Run inside the container.
"""

import csv
import os
import sys
import time

import cv2

import config
import lane_mask
from control import turn_speed
from decision import band_cm, lane_found
import situation
from recorder import DATASET_ROOT
from safety import BatteryGuard, MotorWatchdog, wait_for_new_frame

UNDO_SECONDS = 1.5    # seconds of wheel commands driven backwards (1.0 s fell short after a wide turn)
UNDO_SURE = 0.6       # lane model value that counts as the lane back after the undo
UNDO_TRIES = 2        # undos in a row before the robot looks around instead: the same curve may lose the lane again
UNDO_RESET = 5.0      # seconds after an undo from which the count of undos starts anew
TURN_PULSE = 0.15     # seconds of one turn pulse (kick plus a little)
PULSES_PER_TURN = 22  # turn pulses for one full turn (19-25 measured: the pulses are uneven)
SWEEP_PULSES = 6      # turn pulses to each side in the sweep, about 100 degrees
HEADING_WINDOW = 7    # turn pulses from the heading at the start within which a found lane counts as the right way
PUSH_PULSE = 0.4      # seconds of one forward pulse (out on the floor the next tape can be a meter away)
PUSH_SPEED = 0.33     # wheel speed forward
PUSHES = 10           # forward pulses per round at most
PAST_TAPE = 3         # forward pulses after the tape has left the image's lower edge: into the lane
ROUNDS = 4            # rounds of the search before giving up
SETTLE_SECONDS = 0.3  # standing still before looking: the camera shows the robot late
CONFIRM_FRAMES = 3    # further frames that must agree before the lane counts as found: a single look is borderline
CUP_STOP_CM = 25.0    # no forward pulse with a cup this close in the middle of the image
CUP_STOP_X = 0.5      # |band x| (-1..1) below which a cup counts as in the middle of the image
NEAR_ROW = 0.8        # fraction of the image height at which tape must be seen: close to the robot
SURE_LANE = 0.9       # lane model value that counts as standing well in the lane
TAPE_SLACK = 8        # image rows above the scan's lowest tape that still count as the heading of the nearest tape
NUDGES = 4            # extra turn pulses to reach that heading (the pulses are uneven)
BOTTOM_ROW = 0.93     # fraction of the image height from which tape counts as at the robot's nose
FOUND = ('undo', 'sweep', 'search', 'search_any')  # results of run() with the lane found ('search_any': any way)
IN_LANE_CENTER = 1.0  # situation.py 'in lane' with the lane center this close to the nose (-1..1) counts as found
IN_LANE_HEADING = 50.0  # and the lane running at most this many degrees off the robot's heading
STOP_COLUMNS = ['stop', 'stage', 'heading', 'lane_visible', 'lane_x', 'lane_aligned', 'tape_row', 'tape_close', 'zone']


class StopRecovery(Exception):
    """Raised when the run ends during the search: stopped by hand or time up (the text says which)"""


def on_lane(percept):
    """True if the robot stands well in the lane, pointing along it: lane_found plus a lane model value of at least
    SURE_LANE"""
    return lane_found(percept) and percept['lane_visible'] >= SURE_LANE


def lane_back(percept):
    """True if the lane model sees the lane near the middle again after the undo. No two-line check (lane_aligned):
    the undo restores the heading, and the check fails in curves"""
    return percept['lane_visible'] >= UNDO_SURE and abs(percept['lane_x']) < config.TURN_IN_CENTERED


def in_lane(percept, frame):
    """True if situation.py puts the robot in the lane, with the lane center within IN_LANE_CENTER and the lane
    heading within IN_LANE_HEADING, and the lane model sees the lane. Works in curves, where lane_aligned fails"""
    if percept['lane_visible'] < UNDO_SURE:
        return False
    seen = situation.situation(frame)
    return (seen['zone'] == 'in lane' and abs(seen['center']) <= IN_LANE_CENTER
            and abs(seen['heading']) <= IN_LANE_HEADING)


def tape_close(frame):
    """True if blue tape crosses the image row NEAR_ROW, i.e. is close to the robot (the lane model alone also
    reports a distant lane as found)"""
    return len(lane_mask.line_centers(lane_mask.blue_mask(frame), NEAR_ROW)) >= 1


def right_way(heading):
    """True if a heading (turn pulses, left positive) is within HEADING_WINDOW of the heading at the start. The
    heading is taken modulo one full turn (PULSES_PER_TURN)"""
    return abs((heading + PULSES_PER_TURN // 2) % PULSES_PER_TURN - PULSES_PER_TURN // 2) <= HEADING_WINDOW


class FindLane(object):
    """The LINE_RECOVERY search: undo, sweep and search with look-and-decide steps. run() is the entry point.

    perception: Perception (models and masks); robot: motor driver; camera: frame source; watchdog: MotorWatchdog
    (its lock guards every motor write); battery: BatteryGuard (checked at every look)"""

    def __init__(self, perception, robot, camera, watchdog, battery):
        self.perception, self.robot, self.camera, self.watchdog, self.battery = perception, robot, camera, watchdog, battery
        self.frame = None
        self.out = None       # folder of this run's frames and stops.csv
        self.stops = 0        # looks so far
        self.heading = 0      # turn pulses since the start of the search, left positive
        self.rows = []        # one stops.csv row per look
        self.stage = ''       # 'undo', 'sweep' or 'search', shown in the cockpit and the log
        self.deadline = None
        self.stop_event = None
        self.undos = 0
        self.last_undo = 0.0
        self.direction_known = False  # the heading at the start of the search is along the lane
        self.on_frame = None  # on_frame(frame, percept) after each frame the models saw (the cockpit shows it)

    def check_run(self):
        """Raises StopRecovery when the stop event is set or the deadline has passed, like the driving loop would"""
        if self.stop_event is not None and self.stop_event.is_set():
            raise StopRecovery('stopped by hand')
        if self.deadline is not None and time.time() >= self.deadline:
            raise StopRecovery('time up')

    def pulse(self, seconds, wheels):
        """Sets the motors to wheels(elapsed) -> (left, right) on every new frame for `seconds`, then stops them.
        Feeds the motor watchdog at every update"""
        since = time.time()
        while time.time() - since < seconds:
            with self.watchdog.lock:
                self.robot.set_motors(*wheels(time.time() - since))
            self.watchdog.feed()
            self.frame = wait_for_new_frame(self.camera, self.frame)
        with self.watchdog.lock:
            self.robot.stop()

    def observe_next(self):
        """Returns the perception output for the next new camera frame (and passes it to on_frame, the cockpit)"""
        self.frame = wait_for_new_frame(self.camera, self.frame)
        percept = self.perception.observe(self.frame)
        if self.on_frame is not None:
            self.on_frame(self.frame, percept)
        return percept

    def look(self):
        """Stands still for SETTLE_SECONDS, then returns the perception output of a fresh frame. Saves that frame as
        PNG and adds one line to stops.csv. Checks the run and the battery first"""
        self.check_run()
        self.battery.check()
        time.sleep(SETTLE_SECONDS)
        self.frame = wait_for_new_frame(self.camera, self.camera.value)
        for _ in range(4):  # the obstacle and curve models run on every second frame
            percept = self.observe_next()
        # PNG: JPEG loses the faint far tape that situation.py uses, even at quality 100
        cv2.imwrite(os.path.join(self.out, 'frame_%05d.png' % self.stops), self.frame)
        self.rows.append(dict(stop=self.stops, stage=self.stage, heading=self.heading,
                              lane_visible=round(percept['lane_visible'], 3), lane_x=round(percept['lane_x'], 3),
                              lane_aligned=int(percept['lane_aligned']), tape_row=lane_mask.tape_row(self.frame),
                              tape_close=int(tape_close(self.frame)), zone=situation.situation(self.frame)['zone']))
        self.stops += 1
        return percept

    def turn(self, direction):
        """One turn pulse in place (direction -1 left, +1 right), updates the heading, then a look. Returns the
        perception output of the look"""
        def wheels(elapsed):
            spin = direction * turn_speed(elapsed)
            return spin, -spin
        self.pulse(TURN_PULSE, wheels)
        self.heading -= direction
        return self.look()

    def found(self, test, percept):
        """True if the lane is here: `test(percept)` (on_lane or lane_back) with tape close ahead, or the
        situation.py measurement (in_lane)"""
        return (test(percept) and tape_close(self.frame)) or in_lane(percept, self.frame)

    def confirmed(self, test, percept):
        """True if the lane is found in this look and in each of the next CONFIRM_FRAMES frames (the robot stands
        still, so a flicker of the models does not end the search)"""
        if not self.found(test, percept):
            return False
        return all(self.found(test, self.observe_next()) for _ in range(CONFIRM_FRAMES))

    def cup_blocks(self, percept):
        """True if a red band is within CUP_STOP_CM and CUP_STOP_X of the image middle: no forward pulse"""
        return any(band_cm(band) <= CUP_STOP_CM and abs(band[0]) < CUP_STOP_X for band in percept['cup_bands'])

    def undo(self, history):
        """Replays the last UNDO_SECONDS of the wheel commands (dt, left, right) with the signs reversed, newest
        first, and stops early when the lane is back with tape close. Then looks and confirms. True if found"""
        self.stage = 'undo'
        remaining = UNDO_SECONDS
        for dt, left, right in reversed(list(history)):
            self.check_run()  # STOP works during the undo too
            if remaining <= 0.0:
                break
            remaining -= dt
            with self.watchdog.lock:
                self.robot.set_motors(-left, -right)
            self.watchdog.feed()
            if lane_back(self.observe_next()) and tape_close(self.frame):
                break
        with self.watchdog.lock:
            self.robot.stop()
        return self.confirmed(lane_back, self.look())

    def sweep(self, side):
        """Turns about 100 degrees to `side` (-1 left, +1 right), 200 degrees the other way, and 100 back to the start
        heading, looking after each pulse. True if the lane is confirmed on the way"""
        self.stage = 'sweep'
        for direction, pulses in ((side, SWEEP_PULSES), (-side, 2 * SWEEP_PULSES), (side, SWEEP_PULSES)):
            for _ in range(pulses):
                if self.confirmed(on_lane, self.turn(direction)):
                    return True
        return False

    def accepted(self, percept, any_way):
        """Returns 'search' if the lane is confirmed here with the robot heading the way it was driving,
        'search_any' if confirmed with any heading (only allowed with any_way), else None"""
        way_known = self.direction_known and right_way(self.heading)
        if not (any_way or way_known) or not self.confirmed(on_lane, percept):
            return None
        return 'search' if way_known else 'search_any'

    def search_round(self, any_way):
        """One scan (a full turn, looking after each pulse), then a push across the nearest tape: turn the shorter
        way to the heading where the tape reached lowest in the image, then forward pulses until the robot is over
        the tape and PAST_TAPE pulses beyond it. Returns a result of run() if the lane is found, else 'again'"""
        self.stage = 'search'
        amounts = []  # lowest tape row after each pulse of the scan
        for _ in range(PULSES_PER_TURN):
            percept = self.turn(-1)
            found = self.accepted(percept, any_way)
            if found:
                return found
            amounts.append(0 if self.cup_blocks(percept) else lane_mask.tape_row(self.frame))  # never head for a cup
        best = max(amounts)
        if best == 0:  # no tape in any direction: never drive blind
            return 'again'
        left = amounts.index(best) + 1  # pulses to the left from the end of the scan (a full turn: back at its start)
        direction, steps = (-1, left) if left <= PULSES_PER_TURN - left else (1, PULSES_PER_TURN - left)
        for _ in range(steps):
            percept = self.turn(direction)
        for _ in range(NUDGES):
            if lane_mask.tape_row(self.frame) >= best - TAPE_SLACK:
                break
            percept = self.turn(direction)
        over_tape, past = False, 0
        for _ in range(PUSHES):
            if self.cup_blocks(percept):  # a cup came into view on the way: the next round picks another heading
                break
            self.pulse(PUSH_PULSE, lambda elapsed: (PUSH_SPEED, PUSH_SPEED))
            percept = self.look()
            found = self.accepted(percept, any_way)
            if found:
                return found
            if not over_tape and lane_mask.tape_row(self.frame) == 0:  # the tape it was heading for is out of view
                break
            at_bottom = lane_mask.blue_mask(self.frame)[int(BOTTOM_ROW * self.frame.shape[0]):].any()
            over_tape = over_tape or at_bottom
            past = past + 1 if over_tape and not at_bottom else 0
            if past >= PAST_TAPE:
                break
        return 'again'

    def stages(self, history, side):
        """Tries undo (only with history, at most UNDO_TRIES within UNDO_RESET seconds), sweep (only with a side) and
        up to ROUNDS search rounds, in this order. Returns a result: FOUND or 'again'"""
        now = time.time()
        if now - self.last_undo > UNDO_RESET:
            self.undos = 0
        if history and self.undos < UNDO_TRIES:
            self.undos += 1
            self.last_undo = now
            if self.undo(history):
                return 'undo'
        if side != 0 and self.sweep(side):
            return 'sweep'
        result = 'again'
        self.direction_known = bool(history)
        for number in range(ROUNDS):
            result = self.search_round(any_way=not history or number == ROUNDS - 1)
            if result != 'again':
                break
        return result

    def run(self, history=(), side=0, deadline=None, stop_event=None):
        """Finds the lane. history: recent (dt, left, right) wheel commands, empty when undoing them makes no sense;
        side: where the lane should be (-1 left, +1 right, 0: no sweep); deadline: time.time() at which the run
        ends; stop_event: threading.Event set by the cockpit's Stop. Returns a result (FOUND or 'again'); raises
        StopRecovery when the run ends meanwhile. Writes stops.csv even then"""
        self.deadline, self.stop_event = deadline, stop_event
        self.frame = wait_for_new_frame(self.camera, self.camera.value)
        self.out = os.path.join(DATASET_ROOT, time.strftime('%Y-%m-%d_%H-%M-%S') + '_find_lane')
        os.makedirs(self.out, exist_ok=True)
        self.stops, self.heading, self.rows = 0, 0, []
        try:
            result = self.stages(history, side)
        finally:
            with open(os.path.join(self.out, 'stops.csv'), 'w') as f:
                writer = csv.DictWriter(f, STOP_COLUMNS)
                writer.writeheader()
                writer.writerows(self.rows)
        print('line recovery: %s after %d stops' % (result, self.stops))
        return result


def main():
    """One lane search from a terminal (cockpit service stopped, inside the container): python3 find_lane.py.
    Battery check, then FindLane.run with its own motor watchdog; exit code 0 if the lane was found"""
    from jetbot import Camera, Robot
    from perception import Perception

    battery = BatteryGuard()
    if not battery.start_ok():
        raise SystemExit('battery %.2f V is too low: charge first' % battery.volts)
    perception = Perception()
    robot = Robot()
    camera = Camera.instance()
    watchdog = MotorWatchdog(robot)
    finder = FindLane(perception, robot, camera, watchdog, battery)
    try:
        perception.warm_up(camera)
        watchdog.start()
        result = finder.run()
    except KeyboardInterrupt:
        result = 'stopped by hand'
    finally:
        watchdog.running = False
        with watchdog.lock:
            robot.stop()
        camera.stop()
    print('find_lane: %s, %d stops, frames in %s, battery %.2f V' % (result, finder.stops, finder.out, battery.volts))
    sys.exit(0 if result in FOUND else 1)


if __name__ == '__main__':
    main()
