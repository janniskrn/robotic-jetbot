"""Robot side of the web cockpit: owns the one camera and the one Perception, and runs the jobs the page starts.

Called by dashboard.py (HTTP server). Input: start and stop requests as JSON dicts, validated by parse_start().
Output: the state dict (Cockpit.state) that dashboard.py sends to the page as JSON and as Server-Sent Events.

Two users share the camera and the models, never at the same time:
- Idle loop (thread): runs the perception with the motors off, so the page shows what the robot sees. It runs the
  models only while someone watches, and ends the process if the camera sends no frames (the service restarts it).
- Job (thread): a drive.py run, a motion test or the cup distance survey. It owns the camera and the motors while it
  runs and reports every step through Shared.publish(). The page shows the mode 'DRIVING' for all of them.
Cockpit.start_job() stops the idle loop before it starts a job and _run_job() restarts it afterwards. Shared holds
the latest values and wakes the waiting event streams through a condition variable.
"""

import collections
import json
import os
import re
import threading
import time
import traceback

from jetbot import Camera

import drive
from battery import charge_percent, read_voltage
from decision import band_cm, cup_ahead
from perception import Perception
from safety import CameraFrozen, wait_for_new_frame
from streamer import Streamer
from tools import cup_learn, motion_test

BATTERY_PERIOD = 2.0      # seconds between battery readings in idle
CAMERA_DEAD = 10.0        # seconds without a new frame in idle before the cockpit gives up (the service restarts it)
EXIT_CAMERA_DEAD = 3      # exit code for a dead camera: scripts/dashboard.sh then resets the camera service
MAX_SECONDS = 600.0       # longest run the cockpit starts
MAX_REPEATS = 10          # most repeats of a motion test
RECENT_RUNS = 10          # jobs listed in the page's history
NAME = re.compile(r'[A-Za-z0-9_-]{1,40}')  # run names and cup labels become folder names
DRIVE_MODES = {'adaptive': {}, 'baseline': {'baseline': True}, 'nocurve': {'use_curve': False}}  # drive.py's flags
PASS_SIDES = {'auto': None, 'left': 'left', 'right': 'right'}  # auto: the inside of the oval
STARTS = {'lane': None, 'lot_cw': 'cw', 'lot_ccw': 'ccw', 'lot_park': 'park'}  # on the lane, or parked: leave the
                                                                               # lot that way round, or park again
JOBS = {'drive': drive.run, 'motion_test': motion_test.run, 'cup_learn': cup_learn.run}


class Shared(object):
    """The latest values for the web page. publish() is called by the idle loop or the driving loop (keep it cheap).

    seq counts the changes, so a viewer can wait for a newer state; fps is the rate of publish() calls."""

    def __init__(self):
        self.cond = threading.Condition()  # woken by each publish
        self.seq = 0
        self.values = {}
        self.mode = 'IDLE'
        self.last_reason = None
        self.fps = 0.0
        self.viewers = 0  # open event streams: the idle loop runs the models only while someone watches
        self._count, self._since = 0, time.time()

    def watch(self, delta):
        """Adds delta (+1 or -1) to the number of open event streams"""
        with self.cond:
            self.viewers += delta

    def publish(self, frame, values):
        """on_step of drive.run: the frame is not needed, the video comes straight from the camera"""
        with self.cond:
            self.values, self.seq = values, self.seq + 1
            self.cond.notify_all()
            self._count += 1
            now = time.time()
            if now - self._since >= 1.0:
                self.fps, self._count, self._since = self._count / (now - self._since), 0, now

    def set_mode(self, mode, reason=None):
        """Sets the mode shown on the page ('IDLE' or 'DRIVING'); reason is the stop reason of the last job"""
        with self.cond:
            self.mode = mode
            if reason is not None:
                self.last_reason = reason
            self.seq += 1
            self.cond.notify_all()

    def wait_newer(self, seen, timeout):
        """The sequence number once it is above seen, or after timeout"""
        with self.cond:
            self.cond.wait_for(lambda: self.seq > seen, timeout=timeout)
            return self.seq


def idle_values(percept, volts):
    """The page's values dict for one idle frame, built from a Perception.observe() result and the battery voltage"""
    ahead = cup_ahead(percept)
    return {'mode': 'IDLE', 'lane_visible': percept['lane_visible'], 'lane_x': percept['lane_x'],
            'curve_class': percept['curve_class'], 'curve_dir': percept['curve_dir'],
            'p_straight': percept['curve_probs'][0], 'p_gentle': percept['curve_probs'][1],
            'p_sharp': percept['curve_probs'][2], 'lane_aligned': int(percept['lane_aligned']),
            'cup_visible': percept['cup_visible'], 'band_cm': band_cm(ahead) if ahead else None,
            'lot_visible': percept['lot_visible'], 'lot_x': percept['lot'][0] if percept['lot'] else None,
            'lot_row': percept['lot'][1] if percept['lot'] else None,
            'battery_v': volts, 'inference_ms': percept['inference_ms']}


def idle_loop(shared, perception, camera, stop):
    """Runs the perception with the motors off while someone watches. A camera without frames for CAMERA_DEAD,
    or any error, ends the process: the service starts it again"""
    try:
        frame = camera.value
        volts, read_at = read_voltage(), time.time()
        seen_at = time.time()
        while not stop.is_set():
            try:
                frame = wait_for_new_frame(camera, frame)
            except CameraFrozen:
                if time.time() - seen_at > CAMERA_DEAD:
                    print('camera sends no frames: exit for a restart', flush=True)
                    os._exit(EXIT_CAMERA_DEAD)  # the motors are off in idle; the service resets the camera
                continue
            seen_at = time.time()
            if shared.viewers == 0:
                continue  # nobody watches: no models, only the camera check (saves CPU and GPU)
            if seen_at - read_at >= BATTERY_PERIOD:
                volts, read_at = read_voltage(), seen_at
            shared.publish(frame, idle_values(perception.observe(frame), volts))
    except Exception:
        traceback.print_exc()
        os._exit(1)


def number(body, key, low, high, default=None, whole=False):
    """body[key] (or default) as a number from low to high, or ValueError"""
    value = body.get(key, default)
    if (isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high
            or (whole and value != int(value))):
        raise ValueError('%s must be a %s from %g to %g' % (key, 'whole number' if whole else 'number', low, high))
    return int(value) if whole else float(value)


def name(body, key, default=None):
    """body[key] (or default) as a name for a folder, or ValueError"""
    value = body.get(key, default)
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError('%s must be 1 to 40 letters, digits, - or _' % key)
    return value


def choice(body, key, options, default=None):
    """body[key] (or default) if it is one of options, or ValueError"""
    value = body.get(key, default)
    if isinstance(value, (dict, list)) or value not in options:
        raise ValueError('%s must be one of %s' % (key, ', '.join(json.dumps(option) for option in options)))
    return value


def parse_start(body):
    """(job, options, title) from the start request's JSON object, or ValueError. job: a key of JOBS; options: the
    keyword arguments of its run(); title: the job in words, for the page"""
    if not isinstance(body, dict):
        raise ValueError('expected a JSON object')
    job = choice(body, 'job', JOBS, 'drive')
    if job == 'drive':
        mode, side = choice(body, 'mode', DRIVE_MODES), choice(body, 'pass_side', PASS_SIDES, 'auto')
        stop_only, seconds = choice(body, 'stop_only', (False, True), False), number(body, 'seconds', 1, MAX_SECONDS)
        start = choice(body, 'start', STARTS, 'lane')
        options = dict(DRIVE_MODES[mode], name=name(body, 'name', mode), seconds=seconds, stop_only=stop_only,
                       pass_side=PASS_SIDES[side], leave=STARTS[start])
        return job, options, 'drive %s%s, %.0f s, cups: %s, pass %s%s' % (
            mode, '' if options['name'] == mode else ' "%s"' % options['name'], seconds,
            'stop' if stop_only else 'avoid', side, {'lane': '', 'lot_park': ', park again'}.get(start,
                                                                                    ', from the lot ' + start[4:]))
    if job == 'motion_test':
        test, repeats = choice(body, 'test', motion_test.TESTS), number(body, 'repeats', 1, MAX_REPEATS, 1, True)
        return job, dict(test=test, repeats=repeats), 'motion test %s x%d' % (test, repeats)
    label = name(body, 'label')
    pulses = number(body, 'pulses', 0, cup_learn.MAX_PULSES, cup_learn.MAX_PULSES, True)
    return job, dict(label=label, pulses=pulses), 'cup distance %s, %d pulses' % (label, pulses)


class Cockpit(object):
    """Owns the idle loop and the job thread: only one of them uses the camera's frames for the models.

    Public methods are called from the HTTP handler threads; self.lock protects the job and run bookkeeping."""

    def __init__(self):
        self.shared = Shared()
        self.perception = Perception(use_curve=True)  # loaded once: two copies of the models do not fit in memory
        try:
            self.camera = Camera.instance()  # opened once (Argus cannot reopen it); after the models, which can fail
        except Exception:
            traceback.print_exc()
            print('camera does not open: exit for a restart', flush=True)
            os._exit(EXIT_CAMERA_DEAD)
        self.streamer = Streamer(self.camera)
        self.lock = threading.Lock()
        self.idle, self.idle_stop = None, None
        self.job_thread, self.job_stop, self.job_title = None, None, None
        self.runs = collections.deque(maxlen=RECENT_RUNS)  # the finished jobs, newest first
        self.park_armed = threading.Event()  # "Park at next lot": read live by a drive run, cleared when it ends

    def start(self):
        """Starts the video streamer and the idle loop"""
        self.streamer.start()
        self.start_idle()

    def start_idle(self):
        """Starts the idle loop in a thread"""
        self.idle_stop = threading.Event()
        self.idle = threading.Thread(target=idle_loop, args=(self.shared, self.perception, self.camera,
                                                             self.idle_stop), daemon=True)
        self.idle.start()

    def stop_idle(self):
        """Stops the idle loop and waits until its thread has ended"""
        if self.idle is not None:
            self.idle_stop.set()
            self.idle.join()
            self.idle = None

    def start_job(self, job, options, title):
        """Starts JOBS[job](**options); False if a job is already running"""
        with self.lock:
            if self.shared.mode == 'DRIVING':
                return False
            self.shared.set_mode('DRIVING')
            self.job_stop, self.job_title = threading.Event(), title
            self.job_thread = threading.Thread(target=self._run_job, args=(job, options, title, self.job_stop),
                                               daemon=True)
        self.stop_idle()
        self.job_thread.start()
        return True

    def _run_job(self, job, options, title, stop_event):
        """Job thread: runs the job, records it in the history, then restarts the idle loop"""
        reason, folder = '%s crashed: see the cockpit log (journalctl -u jetbot-cockpit)' % job, None
        started = time.time()
        if job == 'drive':
            options = dict(options, park_armed=self.park_armed)
        try:
            reason, folder = JOBS[job](stop_event=stop_event, on_step=self.shared.publish, perception=self.perception,
                                       camera=self.camera, **options)
        except Exception:
            traceback.print_exc()
        finally:
            self.park_armed.clear()  # one park per arming: the next run starts unarmed
            self.perception.lot_every_frame = False  # idle and other jobs: the lot every LOT_EVERY-th frame
            self.perception.pale_tape = False
            self.perception.use_curve_model(True)  # idle shows the curve model again
            with self.lock:  # idle first: a start right after must find the idle loop to stop it
                self.runs.appendleft({'started': time.strftime('%H:%M:%S', time.localtime(started)), 'job': title,
                                      'seconds': round(time.time() - started, 1), 'result': reason, 'folder': folder})
                self.start_idle()
                self.shared.set_mode('IDLE', reason)

    def stop_job(self):
        """Asks the running job to stop (its stop event); the job stops the motors itself"""
        if self.job_stop is not None:
            self.job_stop.set()

    def arm_park(self, armed):
        """The "Park at next lot" button: before a drive run or during it"""
        if armed:
            self.park_armed.set()
        else:
            self.park_armed.clear()
        self.shared.set_mode(self.shared.mode)  # a new state for the page at once

    def state(self):
        """Everything the web page shows, as one JSON-ready dict"""
        shared = self.shared
        with shared.cond:
            values, mode, reason, fps, seq = dict(shared.values), shared.mode, shared.last_reason, shared.fps, shared.seq
        with self.lock:
            runs, title = list(self.runs), self.job_title
        volts = values.get('battery_v')
        return {'seq': seq, 'mode': mode, 'last_reason': reason, 'fps': fps, 'runs': runs,
                'job': title if mode == 'DRIVING' else None, 'park_armed': self.park_armed.is_set(),
                'stream_fps': self.streamer.raw.fps, 'overlay_fps': self.streamer.overlay.fps,
                'battery_pct': charge_percent(volts) if volts else None, 'values': values}

    def shutdown(self):
        """Clean stop of the whole robot side: job, idle loop, streamer, camera"""
        self.stop_job()
        if self.job_thread is not None:
            self.job_thread.join()  # every job stops the motors in its finally
        self.stop_idle()
        self.streamer.stop()
        self.camera.stop()
