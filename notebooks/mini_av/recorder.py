"""Recording of camera frames into dataset sessions, the training data of the models.

One session = one folder <root>/<date>_<time>_<name> with JPEG frames (frame_00000.jpg, ...) and a session.json
(the metadata given at start plus name, started, period and the frame count). The sessions are labeled and used by
the tools in tools/ for training. Images always go to the data folder /home/jetbot/usb, never into the repository;
the sessions folder is a path inside the Jupyter container.
"""

import json
import os
import time

# Path inside the Jupyter container (on the robot: /home/jetbot/usb/images/datasets)
DATASET_ROOT = '/workspace/usb/images/datasets'


class Recorder(object):
    """Saves camera frames as JPEG files into one session folder, at most one frame per period seconds.
    Usage: start(name, metadata), then offer(jpeg_bytes) for every camera frame, then stop()."""

    def __init__(self, period, root=DATASET_ROOT):
        self.period = period
        self.root = root
        self.session_dir = None
        self.count = 0
        self._metadata = None
        self._last_save = 0.0

    @property
    def recording(self):
        """True while a session is open (between start and stop)"""
        return self.session_dir is not None

    def start(self, name, metadata):
        """Creates the session folder, writes its session.json and returns the folder path. metadata is a dict
        stored in session.json. Raises OSError if the folder cannot be created."""
        started = time.strftime('%Y-%m-%d_%H-%M-%S')
        self.session_dir = os.path.join(self.root, '%s_%s' % (started, name))
        os.makedirs(self.session_dir)
        self._metadata = dict(metadata, name=name, started=started, period=self.period)
        self.count = 0
        self._last_save = 0.0
        self._write_metadata()
        return self.session_dir

    def offer(self, jpeg_bytes):
        """Writes jpeg_bytes (an encoded JPEG image) as the next frame file if a session is running and period
        seconds have passed since the last saved frame. Returns True if it was saved. Offering every camera frame
        is intended: the period limits the recording rate."""
        if not self.recording:
            return False
        now = time.time()
        if now - self._last_save < self.period:
            return False
        path = os.path.join(self.session_dir, 'frame_%05d.jpg' % self.count)
        with open(path, 'wb') as f:
            f.write(jpeg_bytes)
        self._last_save = now
        self.count += 1
        return True

    def stop(self):
        """Writes the final frame count and closes the session"""
        if not self.recording:
            return None
        self._write_metadata()
        session_dir = self.session_dir
        self.session_dir = None
        return session_dir

    def _write_metadata(self):
        """Writes session.json: the metadata given to start plus the frame count so far"""
        self._metadata['frames'] = self.count
        with open(os.path.join(self.session_dir, 'session.json'), 'w') as f:
            json.dump(self._metadata, f, indent=2, sort_keys=True)
