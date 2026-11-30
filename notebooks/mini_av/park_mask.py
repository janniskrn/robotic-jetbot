"""Classical detection of the parking lot with a color mask: a rectangle of yellow tape beside the lane, with a yellow
"P" at its far end (M5, PARK1).

Gives the labels of the park model (tools/park_label.py), like cup_mask.py for the cups. Driving uses it first: only a
frame with yellow tape pixels goes to the park model, which says whether it is the lot (HYBRID), and the pixels give
where the lot is.
"""

import cv2
import numpy as np

YELLOW = ((22, 80, 140), (35, 255, 255))  # HSV: tape hue 22-27, value 150-190; sunlit floor, wood: hue 16-22 (PARK1)
ROI_TOP = 0.40     # ignore everything above this fraction of the image height (chair legs, a yellow flag)
MIN_PIXELS = 25    # smallest yellow blob that counts as tape
TALL = 2.5         # blobs this many times taller than wide are legs of the couch or a chair, not tape on the floor


def yellow_mask(bgr):
    """Returns a 0/255 mask of yellow pixels below the ROI"""
    mask = cv2.inRange(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV), *YELLOW)
    mask[:int(ROI_TOP * mask.shape[0])] = 0
    return mask


def lot_pixels(bgr):
    """Returns a 0/1 mask of the yellow blobs that look like tape on the floor"""
    count, labels, stats, _ = cv2.connectedComponentsWithStats((yellow_mask(bgr) > 0).astype(np.uint8))
    keep = np.zeros(count, dtype=np.uint8)
    for i, (x, y, w, h, pixels) in enumerate(stats):
        keep[i] = i > 0 and pixels >= MIN_PIXELS and h <= TALL * w
    return keep[labels]


def find_lot(bgr):
    """Returns (center x -1..1, lowest row 0..1, pixels) of the yellow tape on the floor, or None if there is none"""
    ys, xs = np.nonzero(lot_pixels(bgr))
    if len(xs) == 0:
        return None
    height, width = bgr.shape[:2]
    return xs.mean() / (width / 2.0) - 1.0, ys.max() / float(height), int(len(xs))
