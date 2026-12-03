"""Parking lot detector: finds the yellow tape of the lot (a rectangle beside the lane with a yellow "P" at its far end)
with an HSV color threshold taken relative to the floor around each pixel.

Input: one camera frame (BGR, uint8, height x width x 3). Output: find_lot returns the tape's position as
(center x, lowest row, pixels, highest row), or None if there is no tape. perception.py runs it on every
LOT_EVERY-th frame (every frame while parking); only a frame with yellow tape goes to the park model, which says
whether the tape is the lot. The mask supplies where the lot is, the park model whether it is one. The same mask
gives the training labels of the park model (tools/park_label.py), like cup_mask.py does for the cups.

Method:
  1. Convert the part of the frame below ROI_TOP to HSV.
  2. A pixel is tape if its hue is in HUE, its value at least VALUE_MIN, its saturation at least SAT_MIN and at
     least SAT_ABOVE above the mean saturation of the LOCAL x LOCAL pixels around it (box filter). The test against
     the local floor accepts the pale tape in window glare and rejects a large, evenly lit sunlit floor patch.
  3. Label the 8-connected components of the mask (connected components) and drop blobs with fewer than MIN_PIXELS
     pixels or taller than TALL times their width (legs of a chair or couch).
  4. Report the mean column and the lowest and highest row of the remaining pixels.
"""

import cv2
import numpy as np

HUE = (15, 35)     # accepted OpenCV hue (0-180); the tape measures 22-27, in the window glare 17-23
VALUE_MIN = 140    # minimum brightness (0-255): tape measures 150-200, wooden chair legs and floor objects 101-137
SAT_MIN = 40       # minimum saturation (0-255); the tape in window glare is pale, with saturation 45-80
SAT_ABOVE = 25     # tape must be this much more saturated than the mean of the floor around it (LOCAL x LOCAL pixels)
LOCAL = 25         # side in pixels of the box that averages the floor saturation around a pixel
ROI_TOP = 0.40     # ignore everything above this fraction of the image height (chair legs, a yellow flag)
MIN_PIXELS = 25    # smallest yellow blob in pixels that counts as tape
TALL = 2.5         # a blob more than this many times taller than wide is a leg of the couch or a chair, not tape


def yellow_mask(bgr):
    """Returns a boolean mask (frame height x width) of the pixels that pass the HSV tape test, see the module
    docstring. Only the rows below ROI_TOP are converted and tested, which keeps it cheap enough for the driving
    loop; the rows above stay False."""
    top = int(ROI_TOP * bgr.shape[0])
    hue, sat, value = cv2.split(cv2.cvtColor(bgr[top:], cv2.COLOR_BGR2HSV))
    around = cv2.blur(sat, (LOCAL, LOCAL))
    mask = np.zeros(bgr.shape[:2], dtype=bool)
    mask[top:] = ((hue >= HUE[0]) & (hue <= HUE[1]) & (value >= VALUE_MIN) & (sat >= SAT_MIN)
                  & (sat.astype(np.int16) - around >= SAT_ABOVE))
    return mask


def lot_pixels(bgr):
    """Returns a 0/1 mask (uint8, frame size) of the yellow blobs that look like tape: connected components of
    yellow_mask with at least MIN_PIXELS pixels and a height of at most TALL times the width. Label 0 is the
    background of the labeling and never kept."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(yellow_mask(bgr).astype(np.uint8))
    keep = np.zeros(count, dtype=np.uint8)
    for i, (x, y, w, h, pixels) in enumerate(stats):
        keep[i] = i > 0 and pixels >= MIN_PIXELS and h <= TALL * w
    return keep[labels]


def draw(picture, bgr):
    """Paints the lot's tape pixels orange on picture and returns it. picture is bgr enlarged by a whole factor, as
    situation.picture makes it; the mask is scaled up by the same factor (nearest neighbor). Used for the cockpit
    overlay."""
    scale = picture.shape[0] // bgr.shape[0]
    mask = cv2.resize(lot_pixels(bgr), None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    picture[mask > 0] = (0, 140, 255)
    return picture


def find_lot(bgr):
    """Returns (center x, lowest row, pixels, highest row) of all tape pixels of lot_pixels, or None if there are none.
    center x: mean column, -1 at the left edge of the image, 1 at the right edge. Rows are fractions of the image
    height, 0 at the top, 1 at the bottom: the lowest row is the tape nearest to the robot, the highest row the
    farthest. pixels: number of tape pixels. Facing the lot, the highest tape is the top of the P beyond the lot's end
    line; it comes down the image as the robot drives in."""
    pixels = lot_pixels(bgr)
    ys, xs = np.nonzero(pixels)
    if len(xs) == 0:
        return None
    height, width = bgr.shape[:2]
    return xs.mean() / (width / 2.0) - 1.0, ys.max() / float(height), int(len(xs)), ys.min() / float(height)
