"""Perception: turns one camera frame into the percept dictionary that decision.py and drive.py consume.

Input: one 224x224 BGR uint8 frame from the camera. Output: Perception.observe returns the percept dictionary.
No decisions and no motor commands here.

Method: neural networks recognize, color-mask scripts measure geometry, and the decision layer uses the measurements.
  - Four ResNet18 models (vision.py), run on the GPU in half precision, as TensorRT engines when available:
      lane      is a lane visible, and where is its center (lane_visible, lane_x)
      curve     how sharp the curve ahead is and which way it bends (5 classes, smoothed over frames)
      obstacle  is a red-banded cup visible, and where (cup_visible, cup_row, cup_x)
      park      is the yellow tape the parking lot, and where (lot_visible, lot_row, lot_x)
  - HSV color thresholds with connected components (lane_mask.py, cup_mask.py, park_mask.py) measure the lane
    alignment, the angle and row of the blue lane tape, the red cup bands and the yellow lot tape.
  - To save inference time the curve, obstacle and lot measurements run on every Nth frame only (config.CURVE_EVERY,
    OBSTACLE_EVERY, LOT_EVERY); in between the last result is reused.

Percept dictionary (positions: x -1 = left image edge, 0 = center, 1 = right edge; rows: 0 = top, 1 = bottom of the
image; a "visible" value is a probability 0..1):
  lane_visible   probability 0..1 that a drivable lane is in view (sigmoid of the lane model logit)
  lane_x         lane center at the lookahead row, -1..1, clamped; meaningful only while lane_visible is high
  curve_probs    [p_straight, p_gentle, p_sharp], each 0..1, sum 1, smoothed with config.CURVE_SMOOTHING (a falling
                 sharp class with config.CURVE_SHARP_FALL)
  curve_dir      bend direction -1..1 = p_right - p_left of the curve model: negative left, positive right,
                 near 0 when the direction is unclear
  curve_class    'straight', 'gentle' or 'sharp': the most probable entry of curve_probs
  cup_visible    probability 0..1 that the obstacle model sees a cup
  cup_row        lower edge of the cup, 0..1 (regression output, not clamped); meaningful only if cup_visible is high
  cup_x          horizontal center of the cup, about -1..1 (regression output); meaningful only if cup_visible is high
  lot_visible    probability 0..1 that the yellow tape in view is the parking lot (about 0 without yellow tape)
  lot_row        lowest row of the lot tape, about 0..1 (regression output); meaningful only if lot_visible is high
  lot_x          horizontal center of the lot tape, about -1..1 (regression output); same condition
  lot            color-mask measurement of the yellow tape, or None if there is none:
                 (center x -1..1, lowest row 0..1, pixels, highest row 0..1, middle x -1..1 or None); pixels is
                 the tape pixel count, middle x the lot's center line ahead (park_mask.lot_middle)
  lane_aligned   True if two tape lines about one lane width apart cross the lookahead row (robot points along lane)
  tape_angle     angle in degrees of the largest blue tape piece, 0 = horizontal, -90..90, or None if no large piece
  tape_row       lowest image row with blue tape as a fraction of the height, 0..1; 0 without tape (the lower the
                 value is, the farther away the tape; 1 = under the robot's nose)
  cup_bands      list of (center x -1..1, lower edge row 0..1, pixels) for every red blob large enough to be a
                 cup, nearest (lowest) first; the pixel count gives the distance (decision.band_cm)
  inference_ms   time for the whole observe call in milliseconds
"""

import math
import os
import time

import torch

import config
import cup_mask
import lane_mask
import park_mask
from safety import wait_for_new_frame
from vision import CURVE_CLASSES, CURVE_MODEL_CLASSES, build_model, preprocess, split_curve_probs

WARMUP_FRAMES = 5  # model calls with the motors off before driving: the first call is slow


def load(task, allow_trt=True):
    """Returns the trained model of a task ('lane', 'curve', 'obstacle' or 'park') on the GPU in half precision, or
    None if models/<task>.pth does not exist yet. With allow_trt, the TensorRT engine models/<task>_trt.pth
    (written by tools/convert_trt.py) is returned instead when it is newer than the trained weights; otherwise the
    PyTorch ResNet18 is built and the weights are loaded into it."""
    path = os.path.join(config.MODEL_DIR, task + '.pth')
    if not os.path.exists(path):
        return None
    trt_path = os.path.join(config.MODEL_DIR, task + '_trt.pth')
    if allow_trt and os.path.exists(trt_path) and os.path.getmtime(trt_path) > os.path.getmtime(path):
        from torch2trt import TRTModule
        engine = TRTModule()
        engine.load_state_dict(torch.load(trt_path))
        return engine
    torch.backends.cudnn.benchmark = True  # PyTorch fallback: lets cuDNN pick the fastest kernels
    model = build_model(task)
    model.load_state_dict(torch.load(path, map_location='cpu'))
    return model.cuda().eval().half()


class Perception(object):
    """Holds the four models and the state that spans frames (smoothed curve probabilities, last cup and lot
    results). One instance is shared by the cockpit and the driving runs, because two copies of the models do not
    fit in memory."""

    def __init__(self, use_curve=True):
        """Loads the models; raises RuntimeError without a lane model. The curve model is skipped if use_curve is
        False. A missing obstacle or park model is allowed: its output then stays at "nothing seen"."""
        self.lane_model = load('lane')
        if self.lane_model is None:
            raise RuntimeError('no lane model: train it first with tools/train.py --task lane')
        self.curve_model = load('curve') if use_curve else None
        self.curve_on = self.curve_model is not None
        self.obstacle_model = load('obstacle')  # None until trained: then no cup is ever seen
        self.park_model = load('park')  # None until trained: then no lot is ever seen
        self.lot_every_frame = False  # set by drive.py while parking is armed or under way; else every LOT_EVERY-th
        self.pale_tape = False  # set by drive.py while parking is armed or under way: the lot mask's pale tape test
        self.lot, self.park = None, [-10.0, 0.0, 0.0]  # the last lot measurement and park model output
        self.frame_count = 0
        self.curve_model_probs = [1.0, 0.0, 0.0, 0.0, 0.0]  # straight until the curve model says otherwise
        self.cup = [-10.0, 0.0, 0.0]  # obstacle model output (visible logit, row, x): no cup until it says otherwise

    def use_curve_model(self, on):
        """Switches a loaded curve model on or off (a shared Perception serves runs with and without it).
        Off, the curve probabilities read straight; switching resets them to straight."""
        on = on and self.curve_model is not None
        if on != self.curve_on:
            self.curve_on = on
            self.curve_model_probs = [1.0, 0.0, 0.0, 0.0, 0.0]

    def warm_up(self, camera):
        """Runs observe on WARMUP_FRAMES new frames with the motors off, so the slow first model calls happen before
        driving. Returns the last frame. Raises safety.CameraFrozen if the camera delivers no frames."""
        frame = wait_for_new_frame(camera, camera.value, timeout=2.0)  # is the camera alive at all?
        for _ in range(WARMUP_FRAMES):
            frame = wait_for_new_frame(camera, frame)
            self.observe(frame)
        return frame

    @torch.no_grad()
    def observe(self, frame):
        """Returns the percept dictionary for one frame (every key is described in the module docstring).
        Runs the lane model on every call; the curve, obstacle and park models and the lot mask run only on their
        frame intervals and otherwise keep their last result. The curve probabilities are an exponential moving
        average: p = p + CURVE_SMOOTHING * (new - p), with CURVE_SHARP_FALL instead when a sharp class falls,
        then scaled to sum 1. Sigmoids turn the visible logits into probabilities."""
        start = time.time()
        image = preprocess(frame).unsqueeze(0).cuda().half()
        lane = self.lane_model(image)[0].float()
        if self.curve_on and self.frame_count % config.CURVE_EVERY == 0:
            new = torch.softmax(self.curve_model(image)[0].float(), 0).tolist()
            # a falling sharp class follows faster: at a curve exit the feedforward ends with the curve
            probs = [old + (config.CURVE_SHARP_FALL if name.startswith('sharp') and n < old
                            else config.CURVE_SMOOTHING) * (n - old)
                     for name, old, n in zip(CURVE_MODEL_CLASSES, self.curve_model_probs, new)]
            self.curve_model_probs = [p / sum(probs) for p in probs]
        if self.obstacle_model is not None and self.frame_count % config.OBSTACLE_EVERY == 1:  # between curve frames
            self.cup = self.obstacle_model(image)[0].float().tolist()
        self.frame_count += 1
        if self.lot_every_frame or self.frame_count % config.LOT_EVERY == 0:  # in between: the last one
            self.lot = park_mask.find_lot(frame, self.pale_tape)
            self.park = [-10.0, 0.0, 0.0]  # no yellow tape: no lot, and the park model is not asked
            if self.lot is not None and self.park_model is not None:
                self.park = self.park_model(image)[0].float().tolist()
        lot, park = self.lot, self.park
        curve_probs, curve_dir = split_curve_probs(self.curve_model_probs)
        height, width = frame.shape[:2]
        mask = lane_mask.blue_mask(frame)
        return {
            'lane_visible': torch.sigmoid(lane[0]).item(),
            'lane_x': max(-1.0, min(1.0, lane[1].item())),
            'curve_probs': curve_probs,
            'curve_dir': curve_dir,
            'curve_class': CURVE_CLASSES[max(range(3), key=lambda i: curve_probs[i])],
            'cup_visible': 1.0 / (1.0 + math.exp(-self.cup[0])),
            'cup_row': self.cup[1],
            'cup_x': self.cup[2],
            'lot_visible': 1.0 / (1.0 + math.exp(-park[0])),
            'lot_row': park[1],
            'lot_x': park[2],
            'lot': lot,
            'lane_aligned': lane_mask.lane_aligned(frame, mask),
            'tape_angle': lane_mask.tape_angle(frame, mask),
            'tape_row': lane_mask.tape_row(frame, mask) / float(height),
            'cup_bands': [(x / (width / 2.0) - 1.0, row / float(height), pixels)
                          for x, row, pixels in cup_mask.find_cups(frame)],
            'inference_ms': (time.time() - start) * 1000.0,
        }
