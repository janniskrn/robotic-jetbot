"""Camera-to-wheel delay from a delay motion test (tools/motion_test.py delay): the time from a step in the turn
command until the camera frames show the turn changing.

    python3 tools/delay.py <test folder> ...    # usb/images/datasets/<time>_delay_test

The turn rate seen by the camera is the horizontal image shift between two frames (phase correlation, no model),
divided by the capture time between them (whole camera frames: arrival times jitter); blurred frames are left
out, median of 5 frames. For each step in the command (left minus right wheel):
  onset: first frame whose turn rate moved away from the level before the step by more than ONSET_SHARE of the
         step's full change (and more than ONSET_NOISE times the straight-driving noise)
  half:  first frame that reached half of the full change
Both measured from the command to the arrival of that frame, as the control loop would get it.
"""

import csv
import os
import sys

import cv2
import numpy as np

BEFORE = 0.2          # seconds before a step: the turn-rate level before it
AFTER = (0.5, 0.8)    # seconds after a step: the turn-rate level it settles at (the steps last 0.8 s)
ONSET_SHARE = 0.2     # share of the full change that counts as the start of the response
ONSET_NOISE = 3.0     # and at least this many standard deviations of the noise before the step
SKIP_START = 0.5      # seconds of speeding up at the start, not used
MIN_RESPONSE = 0.1    # phase correlations below this are motion blur, not a shift: left out and interpolated
CAMERA_FPS = 30       # frames are captured at a steady 30 per second; their arrival times jitter by +-10 ms


def turn_rates(folder):
    """Rows of frames.csv, and per frame the horizontal image shift rate (pixels per second) since the frame
    before (the first frame gets 0)"""
    rows = list(csv.DictReader(open(os.path.join(folder, 'frames.csv'))))
    gray = [np.float32(cv2.cvtColor(cv2.imread(os.path.join(folder, r['frame'])), cv2.COLOR_BGR2GRAY))
            for r in rows]
    window = cv2.createHanningWindow(gray[0].shape[::-1], cv2.CV_32F)
    seen = np.array([float(r['frame_time']) for r in rows])
    rates = [0.0]
    for i in range(1, len(rows)):
        (dx, _), response = cv2.phaseCorrelate(gray[i - 1], gray[i], window)
        captured = max(1, round((seen[i] - seen[i - 1]) * CAMERA_FPS)) / CAMERA_FPS
        rates.append(dx / captured if response >= MIN_RESPONSE else np.nan)
    rates = np.array(rates)
    good = ~np.isnan(rates)
    rates = np.interp(seen, seen[good], rates[good])
    smooth = rates.copy()
    smooth[2:-2] = np.median([rates[k:len(rates) - 4 + k] for k in range(5)], axis=0)  # removes 1-2 frame spikes
    return rows, seen, smooth


def delays(folder):
    """(direction of the step, onset seconds, half seconds) for each step in the turn command"""
    rows, seen, rate = turn_rates(folder)
    command = np.array([float(r['left']) - float(r['right']) for r in rows])
    sent = np.array([float(r['time']) for r in rows])  # the command of row i is sent at sent[i]
    steps = [i for i in range(1, len(rows)) if rows[i]['phase'] == 'steps' and abs(command[i] - command[i - 1]) > 0.05
             and sent[i] > SKIP_START]
    found = []
    for i in steps:
        t0 = sent[i]
        before = rate[(seen > t0 - BEFORE) & (seen <= t0)]
        after = rate[(seen > t0 + AFTER[0]) & (seen <= t0 + AFTER[1])]
        if len(before) < 2 or len(after) < 2:
            continue
        level, change = before.mean(), after.mean() - before.mean()
        threshold = max(ONSET_SHARE * abs(change), ONSET_NOISE * before.std())
        later = np.where(seen > t0)[0]
        moved = [j for j in later if np.sign(change) * (rate[j] - level) > threshold]
        if threshold >= 0.5 * abs(change):  # too noisy before the step (turning, blurred) to see the start
            moved = []
        halfway = [j for j in later if np.sign(change) * (rate[j] - level) > 0.5 * abs(change)]
        direction = 'to left' if command[i] < command[i - 1] else 'to right'
        found.append((direction, seen[moved[0]] - t0 if moved else None,
                      seen[halfway[0]] - t0 if halfway else None, change))
    return found


def main():
    """Prints onset and half time of every step in the delay test folders given as arguments, then the medians"""
    onsets, halves = [], []
    for folder in sys.argv[1:]:
        for direction, onset, half, change in delays(folder):
            print('%-40s step %-8s onset %s  half %s  change %.0f px/s' % (
                os.path.basename(folder.rstrip('/')), direction,
                '-' if onset is None else '%3.0f ms' % (1000 * onset),
                '-' if half is None else '%3.0f ms' % (1000 * half), change))
            if onset is not None:
                onsets.append(onset)
            if half is not None:
                halves.append(half)
    if onsets:
        print('onset median %.0f ms (%.0f to %.0f), half median %.0f ms (%.0f to %.0f), %d steps' % (
            1000 * np.median(onsets), 1000 * min(onsets), 1000 * max(onsets),
            1000 * np.median(halves), 1000 * min(halves), 1000 * max(halves), len(onsets)))


if __name__ == '__main__':
    main()
