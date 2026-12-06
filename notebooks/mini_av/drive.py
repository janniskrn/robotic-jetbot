"""Driving program: the main control loop, camera -> perception -> decision -> control -> motors, with logging.

Input: the camera frames. Output: wheel commands for the motors, a run log (logger.py: steps.csv and run.json), the
camera frames as a dataset session, and the stop reason that run() returns. One pass of the loop, per new frame:
    1. wait for a new camera frame (safety.wait_for_new_frame: no frame for 0.5 s raises CameraFrozen)
    2. perception.observe(frame) gives the percept dictionary (lane, curve, cups, parking lot)
    3. decision.update(percept, now) gives the state of the finite-state machine (decision.py, STATE_MACHINE.md)
    4. wheel_command picks the controller function for that state (control.py) and returns (left, right) in -1..1
    5. the wheels go to the motors and feed the motor watchdog
    6. one row goes to the run log and to the on_step callback (the cockpit's live view)
The state LINE_RECOVERY leaves this loop for several seconds: find_lane.FindLane searches for the lost lane in small
steps with their own safety checks, then reports back to the decision. The controllers get the measured time
between frames (dt) in seconds.

Safety around the loop (safety.py):
    - battery guard: no start below 11.4 V at rest; the run stops if the voltage stays below 10.8 V for 2 s under load
    - camera watchdog: 0.5 s without a new frame stops the run
    - motor watchdog: a thread that stops the motors if the loop has not set them for 0.25 s (hang or crash)
    - Ctrl-C (SIGINT, as scripts/stop_robot.sh sends it) and the cockpit's stop_event end the run
    - the motors are stopped in the finally block on every exit path

The web cockpit (dashboard.py, cockpit.py) is the normal way to run it: it calls run() in a thread with its own
stop_event, on_step, perception (the models are loaded once), camera and park_armed. For debugging, from a terminal
(service stopped, inside the container, because it needs the camera):

    python3 drive.py --name adaptive --seconds 60            # our controller
    python3 drive.py --name baseline --seconds 60 --baseline # stock-style comparison: plain P steering, constant speed
    python3 drive.py --name nocurve --seconds 60 --no-curve  # our steering, baseline speed
    add --stop-only to wait in front of a cup instead of avoiding it, --pass-side left/right to fix the side

Or from 04_drive.ipynb. Stop from a terminal: scripts/stop_robot.sh.
"""

import argparse
import collections
import queue
import threading
import time

import cv2

from jetbot import Camera, Robot

import config
from control import Controller
from find_lane import FOUND, FindLane, StopRecovery
from decision import (FOLLOWING, HALT, LEAVE_PARKING, LINE_RECOVERY, OBSTACLE_AVOIDANCE, PARKING, ROAD_RECOVERY,
                      SLOW_DOWN, STOP, Decision, band_cm, cup_ahead, in_lot, sees_lane)
from logger import RunLogger
from perception import Perception
from recorder import Recorder
from safety import BatteryGuard, BatteryLow, CameraFrozen, MotorWatchdog, wait_for_new_frame


UNDO_STEPS = 60        # recent wheel commands kept for the undo in LINE_RECOVERY: more than the 1.5 s it drives back
RECORD_HZ = 4.0        # camera frames saved per second as a dataset session (images in the data folder)
STARTUP_TIMEOUT = 3.0  # seconds to wait (motors off) for the lane at the start: the camera exposure needs a moment


class NoLaneAtStart(Exception):
    """The lane was not visible when the run started: put the robot on the lane"""


class NotInLot(Exception):
    """A run that leaves the lot started outside it"""


def start_frame_saver(recorder):
    """Starts a thread that JPEG-encodes frames and hands them to recorder, so a slow disk write never blocks the
    control loop. Returns (queue, thread). Put camera frames into the queue with put_nowait (a full queue of 8: skip
    the frame); put None to end the thread."""
    frames = queue.Queue(maxsize=8)

    def save():
        """The thread: encodes each queued frame as JPEG and offers it to the recorder, until it gets None"""
        while True:
            frame = frames.get()
            if frame is None:
                return
            recorder.offer(bytes(cv2.imencode('.jpg', frame)[1]))

    thread = threading.Thread(target=save, daemon=True)
    thread.start()
    return frames, thread


def wait_for_lane(camera, perception, frame):
    """Returns the newest frame once perception sees a lane in it. Waits with the motors off; raises NoLaneAtStart
    after STARTUP_TIMEOUT seconds. frame: the last frame already seen."""
    waited = time.time()
    while not sees_lane(perception.observe(frame)):
        if time.time() - waited > STARTUP_TIMEOUT:
            raise NoLaneAtStart()
        frame = wait_for_new_frame(camera, frame)
    return frame


def wheel_command(state, percept, decision, controller, dt, now):
    """Returns (left, right) wheel speeds (-1..1) for the state, or None when the run ends (HALT). This is the only
    place that maps a state to a controller function. dt: seconds since the last step; now: time.time().
    Lane following (ROAD_FOLLOWING, SLOW_DOWN, the pass beside the lot, ROAD_RECOVERY with the lane in view): the PD
    steering with curve feedforward; SLOW_DOWN and PARKING cap the speed at SPEED_SHARP. The other states run their
    time-based maneuvers, whose phase and elapsed time come from the decision."""
    passing = state == PARKING and decision.park_phase == 'pass'  # beside the lot: lane following, slowly
    if state in FOLLOWING or passing or (state == ROAD_RECOVERY and (sees_lane(percept) or decision.short_gap(now))):
        if not sees_lane(percept):  # short gap: lane_x is not trained on frames without a lane
            return controller.hold(percept['curve_probs'], percept['curve_dir'], dt)
        limit = config.SPEED_SHARP if state in (SLOW_DOWN, PARKING) else None
        return controller.update(percept['lane_x'], percept['curve_probs'], percept['curve_dir'], dt, limit)
    if state == OBSTACLE_AVOIDANCE:
        return controller.avoid(decision.avoid_action(), decision.pass_side(), now - decision.phase_since)
    if state == ROAD_RECOVERY:
        return controller.recover(decision.pass_side())
    if state == STOP:  # brake, back up if too close, wait
        return controller.stop(decision.stop_phase, now - decision.phase_since)
    if state == LEAVE_PARKING:
        return controller.leave(decision.leave_phase, decision.direction, now - decision.phase_since,
                                decision.back_error, decision.nudge, decision.leave_slow)
    if state == PARKING:  # brake beside the lot, turn to it, square up, correct the offset, drive in
        return controller.park(decision.park_phase, decision.park_side, now - decision.phase_since,
                               decision.lot_error, decision.nudge, decision.slide_time)
    return None


def halt_reason(previous_state, decision):
    """Returns the stop reason text for a run that ended in HALT: the reason the decision set, else one derived from
    the state it came from (a failed recovery, a swerve phase that missed its camera mark, a lost lane)"""
    if decision.halt_reason:
        return decision.halt_reason
    return {ROAD_RECOVERY: 'lane not found after avoiding',
            OBSTACLE_AVOIDANCE: 'swerve %s did not reach its camera mark' % decision.avoid_phase
            }.get(previous_state, 'lane lost')


def step_values(t, dt, state, percept, decision, controller, left, right, volts):
    """Returns the values of one control step as a dict keyed like logger.COLUMNS: time, dt, state, the percept
    (lane, curve probabilities, cup and lot measurements), the controller's steering, speed and predicted lane_x,
    the wheel commands and the battery voltage. phase is the sub-phase of the state (swerve, stop, parking or leaving
    phase), band_* the cup the decision looks at (band_cm: its distance in cm). Values that do not exist are None."""
    probs = percept['curve_probs']
    ahead = cup_ahead(percept)  # the cup the decision looks at
    return dict(time=t, dt=dt, mode=state, lane_visible=percept['lane_visible'], lane_x=percept['lane_x'],
                p_straight=probs[0], p_gentle=probs[1], p_sharp=probs[2], curve_dir=percept['curve_dir'],
                curve_class=percept['curve_class'], steering=controller.steering, speed=controller.speed,
                lane_x_ahead=controller.ahead,
                left=left, right=right, battery_v=volts, inference_ms=percept['inference_ms'],
                cup_visible=percept['cup_visible'], cup_row=percept['cup_row'], cup_x=percept['cup_x'],
                lane_aligned=int(percept['lane_aligned']), tape_angle=percept['tape_angle'],
                band_x=ahead[0] if ahead else None, band_row=ahead[1] if ahead else None,
                band_cm=band_cm(ahead) if ahead else None, bands=len(percept['cup_bands']),
                phase={OBSTACLE_AVOIDANCE: decision.avoid_action(), STOP: decision.stop_phase,
                       PARKING: decision.park_phase, LEAVE_PARKING: decision.leave_phase}.get(state, ''),
                tape_row=percept['tape_row'], lot_visible=percept['lot_visible'],
                lot_x=percept['lot'][0] if percept['lot'] else None, lot_row=percept['lot'][1] if percept['lot'] else None,
                lot_pixels=percept['lot'][2] if percept['lot'] else 0,
                lot_middle=percept['lot'][4] if percept['lot'] else None)


def run(name, seconds, baseline=False, use_curve=True, stop_event=None, stop_only=False, pass_side=None, on_step=None,
        perception=None, camera=None, park_armed=None, leave=None):
    """Runs the control loop described in the module docstring until the time is up, the lane is lost, a safety
    check fails or stop_event is set. The motors are off when it returns.

    name: run name, used for the log folder and the dataset session drive_<name>; seconds: run time limit.
    baseline: stock JetBot style (plain P steering, constant speed, no LINE_RECOVERY); use_curve: False keeps our
    steering but the baseline speed. stop_only: wait in front of a cup instead of avoiding it; pass_side: 'left' or
    'right', or None (the inside of the oval). stop_event: a threading.Event; set, the run ends with 'stopped by hand'.
    on_step(frame, values): called after each logged step with the camera frame and the logged values (keep it cheap).
    perception: an already loaded Perception (the cockpit shares its own: one copy of the models in memory).
    camera: an open camera the caller owns; it stays open (Argus cannot reopen a camera in the same process).
    park_armed: a threading.Event; while it is set (it can be set during the run), the robot parks at the next
    parking lot. leave: 'cw' or 'ccw' to start parked in the lot: back out and drive the lap that way round; 'park':
    back out and park again.

    Returns (stop reason, log folder). The reason is a text such as 'time up', 'lane not found by line recovery' or
    'battery low'; the folder is None when the battery is too low to start. The camera frames go to a dataset
    session drive_<name>."""
    battery = BatteryGuard()
    if not battery.start_ok():
        return 'battery %.2f V is too low: charge first' % battery.volts, None
    if perception is None:
        perception = Perception(use_curve=use_curve and not baseline)
    else:
        perception.use_curve_model(use_curve and not baseline)  # a shared Perception: the models of a run of its own
    controller = Controller(baseline=baseline, use_curve=use_curve)
    decision = Decision(stop_only=stop_only, pass_side=pass_side, line_recovery=not baseline, park_armed=park_armed)
    robot = Robot()
    own_camera = camera is None
    if own_camera:
        camera = Camera.instance()
    log = RunLogger(name, {'baseline': baseline, 'use_curve': use_curve, 'seconds': seconds,
                           'stop_only': stop_only, 'pass_side': pass_side,
                           'battery_start_v': round(battery.volts, 2)})
    recorder = Recorder(period=1.0 / RECORD_HZ)
    recorder.start('drive_' + name, {'mode': 'drive', 'curves_trusted': False, 'log': log.dir, 'baseline': baseline,
                                     'use_curve': use_curve, 'frame_width': camera.width, 'frame_height': camera.height})
    frames, saver = start_frame_saver(recorder)
    watchdog = MotorWatchdog(robot)
    finder = FindLane(perception, robot, camera, watchdog, battery)
    reason = 'time up'
    try:
        frame = perception.warm_up(camera)  # the first model calls are slow: do them with the motors off
        if leave:
            perception.pale_tape = True  # the lot in the evening light, too
            if not in_lot(perception.observe(frame)):
                raise NotInLot()
            decision.leave_lot(leave, time.time())
        else:
            frame = wait_for_lane(camera, perception, frame)
        watchdog.start()  # from here on the motors stop by themselves if the loop stops feeding it
        last_lane_x = 0.0  # where the lane was last seen: tells LINE_RECOVERY which way to look first
        history = collections.deque(maxlen=UNDO_STEPS)  # (dt, left, right) of the recent steps, for the undo
        start = last = last_saved = time.time()
        if on_step is not None:  # the search takes many seconds: the cockpit shows each frame it looks at
            finder.on_frame = lambda seen, p: on_step(seen, dict(
                time=time.time() - start, mode=LINE_RECOVERY, phase=finder.stage, lane_visible=p['lane_visible'],
                lane_x=p['lane_x'], curve_class=p['curve_class'], cup_visible=p['cup_visible'],
                battery_v=battery.volts))
        while time.time() - start < seconds:
            if stop_event is not None and stop_event.is_set():
                reason = 'stopped by hand'
                break
            waited = time.time()
            frame = wait_for_new_frame(camera, frame)
            now = time.time()
            dt, last = max(now - last, 1e-3), now
            percept = perception.observe(frame)  # perception: what the camera shows
            seen = time.time()
            if now - last_saved >= 1.0 / RECORD_HZ:
                last_saved = now
                try:
                    frames.put_nowait(frame)
                except queue.Full:
                    pass
            previous_state, state = decision.state, decision.update(percept, now)  # decision: which state
            # the lot mask runs on every frame only when it matters: parking or leaving under way, or the lot in view
            # while armed; otherwise on every LOT_EVERY-th frame
            perception.lot_every_frame = (state in (PARKING, LEAVE_PARKING)
                                          or (decision.armed() and percept['lot'] is not None))
            # the pale tape test (1.2 ms) only while parking matters: lane following keeps its loop time
            perception.pale_tape = state in (PARKING, LEAVE_PARKING) or decision.armed()

            if state == LINE_RECOVERY:  # many seconds, in small steps with their own safety checks
                with watchdog.lock:
                    robot.stop()
                followed = previous_state in FOLLOWING + (PARKING,)  # the lane is near: undo and sweep make sense
                # where the lane should be: the way the curve bends, else where it was last seen
                # (side: -1 left, 1 right, 0 no sweep)
                turn = percept['curve_dir'] if abs(percept['curve_dir']) >= config.FEEDFORWARD_MIN_DIR else last_lane_x
                side = (-1 if turn < 0 else 1) if followed else 0
                result = finder.run(history if followed else (), side, start + seconds, stop_event)
                values = dict(time=now - start, dt=dt, mode=LINE_RECOVERY, phase=result)
                log.step(**values)
                if on_step is not None:
                    on_step(finder.frame, values)
                last, frame = time.time(), finder.frame
                decision.line_recovery_done(result in FOUND, last)
                controller.reset()
                history.clear()
                if result in FOUND:
                    continue
                reason = 'lane not found by line recovery (%s)' % result
                break

            if state != previous_state and state in (OBSTACLE_AVOIDANCE, STOP):
                controller.reset()  # restart slowly afterwards, without old steering or damping memory
            if sees_lane(percept):
                last_lane_x = percept['lane_x']
            wheels = wheel_command(state, percept, decision, controller, dt, now)  # control: wheel speeds
            if wheels is None:
                robot.stop()
                reason = halt_reason(previous_state, decision)
                left = right = 0.0
            else:
                left, right = wheels
                with watchdog.lock:  # one thread at a time writes to the motors
                    robot.set_motors(left, right)
                watchdog.feed()
            acted = time.time()
            values = step_values(now - start, dt, state, percept, decision, controller, left, right, battery.check())
            # where the step time goes: waiting for the frame, and from the percept to the motor command
            values.update(wait_ms=(now - waited) * 1000.0, act_ms=(acted - seen) * 1000.0)
            log.step(**values)
            if on_step is not None:
                on_step(frame, dict(values, direction=decision.direction, pass_side=decision.pass_side(),
                                    park_armed=decision.armed()))
            history.append((dt, left, right))
            if state == HALT:
                break
    except StopRecovery as over:
        reason = str(over)
    except NoLaneAtStart:
        reason = 'no lane at start: put the robot on the lane'
    except NotInLot:
        reason = 'not in the parking lot: put the robot in the lot'
    except CameraFrozen:
        reason = 'camera frozen'
    except BatteryLow as low:
        reason = str(low)
    except KeyboardInterrupt:
        reason = 'stopped by hand'  # scripts/stop_robot.sh sends Ctrl-C (SIGINT)
    finally:
        watchdog.running = False
        robot.stop()
        if own_camera:
            camera.stop()
        try:
            frames.put(None, timeout=2.0)  # a stalled disk write must not hold up the end of the run
        except queue.Full:
            pass
        saver.join(timeout=2.0)
        recorder.stop()
        log.close(reason)
    return reason, log.dir


def main():
    """Command line entry for debugging runs: parses the options, calls run() and prints the stop reason"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--name', default='drive')
    parser.add_argument('--seconds', type=float, default=30.0)
    parser.add_argument('--baseline', action='store_true', help='constant speed, plain P steering')
    parser.add_argument('--no-curve', action='store_true', help='our steering at the baseline speed')
    parser.add_argument('--stop-only', action='store_true', help='wait in front of a cup instead of avoiding it')
    parser.add_argument('--pass-side', choices=['left', 'right'], help='side to pass cups on (default: inside of the oval)')
    args = parser.parse_args()
    reason, log_dir = run(args.name, args.seconds, args.baseline, not args.no_curve,
                          stop_only=args.stop_only, pass_side=args.pass_side)
    print('%s, log in %s' % (reason, log_dir))


if __name__ == '__main__':
    main()
