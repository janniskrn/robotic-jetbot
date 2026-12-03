"""Trains one ResNet18 model (one per task) from the labeled dataset sessions.

    python3 tools/train.py --task lane  --val <session name part> [--val ...]
    python3 tools/train.py --task curve --val <session name part>
    python3 tools/train.py --task obstacle --val <session name part>
    python3 tools/train.py --task park --val <session name part>

Input: the session folders under DATASET_ROOT. Each has frame_*.jpg (224x224 camera frames) and a label file written
by auto_label.py (labels.csv) or park_label.py (park_labels.csv, park task). Output: models/<task>.pth (weights) and
models/<task>.json (metrics per epoch, the best epoch, the train and validation sessions).
Method: fine-tuning of an ImageNet-pretrained ResNet18 with a new last layer (vision.build_model), Adam optimizer,
random mirror, brightness and contrast augmentation. The four tasks differ in label schema and loss:

lane:  label columns lane_visible (1/0) and lane_x (-1 left edge .. 1 right edge, empty if not visible).
       Output [visible logit, lane_x]. Loss: binary cross entropy on visible, plus mean squared error on lane_x
       over the frames where the lane is visible.
curve: label columns curve_class and curve_value (signed, negative = left). Classes straight / gentle / sharp,
       and left or right for a curve (vision.CURVE_MODEL_CLASSES, 5 outputs); only frames that have a curve class.
       A mirrored image swaps left and right. Loss: cross entropy, weighted by the inverse class frequency.
obstacle: label columns cup_visible (1/0), cup_row (lower edge of the cup's red band, 0 top .. 1 bottom) and cup_x
       (-1 .. 1). Output [visible logit, cup_row, cup_x]. Loss as for lane, with row and x only counted on frames
       with a cup. Frames of the cup sessions plus every OBSTACLE_OTHER_EVERY-th frame of the other sessions
       (no cups there).
park:  label columns lot_visible (1/0, empty = frame left out), lot_row and lot_x, from park_labels.csv
       (tools/park_label.py). Output [visible logit, lot_row, lot_x], loss as for obstacle. Every frame of the
       sessions with the lot taped; of the older ones every PARK_OTHER_EVERY-th frame plus every frame with
       yellow-looking spots (what is not the lot).

Validation split: whole sessions are held out (--val, a part of the session name), never single frames. Neighboring
frames look almost the same, so a random frame split would make the result look better than it is.
Epoch selection: after every epoch the model is evaluated on the held-out sessions; the epoch with the lowest
score() is kept and saved, so a later, worse epoch never overwrites it.
Sessions with "test" in the name are never used. Runs on the robot (CUDA), a Mac (MPS) or a CPU.
"""

import argparse
import csv
import glob
import json
import os
import random
import sys
import time

import cv2
import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the driving modules
import config
from recorder import DATASET_ROOT
from park_label import LOT_TAPED
from vision import CURVE_MODEL_CLASSES, build_model, curve_model_class, preprocess


EPOCHS = 15
BATCH_SIZE = 16
LEARNING_RATE = 1e-4   # small: the pretrained backbone only needs fine-tuning
CLASS_WEIGHTS = None   # curve task: set in main() to the inverse class frequency, so sharp curves count as much
CLASSES = len(CURVE_MODEL_CLASSES)
MIRRORED = {'straight': 'straight', 'gentle_left': 'gentle_right', 'sharp_left': 'sharp_right',
            'gentle_right': 'gentle_left', 'sharp_right': 'sharp_left'}  # a mirrored curve bends the other way
OBSTACLE_OTHER_EVERY = 4  # obstacle task: share of frames from sessions without cups (about 6000, all "no cup")
PARK_OTHER_EVERY = 10     # park task: share of frames from the sessions before the lot was taped (all "no lot")
BRIGHTNESS = 0.25      # random brightness change of up to +-25 %, for changing daylight
CONTRAST = 0.25        # random contrast change of up to +-25 %


def device():
    """Best available torch device: CUDA, then Apple MPS, then CPU"""
    if torch.cuda.is_available():
        return torch.device('cuda')
    if getattr(torch.backends, 'mps', None) is not None and torch.backends.mps.is_available():
        return torch.device('mps')
    return torch.device('cpu')


def load_rows(root, task):
    """(image path, session name, label row) for every usable frame, by session.

    root: dataset folder with one subfolder per session. Frames without a label for the task are skipped, and
    the frames of the sessions without the target object are thinned out (see the module docstring)."""
    rows = []
    labels_name = 'park_labels.csv' if task == 'park' else 'labels.csv'
    for labels_path in sorted(glob.glob(os.path.join(root, '*', labels_name))):
        session_dir = os.path.dirname(labels_path)
        session = os.path.basename(session_dir)
        if 'test' in session:
            continue
        with open(labels_path) as f:
            for i, row in enumerate(csv.DictReader(f)):
                if task == 'curve' and not row['curve_class']:
                    continue
                if task == 'obstacle' and '_cups_' not in session and i % OBSTACLE_OTHER_EVERY:
                    continue
                if task == 'park' and (row['lot_visible'] == '' or (
                        session < LOT_TAPED and i % PARK_OTHER_EVERY and row['lot_pixels'] == '0')):
                    continue
                rows.append((os.path.join(session_dir, row['frame']), session, row))
    return rows


def target(task, row, flipped):
    """Label as a float vector: lane = [visible, x], obstacle and park = [visible, row, x], curve = [class index].

    flipped: the image was mirrored left to right, so x changes sign and a left curve becomes a right curve.
    Position labels are 0.0 where nothing is visible (the loss ignores them there)."""
    if task == 'park':
        visible = float(row['lot_visible'])
        lot_row = float(row['lot_row']) if visible else 0.0
        x = float(row['lot_x']) if visible else 0.0
        return [visible, lot_row, -x if flipped else x]
    if task == 'obstacle':
        visible = float(row['cup_visible'])
        cup_row = float(row['cup_row']) if visible else 0.0
        x = float(row['cup_x']) if visible else 0.0
        return [visible, cup_row, -x if flipped else x]  # mirroring moves the cup to the other side, not up or down
    if task == 'lane':
        visible = float(row['lane_visible'])
        x = float(row['lane_x']) if row['lane_x'] != '' else 0.0
        return [visible, -x if flipped else x]  # a mirrored image mirrors the lane center
    name = curve_model_class(row['curve_class'], float(row['curve_value']))
    if flipped:
        name = MIRRORED[name]
    return [float(CURVE_MODEL_CLASSES.index(name))]


def augment(bgr):
    """Random mirror, brightness and contrast. Hue stays untouched: the blue tape color matters."""
    flipped = random.random() < 0.5
    if flipped:
        bgr = bgr[:, ::-1]
    gain = 1.0 + random.uniform(-CONTRAST, CONTRAST)
    shift = 255.0 * random.uniform(-BRIGHTNESS, BRIGHTNESS) / 2.0
    bgr = np.clip((bgr.astype(np.float32) - 128.0) * gain + 128.0 + shift, 0, 255).astype(np.uint8)
    return bgr, flipped


def batches(rows, task, train):
    """Yields (images, targets) tensors of up to BATCH_SIZE frames; shuffled and augmented only when train"""
    order = list(range(len(rows)))
    if train:
        random.shuffle(order)
    for start in range(0, len(order), BATCH_SIZE):
        images, targets = [], []
        for i in order[start:start + BATCH_SIZE]:
            bgr = cv2.imread(rows[i][0])
            flipped = False
            if train:
                bgr, flipped = augment(bgr)
            images.append(preprocess(bgr))
            targets.append(target(task, rows[i][2], flipped))
        yield torch.stack(images), torch.tensor(targets)


def loss_and_stats(task, out, y):
    """Loss of one batch plus counts for the metrics.

    Regression tasks (lane, obstacle, park): out = [visible logit, positions...]. The loss is binary cross
    entropy on the visible logit plus mean squared error on the positions, over the frames that show the object.
    Curve: cross entropy over the 5 curve classes with the class weights from main()."""
    if task in ('lane', 'obstacle', 'park'):
        # first output: visible (yes/no); the others are positions that only count where something is visible
        visible = y[:, 0]
        loss = F.binary_cross_entropy_with_logits(out[:, 0], visible)
        mask = visible > 0.5
        errors = (out[:, 1:] - y[:, 1:]).abs()[mask]
        if mask.any():
            loss = loss + F.mse_loss(out[:, 1:][mask], y[:, 1:][mask])
        predicted = (out[:, 0] > 0).float()
        return loss, {'correct': (predicted == visible).sum().item(), 'x_count': int(mask.sum().item()),
                      'false_visible': int(((predicted == 1) & (visible == 0)).sum().item()),
                      'missed_visible': int(((predicted == 0) & (visible == 1)).sum().item()),
                      'error_sums': errors.detach().sum(0).cpu().numpy() if mask.any() else 0.0}
    labels = y[:, 0].long()
    weight = None if CLASS_WEIGHTS is None else CLASS_WEIGHTS.to(out.device)
    loss = F.cross_entropy(out, labels, weight=weight)
    predicted = out.argmax(1)
    confusion = np.zeros((CLASSES, CLASSES), dtype=int)
    for t, p in zip(labels.tolist(), predicted.tolist()):
        confusion[t][p] += 1
    return loss, {'correct': (predicted == labels).sum().item(), 'confusion': confusion}


def run_epoch(model, rows, task, dev, optimizer=None):
    """One pass over rows; trains if an optimizer is given, otherwise only evaluates. Returns the metrics dict
    (mean loss, accuracy, and per task the mean absolute position errors or the confusion matrix)."""
    model.train(optimizer is not None)
    total = {'loss': 0.0, 'correct': 0, 'x_count': 0, 'false_visible': 0, 'missed_visible': 0, 'error_sums': 0.0,
             'confusion': np.zeros((CLASSES, CLASSES), dtype=int)}
    with torch.set_grad_enabled(optimizer is not None):
        for images, y in batches(rows, task, train=optimizer is not None):
            images, y = images.to(dev), y.to(dev)
            loss, stats = loss_and_stats(task, model(images), y)
            if optimizer is not None:
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
            total['loss'] += loss.item() * len(images)
            for key, value in stats.items():
                total[key] = total[key] + value
    n = max(len(rows), 1)
    metrics = {'loss': total['loss'] / n, 'accuracy': total['correct'] / n}
    if task in ('lane', 'obstacle', 'park'):
        means = np.atleast_1d(total['error_sums']) / max(total['x_count'], 1)
        names = {'lane': ['lane_x'], 'obstacle': ['cup_row', 'cup_x'], 'park': ['lot_row', 'lot_x']}[task]
        for name, value in zip(names, means):
            metrics[name + '_mean_error'] = float(value)
        metrics['false_visible'] = total['false_visible']
        metrics['missed_visible'] = total['missed_visible']
        metrics['visible_frames'] = total['x_count']
        metrics['frames'] = len(rows)
    else:
        metrics['confusion'] = total['confusion'].tolist()  # rows: true class, columns: predicted
    return metrics


def score(task, metrics):
    """Lower is better: decides which epoch is kept. Lane and obstacle: the position error (what steering and the
    obstacle trigger use) plus the share of wrong "visible" answers; the total loss sometimes picked a less
    accurate epoch. Curve: the loss."""
    if task == 'lane':
        return metrics['lane_x_mean_error'] + (1.0 - metrics['accuracy'])
    if task == 'obstacle':
        return metrics['cup_row_mean_error'] + (1.0 - metrics['accuracy'])
    if task == 'park':  # most frames show no lot: missed lots and false lots count as shares of their own kind
        negatives = max(metrics['frames'] - metrics['visible_frames'], 1)
        return (metrics['lot_row_mean_error'] + metrics['missed_visible'] / max(metrics['visible_frames'], 1)
                + metrics['false_visible'] / float(negatives))
    return metrics['loss']


def main():
    """Splits the sessions, trains for --epochs epochs, keeps the best epoch and writes the report"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--task', choices=['lane', 'curve', 'obstacle', 'park'], required=True)
    parser.add_argument('--val', action='append', required=True, help='part of a session name held out for validation')
    parser.add_argument('--epochs', type=int, default=EPOCHS)
    parser.add_argument('--root', default=DATASET_ROOT)
    args = parser.parse_args()

    rows = load_rows(args.root, args.task)
    # session-disjoint split: a session is in validation if any --val text is part of its name
    val = [r for r in rows if any(v in r[1] for v in args.val)]
    train = [r for r in rows if not any(v in r[1] for v in args.val)]
    print('train %d frames from %d sessions, validation %d frames from %s' % (
        len(train), len(set(r[1] for r in train)), len(val), sorted(set(r[1] for r in val))))

    if args.task == 'curve':
        global CLASS_WEIGHTS
        names = [curve_model_class(r[2]['curve_class'], float(r[2]['curve_value'])) for r in train]
        counts = [names.count(c) for c in CURVE_MODEL_CLASSES]
        # mirroring makes left and right equally frequent on average, so both sides get the same weight
        pairs = [counts[0], (counts[1] + counts[3]) / 2.0, (counts[2] + counts[4]) / 2.0]
        CLASS_WEIGHTS = torch.tensor([len(train) / (CLASSES * max(pairs[i], 1)) for i in [0, 1, 2, 1, 2]])
        print('class counts %s, weights %s' % (counts, [round(w, 2) for w in CLASS_WEIGHTS.tolist()]))
    dev = device()
    model = build_model(args.task, pretrained=True).to(dev)
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    if not os.path.isdir(config.MODEL_DIR):
        os.makedirs(config.MODEL_DIR)
    best, history, start = None, [], time.time()
    for epoch in range(args.epochs):
        train_metrics = run_epoch(model, train, args.task, dev, optimizer)
        val_metrics = run_epoch(model, val, args.task, dev)
        history.append({'epoch': epoch, 'train': train_metrics, 'val': val_metrics})
        print('epoch %2d  train loss %.4f  val loss %.4f  val accuracy %.3f%s  (%.0f s)' % (
            epoch, train_metrics['loss'], val_metrics['loss'], val_metrics['accuracy'],
            ''.join('  val %s %.3f' % (k, v) for k, v in val_metrics.items() if k.endswith('_mean_error')),
            time.time() - start))
        # keep the epoch with the lowest validation score, not the last one
        if best is None or score(args.task, val_metrics) < score(args.task, best['val']):
            best = history[-1]
            # legacy format so older PyTorch versions can load it as well
            torch.save(model.state_dict(), os.path.join(config.MODEL_DIR, args.task + '.pth'),
                       _use_new_zipfile_serialization=False)
    report = {'task': args.task, 'best_epoch': best['epoch'], 'best': best, 'history': history,
              'train_sessions': sorted(set(r[1] for r in train)), 'val_sessions': sorted(set(r[1] for r in val)),
              'train_frames': len(train), 'val_frames': len(val), 'minutes': (time.time() - start) / 60.0,
              'device': str(dev), 'epochs': args.epochs, 'batch_size': BATCH_SIZE, 'learning_rate': LEARNING_RATE}
    with open(os.path.join(config.MODEL_DIR, args.task + '.json'), 'w') as f:
        json.dump(report, f, indent=2)
    print('best epoch %d: %s' % (best['epoch'], json.dumps(best['val'])))


if __name__ == '__main__':
    main()
