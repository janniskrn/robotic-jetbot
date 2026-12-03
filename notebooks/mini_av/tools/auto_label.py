"""Computes the training labels for recorded dataset sessions with the color masks (lane_mask.py, cup_mask.py).

Input: session folders with frame_*.jpg (224x224 camera frames) and session.json. Output per session: labels.csv, the
label file train.py reads for the lane, curve and obstacle models, and review sheets (see below).
Method: the blue tape is segmented by an HSV color threshold (lane_mask.blue_mask); the lane center is found from the
tape lines at a lookahead row (LaneTracker); the curve is the second difference of the lane center over three rows;
the cup is the red band found by cup_mask.find_cup. The frames are processed in order, because the trackers and the
single-line rule use the previous frame.

For every frame of a session it writes labels.csv:
    frame          image file name
    tape_visible   1 if blue tape is visible on the floor at all
    lines_seen     lane lines crossing the lookahead row (0, 1 or 2)
    lane_visible   1 if the lane is seen properly: both lines leaning the right way, or one line
                   shortly after such a frame (sharp curve); 0 otherwise (for example turned sideways)
    lane_x         lane center at the lookahead row, -1 (left edge) .. 1 (right edge); empty if lane_visible is 0
    curve_value    bend of the lane center path over three rows ahead (signed, negative = left, 0 = straight);
                   empty if not measurable
    curve_class    straight / gentle / sharp from |curve_value|; empty if curve_value is empty
                   Curve labels only come from sessions driven on the lane center: in weave and spin
                   sessions the robot is at an angle, and lens distortion then fakes a bend.
    cup_visible    1 if a red-band obstacle cup is seen (cup_mask.py), 0 otherwise
    cup_row        lower edge of the cup's red band, 0 (top) .. 1 (bottom of the image); empty without a cup
    cup_x          center of the band, -1 (left edge) .. 1 (right edge); empty without a cup
    label_source   color_mask
    reviewed       0 until a person has checked the frame

It also draws review sheets (labels drawn on the frames) into usb/images/review/<session>/.

Run from this folder, on the robot or on the workstation:
    python3 tools/auto_label.py /home/jetbot/usb/images/datasets/<session> [more sessions...]
"""

import csv
import glob
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the driving modules
from cup_mask import find_cup
from lane_mask import LOOKAHEAD_ROW, LaneTracker, blue_mask, is_left_line, line_centers

MIN_TAPE_PIXELS = 150   # tape pixels on the floor (224x224 image) that count as "tape visible"
# (row, lane width): rows (fraction of image height) where the lane center is measured for the bend, equally
# spaced, each with the lane width in pixels measured there on a straight.
CURVE_ROWS = [(0.55, 123), (0.675, 172), (0.80, 208)]
GENTLE_CURVE = 0.02     # |curve_value| from here on is a gentle curve (set from three labeled laps)
SHARP_CURVE = 0.045     # |curve_value| from here on is a sharp curve (couch curve: 0.05-0.10)
LANE_WIDTH_RANGE = (100, 215)  # pixels two lines at the lookahead row may be apart to be this lane (162 on a straight)
MAX_SINGLE_LINE_RUN = 4  # frames (1 s at 4 Hz) a single line is trusted after a frame with both lines
MAX_SINGLE_LINE_JUMP = 40  # pixels the lane center may move between frames when only one line is seen
SHEET_COLUMNS = 6
SHEET_ROWS = 5
REVIEW_ROOT = '/home/jetbot/usb/images/review'


def curve_value(centers, width):
    """Bend of the lane center path: second difference of the centers at far, middle and near row.

    A straight lane gives about 0 even when the robot is off-center or at an angle, because then the
    center path is a straight (tilted) line. Divided by the image width; the sign says left or right.
    """
    if None in centers:
        return None
    far, middle, near = centers
    return (far - 2.0 * middle + near) / width


def both_lines_proper(mask, lines):
    """True if exactly two lines are seen, about one lane width apart, and at least one leans the right way.

    In curves both lines lean the same way, so one correct lean is enough; the lean is unknown (None)
    when a line leaves the image in the closer row, which also counts as fine.
    """
    if len(lines) != 2 or not LANE_WIDTH_RANGE[0] <= lines[1] - lines[0] <= LANE_WIDTH_RANGE[1]:
        return False
    return is_left_line(mask, lines[0]) is not False or is_left_line(mask, lines[1]) is not True


def curve_class(value):
    """'straight', 'gentle' or 'sharp' from |curve value|; '' (no label) if the curve could not be measured"""
    if value is None:
        return ''
    if abs(value) >= SHARP_CURVE:
        return 'sharp'
    return 'gentle' if abs(value) >= GENTLE_CURVE else 'straight'


def centered_driving(session_dir):
    """True if the session was driven on the lane center (no weaving, no turns in place while driving,
    no turning around at cups)"""
    with open(os.path.join(session_dir, 'session.json')) as f:
        session = json.load(f)
    if 'curves_trusted' in session:  # driving runs: False by default, set True by hand after checking the log
        return bool(session['curves_trusted'])
    return not session.get('weave') and not session.get('spin_every') and not session.get('cup_stop')


def turn_around_frames(session_dir):
    """Names of the frames saved while the robot turned around at the start (no lane center in auto_labels.csv)"""
    path = os.path.join(session_dir, 'auto_labels.csv')
    with open(os.path.join(session_dir, 'session.json')) as f:
        if not json.load(f).get('turn_around') or not os.path.exists(path):
            return set()
    names = set()
    with open(path) as f:
        for row in csv.DictReader(f):
            if row['lane_center_x'] != '':
                break
            names.add(row['frame'])
    return names


def compute_labels(session_dir, curves_trusted):
    """Label rows (dicts with the labels.csv columns) for every frame of a session; nothing is written.

    curves_trusted: give curve labels at all (replay.py uses the bend of every session to find the section)
    A frame counts as lane_visible while both lines are seen properly, or for at most MAX_SINGLE_LINE_RUN frames
    after such a frame with a single line whose center moved less than MAX_SINGLE_LINE_JUMP pixels (sharp curve,
    where the second line leaves the image).
    """
    frames = sorted(glob.glob(os.path.join(session_dir, 'frame_*.jpg')))
    turning = turn_around_frames(session_dir)
    width = cv2.imread(frames[0]).shape[1]
    tracker = LaneTracker(width)
    curve_trackers = [LaneTracker(width, row, lane_width) for row, lane_width in CURVE_ROWS]
    rows = []
    single_line_run = MAX_SINGLE_LINE_RUN  # no trusted frame yet
    last_center = None
    for path in frames:
        image = cv2.imread(path)
        mask = blue_mask(image)
        lines = line_centers(mask)
        center = tracker.update(mask)
        bend = curve_value([t.update(mask) for t in curve_trackers], width)
        if both_lines_proper(mask, lines):
            single_line_run = 0
        elif (len(lines) == 1 and single_line_run < MAX_SINGLE_LINE_RUN and center is not None
              and abs(center - last_center) <= MAX_SINGLE_LINE_JUMP):
            single_line_run += 1
        else:
            single_line_run = MAX_SINGLE_LINE_RUN
        visible = center is not None and single_line_run < MAX_SINGLE_LINE_RUN
        if not visible or not curves_trusted or os.path.basename(path) in turning:
            bend = None
        if not visible:
            center = None
        last_center = center
        cup = find_cup(image)
        rows.append({
            'frame': os.path.basename(path),
            'tape_visible': int(np.count_nonzero(mask) >= MIN_TAPE_PIXELS),
            'lines_seen': len(lines),
            'lane_visible': int(visible),
            'lane_x': '' if center is None else round(2.0 * center / width - 1.0, 4),
            'curve_value': '' if bend is None else round(bend, 4),
            'curve_class': curve_class(bend),
            'cup_visible': int(cup is not None),
            'cup_row': '' if cup is None else round(cup[1] / float(image.shape[0]), 4),
            'cup_x': '' if cup is None else round(2.0 * cup[0] / width - 1.0, 4),
            'label_source': 'color_mask',
            'reviewed': 0,
        })
    return rows


def label_session(session_dir):
    """Writes labels.csv for one session and returns its rows"""
    rows = compute_labels(session_dir, centered_driving(session_dir))
    with open(os.path.join(session_dir, 'labels.csv'), 'w') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def draw(image, row):
    """Draws the labels onto a copy of the frame"""
    out = image.copy()
    h, w = out.shape[:2]
    out[blue_mask(image) > 0] = (0, 0, 255)
    y = int(LOOKAHEAD_ROW * h)
    cv2.line(out, (0, y), (w - 1, y), (0, 255, 0), 1)
    if row['lane_x'] != '':
        x = int((row['lane_x'] + 1.0) / 2.0 * w)
        cv2.circle(out, (x, y), 6, (0, 255, 255), 2)
    if row['cup_visible']:
        cup_x, cup_y = int((row['cup_x'] + 1.0) / 2.0 * w), int(row['cup_row'] * h)
        cv2.rectangle(out, (cup_x - 8, cup_y - 8), (cup_x + 8, cup_y), (0, 255, 0), 2)
    text = '%s L%d %s%s' % (row['frame'][6:11], row['lane_visible'], row['curve_class'] or '-',
                            ' C%d' % int(row['cup_row'] * h) if row['cup_visible'] else '')
    cv2.putText(out, text, (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
    cv2.putText(out, text, (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    return out


def write_review_sheets(session_dir, rows):
    """Saves every frame with its labels, 30 per sheet, for the visual check"""
    out_dir = os.path.join(REVIEW_ROOT, os.path.basename(session_dir.rstrip('/')))
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    per_sheet = SHEET_COLUMNS * SHEET_ROWS
    for start in range(0, len(rows), per_sheet):
        tiles = [draw(cv2.imread(os.path.join(session_dir, r['frame'])), r) for r in rows[start:start + per_sheet]]
        tiles += [np.zeros_like(tiles[0])] * (per_sheet - len(tiles))
        grid = [np.hstack(tiles[i:i + SHEET_COLUMNS]) for i in range(0, per_sheet, SHEET_COLUMNS)]
        cv2.imwrite(os.path.join(out_dir, 'sheet_%03d.jpg' % (start // per_sheet)), np.vstack(grid))


if __name__ == '__main__':
    for session in sys.argv[1:]:
        labeled = label_session(session)
        write_review_sheets(session, labeled)
        classes = [r['curve_class'] for r in labeled]
        print('%s: %d frames, tape visible %d, lane visible %d, straight %d, gentle %d, sharp %d' % (
            os.path.basename(session.rstrip('/')), len(labeled), sum(r['tape_visible'] for r in labeled),
            sum(r['lane_visible'] for r in labeled), classes.count('straight'), classes.count('gentle'),
            classes.count('sharp')))
