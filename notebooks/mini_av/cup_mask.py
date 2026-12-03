"""Classical detection of the obstacle cups: white paper cups (about 8 cm high) marked with a red tape band all
around. An HSV color threshold for red (two hue ranges, red wraps around the hue scale) and connected components.

Input: a 224 x 224 BGR frame. Output: one (center x, lower edge row, pixels) per red blob, in image pixels.
A helper for data collection and labels, like lane_mask.py. While driving, the obstacle model says whether a cup is
there; this script measures it: the blob's size gives the distance (decision.band_cm), its x the side.
"""

import cv2
import numpy as np

# Red wraps around the hue scale (OpenCV hue 0-180); hue 5-12 is left out (wood and rope gave false cups)
RED_LOW = ((0, 100, 60), (4, 255, 255))       # (hue, saturation, value) lower and upper bound
RED_HIGH = ((165, 100, 60), (180, 255, 255))
ROI_TOP = 0.25     # ignore everything above this fraction of the image height
MIN_PIXELS = 30    # smallest red blob that counts as a cup


def red_mask(bgr):
    """Returns a 0/255 mask of red pixels (either hue range) below ROI_TOP"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, *RED_LOW) | cv2.inRange(hsv, *RED_HIGH)
    mask[:int(ROI_TOP * mask.shape[0])] = 0
    return mask


def find_cups(bgr):
    """Returns (center x, lower edge row, pixels) of every red blob of at least MIN_PIXELS (connected components of
    the red mask), nearest (lowest in the image) first. The lower edge is the cup's contact with the floor"""
    _, _, stats, _ = cv2.connectedComponentsWithStats((red_mask(bgr) > 0).astype(np.uint8))
    cups = [(x + w / 2.0, y + h - 1, int(pixels)) for x, y, w, h, pixels in stats[1:] if pixels >= MIN_PIXELS]
    return sorted(cups, key=lambda cup: -cup[1])


def find_cup(bgr):
    """Returns (center x, lower edge row, pixels) of the largest red blob, or None if there is no cup"""
    cups = find_cups(bgr)
    return max(cups, key=lambda cup: cup[2]) if cups else None
