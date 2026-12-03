"""Network definition and image preprocessing shared by training (tools/train.py) and driving.

All four models (lane, curve, obstacle, park) are a ResNet18 pretrained on ImageNet with the last layer replaced by
a small linear head (transfer learning). Input: a 224 x 224 BGR camera frame. preprocess() turns it into the
normalized tensor the network expects; build_model() makes the network; the output layout is TASK_OUTPUTS.
"""

import numpy as np
import torch
import torchvision

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)  # ImageNet statistics, the backbone was pretrained on them
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

# Outputs per task: lane = (lane_visible logit, lane_x); curve = one logit per CURVE_MODEL_CLASSES entry;
# obstacle = (cup_visible logit, cup_row, cup_x); park = (lot_visible logit, lot_row, lot_x)
TASK_OUTPUTS = {'lane': 2, 'curve': 5, 'obstacle': 3, 'park': 3}
CURVE_CLASSES = ['straight', 'gentle', 'sharp']  # how sharp: what speed and feedforward size use
# The curve model also says which way the curve bends; left = negative curve_value, like lane_x
CURVE_MODEL_CLASSES = ['straight', 'gentle_left', 'sharp_left', 'gentle_right', 'sharp_right']


def curve_model_class(curve_class, curve_value):
    """Label (curve_class and signed curve_value from labels.csv) -> one of CURVE_MODEL_CLASSES: a curve is 'left'
    for a negative curve_value, 'right' otherwise"""
    if curve_class == 'straight':
        return 'straight'
    return curve_class + ('_left' if curve_value < 0 else '_right')


def split_curve_probs(probs):
    """Curve model probabilities (in CURVE_MODEL_CLASSES order) -> ([p_straight, p_gentle, p_sharp], curve_dir).
    Left and right are summed per sharpness; curve_dir = p_right - p_left, -1 (left) .. 1 (right)"""
    straight, gentle_left, sharp_left, gentle_right, sharp_right = probs
    return ([straight, gentle_left + gentle_right, sharp_left + sharp_right],
            gentle_right + sharp_right - gentle_left - sharp_left)


def build_model(task, pretrained=False):
    """ResNet18 with a new last linear layer of TASK_OUTPUTS[task] outputs (task: 'lane', 'curve', 'obstacle' or
    'park'). pretrained: load the ImageNet weights as the starting point for training"""
    model = torchvision.models.resnet18(pretrained=pretrained)
    model.fc = torch.nn.Linear(512, TASK_OUTPUTS[task])
    return model


def preprocess(bgr):
    """Camera or file image (224x224 BGR uint8, as OpenCV gives it) -> normalized 3x224x224 float tensor: RGB order,
    0..1, minus MEAN, divided by STD, channels first"""
    rgb = bgr[:, :, ::-1].astype(np.float32) / 255.0
    return torch.from_numpy(((rgb - MEAN) / STD).transpose(2, 0, 1).copy())
