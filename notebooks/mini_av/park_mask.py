"""Parking lot detector: finds the yellow tape of the lot (a rectangle beside the lane with a yellow "P" at its far end)
with an HSV color threshold taken relative to the floor around each pixel.

Input: one camera frame (BGR, uint8, height x width x 3). Output: find_lot returns the tape's position as
(center x, lowest row, pixels, highest row, middle x), or None if there is no tape. perception.py runs it on every
LOT_EVERY-th frame (every frame while parking); only a frame with yellow tape goes to the park model, which says
whether the tape is the lot. The mask supplies where the lot is, the park model whether it is one. The same mask
gives the training labels of the park model (tools/park_label.py), like cup_mask.py does for the cups.

Method:
  1. Convert the part of the frame below ROI_TOP to HSV.
  2. A pixel is tape if its hue is in HUE, its value at least VALUE_MIN, its saturation at least SAT_MIN and at
     least SAT_ABOVE above the mean saturation of the LOCAL x LOCAL pixels around it (box filter). The test against
     the local floor accepts the pale tape in window glare and rejects a large, evenly lit sunlit floor patch.
     While parking (pale=True) a pixel also counts as tape if, with the value test, it is yellower (min(R, G) - B)
     than both the floor around it and the median floor by YELLOWER: in the evening light the camera's white balance
     turns the floor bluish and the tape pale yellow-green (hue 36-47, less saturated than the floor), and the HSV
     test finds nothing. Red cup bands are not yellower (G is low). Off while driving: it costs 1.2 ms a frame.
  3. Label the 8-connected components of the mask (connected components) and drop blobs with fewer than MIN_PIXELS
     pixels or taller than TALL times their width (legs of a chair or couch).
  4. Report the mean column and the lowest and highest row of the remaining pixels, and the lot's middle: in the rows
     where the tape spans the lot from side to side, the point halfway between its leftmost and rightmost pixel lies
     on the lot's center line (lot_middle). Parking steers on it.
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
YELLOWER = 20      # pale tape is this much yellower than the floor around it and than the median floor; evening light:
                   # tape about +20, floor -20 to -33; 0 of 642 frames without the lot had such a blob
MID_STEP = 4       # pixels between the image rows in which the lot's middle is measured
MID_WIDTH = 80     # tape at least this wide in a row spans the lot from side to side; the P alone is narrower (21-58)


def yellow_mask(bgr, pale=False):
    """Returns a boolean mask (frame height x width) of the pixels that pass the HSV tape test, and with pale=True
    also those of the pale tape test, see the module docstring. Only the rows below ROI_TOP are converted and tested,
    which keeps it cheap enough for the driving loop; the rows above stay False."""
    top = int(ROI_TOP * bgr.shape[0])
    part = bgr[top:]
    hue, sat, value = cv2.split(cv2.cvtColor(part, cv2.COLOR_BGR2HSV))
    around = cv2.blur(sat, (LOCAL, LOCAL))
    tape = (hue >= HUE[0]) & (hue <= HUE[1]) & (sat >= SAT_MIN) & (sat.astype(np.int16) - around >= SAT_ABOVE)
    if pale:
        yellow = cv2.subtract(cv2.min(part[:, :, 2], part[:, :, 1]), part[:, :, 0], dtype=cv2.CV_16S)
        floor = np.median(yellow[::4, ::4])  # every 4th pixel: the floor fills most of the view
        tape |= (yellow - cv2.blur(yellow, (LOCAL, LOCAL)) >= YELLOWER) & (yellow >= floor + YELLOWER)
    mask = np.zeros(bgr.shape[:2], dtype=bool)
    mask[top:] = tape & (value >= VALUE_MIN)
    return mask


def lot_pixels(bgr, pale=False):
    """Returns a 0/1 mask (uint8, frame size) of the yellow blobs that look like tape: connected components of
    yellow_mask (pale: with the pale tape test) with at least MIN_PIXELS pixels and a height of at most TALL times
    the width. Label 0 is the background of the labeling and never kept."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(yellow_mask(bgr, pale).astype(np.uint8))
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


def lot_middle(pixels):
    """x (-1..1) of the lot's center line ahead of the robot, or None. In every MID_STEP-th row the middle between the
    leftmost and the rightmost tape pixel is a point on the center line when they are at least MID_WIDTH apart: the
    two side lines, or the end line from corner to corner. The median over those rows. A centered robot that points
    along the lot reads about 0 in every row; a robot beside the center line or turned reads off to one side."""
    rows = pixels[::MID_STEP] > 0
    left = rows.argmax(axis=1)
    right = rows.shape[1] - 1 - rows[:, ::-1].argmax(axis=1)
    wide = rows.any(axis=1) & (right - left >= MID_WIDTH)
    if not wide.any():
        return None
    return float(np.median(left[wide] + right[wide])) / rows.shape[1] - 1.0


def find_lot(bgr, pale=False):
    """Returns (center x, lowest row, pixels, highest row, middle x) of all tape pixels of lot_pixels, or None if there
    are none. center x: mean column, -1 at the left edge of the image, 1 at the right edge. Rows are fractions of the
    image height, 0 at the top, 1 at the bottom: the lowest row is the tape nearest to the robot, the highest row the
    farthest. pixels: number of tape pixels. Facing the lot, the highest tape is the top of the P beyond the lot's end
    line; it comes down the image as the robot drives in. middle x: lot_middle, None while the lot is not seen from
    side to side. pale: also the pale tape test (while parking)."""
    pixels = lot_pixels(bgr, pale)
    ys, xs = np.nonzero(pixels)
    if len(xs) == 0:
        return None
    height, width = bgr.shape[:2]
    return (xs.mean() / (width / 2.0) - 1.0, ys.max() / float(height), int(len(xs)), ys.min() / float(height),
            lot_middle(pixels))
