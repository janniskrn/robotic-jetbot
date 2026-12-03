"""Classical detection of the blue-tape lane: an HSV color threshold and measurements on the resulting mask.

Input: a 224 x 224 BGR frame (OpenCV). Output: a 0/255 tape mask and geometry measured on it: tape_row (lowest tape
row), line_centers (tape lines across one image row), lane_aligned (two lines one lane width apart), tape_angle
(angle of the largest tape piece, by connected components and the principal axis of its pixels), and LaneTracker (lane
center from the lines).

Two uses: pre-labels for the training data (tools/auto_label.py), and while driving the geometry the lane model
does not give (lane_aligned, tape_angle, tape_row, tape near the robot in find_lane.py). The neural networks recognize
the lane, this script measures positions and angles.
"""

import math

import cv2
import numpy as np

# Blue tape in OpenCV HSV (hue 0-180)
HUE_MIN = 95
HUE_MAX = 125
SAT_MIN = 70
VAL_MIN = 60

ROI_TOP = 0.45        # ignore everything above this fraction of the image height
LOOKAHEAD_ROW = 0.65  # row, as a fraction of the height, where the lane center is measured
BAND_HALF = 5         # rows above and below the lookahead row that are combined
MIN_GAP = 12          # pixels between two tape pieces that make them separate lines
LANE_WIDTH = 162      # lane width in pixels at the lookahead row (224x224 image)
TAPE_ROW_PIXELS = 5   # blue pixels in an image row that count as tape in that row
MAX_LINE_WIDTH = 50   # wider tape pieces are a line crossing the row sideways (sharp curve), not a lane edge
NEAR_OFFSET = 0.15    # second, closer row used to see which way a single line leans
ALIGNED_GAP = (0.6, 1.4)  # gap between the outer lines, as a fraction of LANE_WIDTH, for an aligned robot
TAPE_MIN_PIXELS = 400     # smallest tape piece (area in pixels) tape_angle measures
TAPE_MIN_WIDTH = 100      # and its smallest width in pixels


def blue_mask(bgr):
    """Returns a 0/255 mask of blue tape pixels (HSV between HUE_MIN..HUE_MAX, SAT_MIN, VAL_MIN) below ROI_TOP"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (HUE_MIN, SAT_MIN, VAL_MIN), (HUE_MAX, 255, 255))
    mask[:int(ROI_TOP * mask.shape[0])] = 0
    return mask


def tape_row(bgr, mask=None):
    """Lowest image row (pixels from the top) with at least TAPE_ROW_PIXELS tape pixels, 0 without tape: the
    lower, the nearer"""
    if mask is None:
        mask = blue_mask(bgr)
    rows = np.nonzero((mask > 0).sum(axis=1) >= TAPE_ROW_PIXELS)[0]
    return int(rows[-1]) if len(rows) else 0


def line_centers(mask, row_frac=LOOKAHEAD_ROW):
    """x positions (pixels) of the tape lines crossing the image row row_frac * height, left to right. The tape
    pixels of the rows within BAND_HALF of it are combined and split into lines at gaps wider than MIN_GAP; a piece
    wider than MAX_LINE_WIDTH is tape crossing the row sideways, not a line"""
    row = int(row_frac * mask.shape[0])
    columns = np.nonzero(mask[row - BAND_HALF:row + BAND_HALF + 1].any(axis=0))[0]
    if len(columns) == 0:
        return []
    # split the tape columns into separate lines wherever there is a gap
    pieces = np.split(columns, np.nonzero(np.diff(columns) > MIN_GAP)[0] + 1)
    return [float(piece.mean()) for piece in pieces if piece[-1] - piece[0] <= MAX_LINE_WIDTH]


def lane_aligned(bgr, mask=None):
    """True if the outer two of the tape lines crossing the lookahead row are about one lane width apart (ALIGNED_GAP
    times LANE_WIDTH): the robot points along the lane. Standing crosswise, the tape runs across the image: no
    narrow line pieces, so False."""
    if mask is None:
        mask = blue_mask(bgr)
    lines = line_centers(mask)
    if len(lines) < 2:
        return False
    gap = lines[-1] - lines[0]
    return ALIGNED_GAP[0] * LANE_WIDTH <= gap <= ALIGNED_GAP[1] * LANE_WIDTH


def tape_angle(bgr, mask=None):
    """Angle in degrees of the largest tape piece, 0 = horizontal, in -90..90 (positive: the piece runs down to the
    right in the image), or None if no piece of TAPE_MIN_PIXELS and TAPE_MIN_WIDTH is seen. Only the largest piece:
    two lane lines together give a meaningless average angle. The angle is the direction of the principal axis of
    the piece's pixel coordinates (largest eigenvector of their covariance)."""
    if mask is None:
        mask = blue_mask(bgr)
    count, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
    if count < 2:
        return None
    piece = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[piece, cv2.CC_STAT_AREA] < TAPE_MIN_PIXELS or stats[piece, cv2.CC_STAT_WIDTH] < TAPE_MIN_WIDTH:
        return None
    ys, xs = np.nonzero(labels == piece)
    dx, dy = np.linalg.eigh(np.cov(np.vstack([xs, ys])))[1][:, 1]  # main direction of the piece
    return (math.degrees(math.atan2(dy, dx)) + 90) % 180 - 90


def is_left_line(mask, x, row_frac=LOOKAHEAD_ROW):
    """True if the line at x leans like a left lane line ('/'), False if like a right one ('\\'), None if the line
    is not visible in the closer row. The lean is read by comparing x with the nearest line in a row NEAR_OFFSET
    (fraction of the height) lower in the image"""
    near = line_centers(mask, min(row_frac + NEAR_OFFSET, 0.97))
    if not near:
        return None
    near_x = min(near, key=lambda n: abs(n - x))
    return x > near_x


class LaneTracker(object):
    """Turns the tape lines at one image row into a lane center in pixels. With two or more lines the center is the
    middle between the outer ones and the lane width is updated; with one line the center is half the remembered
    lane width to the inside of that line (the side comes from is_left_line).

    width: image width in pixels; row_frac: image row of the measurement as a fraction of the height; lane_width:
    lane width in pixels at that row, until two lines have been seen"""

    def __init__(self, width, row_frac=LOOKAHEAD_ROW, lane_width=LANE_WIDTH):
        self.image_width = width
        self.row_frac = row_frac
        self.center = width / 2.0
        self.lane_width = lane_width

    def update(self, mask):
        """Returns the lane center x in pixels (clamped to the image) for a tape mask, or None if no line is visible"""
        lines = line_centers(mask, self.row_frac)
        if len(lines) >= 2:
            left, right = lines[0], lines[-1]
            self.lane_width = right - left
            self.center = (left + right) / 2.0
        elif len(lines) == 1:
            line = lines[0]
            left = is_left_line(mask, line, self.row_frac)
            if left is None:
                left = line < self.center  # no lean visible: keep the side from the last frame
            self.center = line + self.lane_width / 2.0 if left else line - self.lane_width / 2.0
        else:
            return None
        self.center = min(max(self.center, 0.0), float(self.image_width))
        return self.center
