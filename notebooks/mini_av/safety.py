"""Safety checks shared by every program that drives the motors.

Three independent guards, each with a fixed time limit:
  - wait_for_new_frame: camera watchdog in the control loop. The loop never acts on an old image: if no new frame
    arrives within STALE_TIMEOUT it raises CameraFrozen and the caller stops the motors.
  - BatteryGuard: samples the pack voltage every VOLTAGE_PERIOD seconds (battery.read_voltage). It refuses a start
    below MIN_START_VOLTAGE and raises BatteryLow when the voltage stays below MIN_RUN_VOLTAGE for LOW_VOLTAGE_TIME.
  - MotorWatchdog: a daemon thread that stops the motors if the control loop stops feeding it, for example when the
    loop hangs or crashed, so the last wheel command cannot keep the robot driving.
The callers also stop the motors in a finally block, so every exit path ends with the motors off.
"""

import threading
import time

from battery import read_voltage

MOTOR_TIMEOUT = 0.25  # seconds without a motor update before the watchdog stops the motors
STALE_TIMEOUT = 0.5  # seconds without a new camera frame before the robot stops

MIN_START_VOLTAGE = 11.4  # volts at rest (about 50 %) needed to start driving
MIN_RUN_VOLTAGE = 10.8    # volts under load; staying below this stops the run before the Jetson browns out
LOW_VOLTAGE_TIME = 2.0    # seconds below MIN_RUN_VOLTAGE before stopping (short dips at start-up are normal)
VOLTAGE_PERIOD = 0.5      # seconds between battery readings


class CameraFrozen(Exception):
    """The camera stopped delivering new frames: the robot must not drive on an old image"""


class BatteryLow(Exception):
    """The battery voltage stayed too low under load"""


def wait_for_new_frame(camera, old, timeout=STALE_TIMEOUT):
    """Returns the next camera frame after old; raises CameraFrozen if none arrives within timeout seconds.
    camera.value is the latest frame; each new frame is a new array object, so identity (is) tells new from old.
    The camera thread ends silently on an error and keeps the last frame, so an unchanged frame means it died."""
    start = time.time()
    while camera.value is old:
        if time.time() - start > timeout:
            raise CameraFrozen()
        time.sleep(0.005)
    return camera.value


class BatteryGuard(object):
    """Reads the battery every VOLTAGE_PERIOD seconds and raises BatteryLow if it stays too low.
    volts is the latest reading in volts. Call start_ok before driving and check once per control step."""

    def __init__(self):
        self.volts = read_voltage()
        self._last_read = time.time()
        self._low_since = None

    def start_ok(self):
        """True if the resting voltage allows a start (at least MIN_START_VOLTAGE)"""
        return self.volts >= MIN_START_VOLTAGE

    def check(self):
        """Returns the latest voltage in volts, reading the battery only if VOLTAGE_PERIOD has passed since the last
        reading (cheap to call every step). Raises BatteryLow once the voltage has stayed below MIN_RUN_VOLTAGE for
        more than LOW_VOLTAGE_TIME seconds; a reading at or above it resets that timer."""
        now = time.time()
        if now - self._last_read < VOLTAGE_PERIOD:
            return self.volts
        self.volts, self._last_read = read_voltage(), now
        if self.volts >= MIN_RUN_VOLTAGE:
            self._low_since = None
        elif self._low_since is None:
            self._low_since = now
        elif now - self._low_since > LOW_VOLTAGE_TIME:
            raise BatteryLow('battery low (%.2f V)' % self.volts)
        return self.volts


class MotorWatchdog(threading.Thread):
    """Daemon thread that stops the motors when the control loop has not updated them for MOTOR_TIMEOUT seconds.
    Usage: start() it, call feed() after every motor command, hold lock around every robot call of the control
    loop, and set running = False to end it. While no feed arrives it calls robot.stop() every 0.05 s."""

    def __init__(self, robot, timeout=MOTOR_TIMEOUT):
        threading.Thread.__init__(self, daemon=True)
        self.robot = robot
        self.timeout = timeout
        self.last_feed = time.time()
        self.running = True
        self.lock = threading.Lock()  # the control loop holds it too: no interleaved I2C motor writes

    def feed(self):
        """Records that the control loop set the motors just now (called after every motor command)"""
        self.last_feed = time.time()

    def run(self):
        """The watchdog thread: every 0.05 s, stops the motors if the control loop has not fed it for timeout
        seconds (the loop hangs or crashed)"""
        while self.running:
            if time.time() - self.last_feed > self.timeout:
                try:
                    with self.lock:
                        self.robot.stop()
                except Exception as error:  # a transient I2C error must not end the watchdog
                    print('motor watchdog: %s' % error)
            time.sleep(0.05)
