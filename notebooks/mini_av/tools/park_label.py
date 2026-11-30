"""Labels for the park model (PARK1) from the yellow mask (park_mask.py). Writes park_labels.csv into each session;
the session's labels.csv (lane, curve, cup) stays as it is.

    python3 tools/park_label.py /home/jetbot/usb/images/datasets/<session> [more sessions...]

Columns: frame, lot_visible (1, 0, or empty = left out), lot_row and lot_x (empty without a lot), lot_pixels (mask).
Sessions recorded before the lot was taped (LOT_TAPED) are all 0: their yellow-looking spots (paper bits, wood) teach
the model what is not the lot. In later sessions the mask decides; a small blob (below LOT_MIN_PIXELS) is left out,
too unsure either way. Draws a review sheet of the lot frames to usb/images/review/park/<session>.jpg.
"""

import csv
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the driving modules
from park_mask import find_lot, lot_pixels

LOT_TAPED = '2026-11-26'  # sessions before this date show no lot (the first one with it: 2026-11-26_04-59-58)
LOT_MIN_PIXELS = 40       # yellow pixels from which a frame of a later session counts as showing the lot
REVIEW_DIR = '/home/jetbot/usb/images/review/park'
SHEET_COLUMNS = 8
SHEET_MAX = 64            # lot frames per review sheet


def label_session(session_dir):
    """Writes park_labels.csv for one session and returns its rows"""
    before = os.path.basename(session_dir.rstrip('/')) < LOT_TAPED
    rows = []
    for path in sorted(glob.glob(os.path.join(session_dir, 'frame_*.jpg'))):
        lot = find_lot(cv2.imread(path))
        pixels = lot[2] if lot else 0
        visible = 0 if before or pixels == 0 else (1 if pixels >= LOT_MIN_PIXELS else '')
        rows.append({'frame': os.path.basename(path), 'lot_visible': visible,
                     'lot_row': round(lot[1], 4) if visible == 1 else '',
                     'lot_x': round(lot[0], 4) if visible == 1 else '', 'lot_pixels': pixels})
    with open(os.path.join(session_dir, 'park_labels.csv'), 'w') as f:
        writer = csv.DictWriter(f, fieldnames=['frame', 'lot_visible', 'lot_row', 'lot_x', 'lot_pixels'])
        writer.writeheader()
        writer.writerows(rows)
    return rows


def draw(image, row):
    """The frame with the lot pixels in magenta and the labeled lowest row and x as a cross"""
    out = image.copy()
    out[lot_pixels(image) > 0] = (255, 0, 255)
    h, w = out.shape[:2]
    if row['lot_visible'] == 1:
        cv2.drawMarker(out, (int((row['lot_x'] + 1) * w / 2), int(row['lot_row'] * h)), (0, 255, 0),
                       cv2.MARKER_CROSS, 14, 2)
    cv2.putText(out, row['frame'][6:11], (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 2)
    return out


def write_review_sheet(session_dir, rows):
    """One sheet with the frames that have yellow pixels (the lot, or a spot the mask took for tape)"""
    shown = [r for r in rows if r['lot_pixels'] > 0][:SHEET_MAX]
    if not shown:
        return
    tiles = [draw(cv2.imread(os.path.join(session_dir, r['frame'])), r) for r in shown]
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % SHEET_COLUMNS)
    grid = np.vstack([np.hstack(tiles[i:i + SHEET_COLUMNS]) for i in range(0, len(tiles), SHEET_COLUMNS)])
    if not os.path.isdir(REVIEW_DIR):
        os.makedirs(REVIEW_DIR)
    cv2.imwrite(os.path.join(REVIEW_DIR, os.path.basename(session_dir.rstrip('/')) + '.jpg'), grid)


if __name__ == '__main__':
    for session in sys.argv[1:]:
        labeled = label_session(session)
        write_review_sheet(session, labeled)
        print('%s: %d frames, lot %d, left out %d' % (
            os.path.basename(session.rstrip('/')), len(labeled), sum(r['lot_visible'] == 1 for r in labeled),
            sum(r['lot_visible'] == '' for r in labeled)))
