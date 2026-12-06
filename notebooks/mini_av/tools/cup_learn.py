"""Teaches the cup distances: the robot backs away from a cup in small pulses and measures after each one.

    python3 tools/cup_learn.py straight         # a label for the place; the robot starts touching the cup
    python3 tools/cup_learn.py straight 0       # last number: pulses at most; 0 measures once with the motors off

At every stop (motors off) it saves one frame and one line of measurements: where the cup mask sees the band and what
all models return on those frames. The distance comes from the band's size afterwards: 405 / sqrt(band pixels) cm.
The pulses are timed and uneven (no encoders: 2 cm on average, the first ones barely moved), so they are
not a distance.

Saves to usb/images/obstacle_survey/learn_<label>_<time>/ (stop_NN.jpg, stops.csv). Needs about 70 cm of free floor
behind the robot. Start it from the web cockpit and stop it there; the command line (inside the container)
needs the cockpit service stopped, stop it with Ctrl-C (scripts/stop_robot.sh).
"""

import csv
import math
import os
import statistics
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the driving modules
from jetbot import Camera, Robot

import config
from perception import Perception
from safety import BatteryGuard, BatteryLow, CameraFrozen, MotorWatchdog, wait_for_new_frame

SURVEY_DIR = '/workspace/usb/images/obstacle_survey'
PULSE_SECONDS = 0.2   # one pulse backwards at BACKUP_SPEED: a few cm
SETTLE_SECONDS = 0.6  # standing still before measuring: the robot has stopped rolling and the camera has caught up
STOP_FRAMES = 6       # frames measured at each stop (the obstacle and curve models run on every second one)
MAX_PULSES = 30       # at most this many pulses per run
FAR_ROW = 72          # band row above which the run ends (about a meter away)
EDGE_X = 0.85         # the run ends when the band drifts this far toward the image edge
LOST_STOPS = 3        # stops in a row without a band before the run ends
COLUMNS = ['stop', 'band_row', 'band_x', 'band_pixels', 'bands', 'cup_visible', 'cup_row', 'cup_x', 'lane_visible',
           'lane_x', 'lane_aligned', 'tape_angle', 'p_straight', 'p_gentle', 'p_sharp', 'curve_dir', 'battery_v']


def median(values):
    """Median of the numbers among values, or None if there are none"""
    numbers = [v for v in values if v is not None]
    return statistics.median(numbers) if numbers else None


def measure(camera, frame, perception, stop, volts):
    """Observes STOP_FRAMES frames standing still. Returns the last frame and one dict for stops.csv"""
    seen = []
    for _ in range(STOP_FRAMES):
        frame = wait_for_new_frame(camera, frame)
        seen.append(perception.observe(frame))
    nearest = [p['cup_bands'][0] if p['cup_bands'] else (None, None, None) for p in seen]
    row = median([b[1] for b in nearest])
    return frame, {
        'stop': stop,
        'band_row': None if row is None else row * 224,
        'band_x': median([b[0] for b in nearest]),
        'band_pixels': median([b[2] for b in nearest]),
        'bands': median([len(p['cup_bands']) for p in seen]),
        'cup_visible': median([p['cup_visible'] for p in seen]),
        'cup_row': median([p['cup_row'] * 224 for p in seen]),
        'cup_x': median([p['cup_x'] for p in seen]),
        'lane_visible': median([p['lane_visible'] for p in seen]),
        'lane_x': median([p['lane_x'] for p in seen]),
        'lane_aligned': median([int(p['lane_aligned']) for p in seen]),
        'tape_angle': median([p['tape_angle'] for p in seen]),
        'p_straight': median([p['curve_probs'][0] for p in seen]),
        'p_gentle': median([p['curve_probs'][1] for p in seen]),
        'p_sharp': median([p['curve_probs'][2] for p in seen]),
        'curve_dir': median([p['curve_dir'] for p in seen]),
        'battery_v': volts,
    }


def pulse_back(robot, watchdog, camera, frame):
    """One timed pulse backwards, then motors off. Returns the newest frame (raises CameraFrozen without new frames)"""
    since = time.time()
    while time.time() - since < PULSE_SECONDS:
        with watchdog.lock:
            robot.set_motors(-config.BACKUP_SPEED, -config.BACKUP_SPEED)
        watchdog.feed()
        frame = wait_for_new_frame(camera, frame)
    with watchdog.lock:
        robot.stop()
    return frame


def describe(row):
    """One stop as a line of text"""
    band = 'no band' if row['band_row'] is None else 'band row %3.0f x %+.2f (%d px)' % (
        row['band_row'], row['band_x'], row['band_pixels'])
    return 'stop %2d: %-30s | model cup %.2f row %3.0f x %+.2f | lane %.2f x %+.2f' % (
        row['stop'], band, row['cup_visible'], row['cup_row'], row['cup_x'], row['lane_visible'], row['lane_x'])


def run(label, pulses=MAX_PULSES, stop_event=None, on_step=None, perception=None, camera=None):
    """Backs away from the cup until the band is lost or far, the pulses are done, a safety check fails or
    stop_event is set. on_step(frame, values) after each stop; perception and camera as in drive.run (the cockpit
    passes its own). Returns the result and the folder of the stops"""
    battery = BatteryGuard()
    if not battery.start_ok():
        return 'battery %.2f V is too low: charge first' % battery.volts, None
    if perception is None:
        perception = Perception()
    else:
        perception.use_curve_model(True)  # a shared Perception: the models of a run of its own
    robot = Robot()
    own_camera = camera is None
    if own_camera:
        camera = Camera.instance()
    watchdog = MotorWatchdog(robot)
    out = os.path.join(SURVEY_DIR, 'learn_%s_%s' % (label, time.strftime('%Y-%m-%d_%H-%M-%S')))
    os.makedirs(out)
    rows = []
    result = 'all pulses done'
    try:
        frame = perception.warm_up(camera)
        watchdog.start()
        lost = 0
        seen_band = False
        for stop in range(pulses + 1):
            if stop_event is not None and stop_event.is_set():
                result = 'stopped by hand'
                break
            if stop > 0:
                frame = pulse_back(robot, watchdog, camera, frame)
            time.sleep(SETTLE_SECONDS)
            frame = wait_for_new_frame(camera, camera.value)
            frame, row = measure(camera, frame, perception, stop, battery.check())
            rows.append(row)
            cv2.imwrite(os.path.join(out, 'stop_%02d.jpg' % stop), frame)
            if on_step is not None:
                on_step(frame, dict(mode='CUP_LEARN', phase=describe(row), lane_visible=row['lane_visible'],
                                    lane_x=row['lane_x'], cup_visible=row['cup_visible'], battery_v=row['battery_v'],
                                    band_cm=None if row['band_pixels'] is None
                                    else config.CUP_SIZE_CM / math.sqrt(row['band_pixels'])))
            seen_band = seen_band or row['band_row'] is not None  # touching the cup, the band can be below the view
            lost = lost + 1 if row['band_row'] is None and seen_band else 0
            if lost >= LOST_STOPS:
                result = 'band lost'
                break
            if row['band_row'] is not None and row['band_row'] < FAR_ROW:
                result = 'cup far away'
                break
            before = rows[-2]['band_x'] if stop > 0 else None
            if row['band_x'] is not None and before is not None and abs(before) < abs(row['band_x']) and abs(
                    row['band_x']) > EDGE_X:  # moving outward: a cup beside the robot starts at the edge and moves in
                result = 'band moving out of the image'
                break
    except KeyboardInterrupt:
        result = 'stopped by hand'
    except CameraFrozen:
        result = 'camera frozen'
    except BatteryLow as low:
        result = str(low)
    finally:
        watchdog.running = False
        with watchdog.lock:
            robot.stop()
        if own_camera:
            camera.stop()
    with open(os.path.join(out, 'stops.csv'), 'w') as f:
        writer = csv.DictWriter(f, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return '%s: %d stops, battery %.2f V' % (result, len(rows), battery.volts), out


def main():
    """From a terminal (cockpit service stopped): python3 tools/cup_learn.py <label> [pulses]; one calibration
    run, then prints the result and the folder of the saved frames"""
    label = sys.argv[1]
    pulses = int(sys.argv[2]) if len(sys.argv) > 2 else MAX_PULSES
    result, out = run(label, pulses, on_step=lambda frame, values: print(values['phase']))
    print('%s, saved in %s' % (result, out))


if __name__ == '__main__':
    main()
