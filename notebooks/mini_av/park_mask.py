"""Classical detection of the parking lot with a color mask: a rectangle of yellow tape beside the lane, with a yellow
"P" at its far end (M5, PARK1).

Gives the labels of the park model (tools/park_label.py), like cup_mask.py for the cups. Driving uses it first: only a
frame with yellow tape pixels goes to the park model, which says whether it is the lot (HYBRID), and the pixels give
where the lot is.

Tape counts by its color against the floor right around it: in the window glare the tape is pale (saturation 45-80),
but still more saturated than the floor next to it; a sunlit floor patch is large and even, so it stays out.
"""

import cv2
import numpy as np

HUE = (15, 35)     # tape hue 22-27, in the window glare 17-23 (OpenCV hue 0-180)
VALUE_MIN = 140    # tape value 150-200; wooden chair legs and floor objects (101-137) stay out
SAT_MIN = 40
SAT_ABOVE = 25     # saturation above the mean of the floor around it (LOCAL x LOCAL pixels)
LOCAL = 25
ROI_TOP = 0.40     # ignore everything above this fraction of the image height (chair legs, a yellow flag)
MIN_PIXELS = 25    # smallest yellow blob that counts as tape
TALL = 2.5         # blobs this many times taller than wide are legs of the couch or a chair, not tape on the floor
MID_ROW = 0.56     # facing the lot, the row where its middle is measured between its two side lines (PARK12)
MID_WIDTH = 60     # pixels the two side lines are apart there at least (one line alone gives no middle)


def yellow_mask(bgr):
    """Returns a True/False mask of yellow tape pixels below the ROI"""
    hue, sat, value = cv2.split(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV))
    around = cv2.blur(sat, (LOCAL, LOCAL))
    mask = ((hue >= HUE[0]) & (hue <= HUE[1]) & (value >= VALUE_MIN) & (sat >= SAT_MIN)
            & (sat.astype(np.int16) - around >= SAT_ABOVE))
    mask[:int(ROI_TOP * mask.shape[0])] = False
    return mask


def lot_pixels(bgr):
    """Returns a 0/1 mask of the yellow blobs that look like tape on the floor"""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(yellow_mask(bgr).astype(np.uint8))
    keep = np.zeros(count, dtype=np.uint8)
    for i, (x, y, w, h, pixels) in enumerate(stats):
        keep[i] = i > 0 and pixels >= MIN_PIXELS and h <= TALL * w
    return keep[labels]


def draw(picture, bgr):
    """Paints the lot's tape pixels orange on picture (bgr enlarged by a whole factor, as situation.picture does)"""
    scale = picture.shape[0] // bgr.shape[0]
    mask = cv2.resize(lot_pixels(bgr), None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    picture[mask > 0] = (0, 140, 255)
    return picture


def find_lot(bgr):
    """Returns (center x -1..1, lowest row 0..1, pixels, highest row 0..1, middle x -1..1 or None, P x -1..1) of the
    yellow tape on the floor, or None if there is none. Facing the lot: the highest tape is the top of the P beyond
    its end line, it comes down as the robot drives in (PARK3); middle x is halfway between the two side lines at
    MID_ROW, a point on the lot's center line ahead of the robot (PARK12); P x is the center of the piece with the
    highest tape, the P, which stays in view while the robot backs out (PARK16)"""
    pixels = lot_pixels(bgr)
    ys, xs = np.nonzero(pixels)
    if len(xs) == 0:
        return None
    height, width = bgr.shape[:2]
    count, labels, stats, _ = cv2.connectedComponentsWithStats(pixels)
    p = 1 + int(np.argmin(stats[1:, cv2.CC_STAT_TOP]))
    p_x = (stats[p, cv2.CC_STAT_LEFT] + stats[p, cv2.CC_STAT_WIDTH] / 2.0) / (width / 2.0) - 1.0
    row = int(MID_ROW * height)
    columns = np.nonzero(pixels[row - 1:row + 2].any(axis=0))[0]
    middle = None
    if len(columns) and columns.max() - columns.min() >= MID_WIDTH:
        middle = (columns.min() + columns.max()) / float(width) - 1.0
    return xs.mean() / (width / 2.0) - 1.0, ys.max() / float(height), int(len(xs)), ys.min() / float(height), middle, p_x
