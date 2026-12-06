"""Run log of one drive: one CSV row per control step plus run.json with the settings, in the data folder.

Used by drive.py (one RunLogger per run). Input: the run name, the run's settings and one dict of values per
control step. Output: the folder config.LOG_ROOT/<date>_<time>_<name>/ with
    run.json   the settings, every upper-case constant of config.py and, after close(), the stop reason
    steps.csv  one row per step with the columns in COLUMNS (floats rounded to 4 decimals)
The analysis and replay tools in tools/ read these files offline.
"""

import csv
import json
import os
import time

import config

COLUMNS = ['time', 'dt', 'mode', 'lane_visible', 'lane_x', 'p_straight', 'p_gentle', 'p_sharp',
           'curve_dir', 'curve_class', 'steering', 'speed', 'left', 'right', 'battery_v', 'inference_ms',
           'cup_visible', 'cup_row', 'cup_x', 'lane_aligned', 'tape_angle', 'band_x', 'band_row', 'band_cm', 'bands',
           'phase', 'tape_row', 'lot_visible', 'lot_x', 'lot_row', 'lot_pixels', 'lane_x_ahead', 'wait_ms', 'act_ms',
           'lot_middle']


class RunLogger(object):
    """Writes steps.csv and run.json of one run; steps.csv is line-buffered so a power loss keeps the rows so far"""

    def __init__(self, name, settings):
        self.dir = os.path.join(config.LOG_ROOT, '%s_%s' % (time.strftime('%Y-%m-%d_%H-%M-%S'), name))
        os.makedirs(self.dir)
        constants = {k: v for k, v in vars(config).items() if k.isupper()}
        self._info = dict(settings, name=name, config=constants)
        with open(os.path.join(self.dir, 'run.json'), 'w') as f:
            json.dump(self._info, f, indent=2, sort_keys=True)
        self._file = open(os.path.join(self.dir, 'steps.csv'), 'w', buffering=1)  # line-buffered: survives a power loss
        self._writer = csv.DictWriter(self._file, fieldnames=COLUMNS)
        self._writer.writeheader()

    def step(self, **values):
        """Writes one CSV row; a column in COLUMNS that is not given stays empty"""
        self._writer.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in values.items()})

    def close(self, reason):
        """Closes steps.csv and rewrites run.json with the stop reason"""
        self._file.close()
        self._info['stop_reason'] = reason
        with open(os.path.join(self.dir, 'run.json'), 'w') as f:
            json.dump(self._info, f, indent=2, sort_keys=True)
