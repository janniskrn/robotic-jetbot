"""Control layer: lane position and curve class -> (left, right) wheel speeds.

Input: perception results (lane_x, curve_probs, curve_dir) and, for the maneuvers, the phase and the seconds spent in
it, both supplied by the decision layer (decision.py). Output: wheel speeds in -1..1 for the left and right motor.
Nothing here reads the camera or decides a state change. drive.wheel_command picks the method for the current state.

Conventions: lane_x is the lane center at the lookahead row, -1 (left image edge) .. 1 (right image edge). steering
is a wheel speed difference, positive turns right. Speeds are fractions of the motor range, -1..1.

Lane following (update): a PD controller on the predicted lane_x plus a curve feedforward.
  steering = SCHEDULE * (KP * ahead + clamp(KD * d(ahead)/dt, -D_MAX, D_MAX)) + feedforward
  - Prediction: the camera shows the effect of a steering command only about PREDICT_STEPS steps later, so
    ahead = lane_x - PREDICT_GAIN * sum(steering * dt over the last PREDICT_STEPS commands), the lane_x the robot
    will see once the commands already sent have acted. Steering on the old picture corrected too late and swung.
  - P term: KP * ahead steers toward the lane center.
  - D term: derivative of a smoothed ahead (exponential average with weight D_SMOOTHING) over the step time dt,
    limited to +-STEERING_D_MAX, damps the swing around the center.
  - Gain scheduling: SCHEDULE = REF_SPEED / max(speed, REF_SPEED) shrinks P and D above the speed the gains were
    tuned at, because a correction moves a faster robot further before the next frame.
  - Feedforward (curve_turn, feedforward): a base turn into the curve from the curve model. Its size is
    p_gentle * FEEDFORWARD_GENTLE + p_sharp * FEEDFORWARD_SHARP, its sign is the sign of curve_dir (the bend
    direction, p_right - p_left). It is added after the schedule and is dropped when the robot is already on the
    inside of the curve, where P alone steers it back.
  - The steering command changes by at most STEERING_RATE per second (limit_change).

Speed (target_speed): the curve model's class probabilities pick the speed, a gain schedule by curvature:
  model_speed = p_straight * SPEED_STRAIGHT + p_gentle * SPEED_GENTLE + p_sharp * SPEED_SHARP
  steering_speed falls linearly from SPEED_STRAIGHT to SPEED_SHARP as |lane_x| goes from TURN_SLOW_START to
  TURN_SLOW_FULL, so the robot stays slow while it still turns, also when the curve model already sees a straight.
  target = min(model_speed, steering_speed, speed_limit). The speed follows the target with a rate limit
  (SPEED_UP_RATE accelerating, SPEED_DOWN_RATE braking, per second).

Wheel mixing (wheels): differential drive with a motor trim for the stronger left motor.
  left = speed + steering + MOTOR_TRIM, right = speed - steering - MOTOR_TRIM, both clamped to -1..1.

Baseline controller (Controller(baseline=True)): stock JetBot style for the comparison run, plain P steering
(steering = KP * lane_x) at the constant BASELINE_SPEED, without D term, feedforward or rate limit. With
use_curve=False the steering is ours but the speed stays at BASELINE_SPEED, so runs differ only in steering.

Maneuvers: the robot has no encoders or gyro, so these methods map a phase name and the seconds since the phase began
to wheel speeds, fixed per phase except two closed-loop ones: backing out of the lot steers on the lane line's angle,
driving into the lot on the lot's middle. The decision layer ends each phase on a camera mark or a time limit.
  avoid: swerve around a cup: brake, turn_out, arc (or pass while the curve is paused), turn_in, turn_back
  stop: standing in front of a cup: brake, back, wait
  park: beside the parking lot: brake, turn, align, center, slide_turn, slide, enter (the pass before is lane following)
  leave: out of the lot: back, align, turn, square
  recover: slow search for the lane after a swerve
Turns in place use the kick-and-ramp wheel speed of turn_speed: a short kick breaks the robot free, then a slow steady
speed turns it reliably.
"""

import config

SPEEDS = [config.SPEED_STRAIGHT, config.SPEED_GENTLE, config.SPEED_SHARP]  # same order as CURVE_CLASSES


def clamp(value, low, high):
    """Returns value limited to the range low..high"""
    return max(low, min(high, value))


def turn_speed(elapsed):
    """Returns the wheel speed (0..1) of a turn in place, elapsed seconds after it began: a short kick to break the
    robot free (TURN_KICK), then the slow speed TURN_SPEED. A turn that takes long speeds up (TURN_RAMP), so a stalled
    one breaks free:
    speed = min(top, TURN_SPEED + rate * max(0, elapsed - after))"""
    if elapsed < config.TURN_KICK[1]:
        return config.TURN_KICK[0]
    after, rate, top = config.TURN_RAMP
    return min(top, config.TURN_SPEED + rate * max(0.0, elapsed - after))


def limit_change(target, current, up_rate, down_rate, dt):
    """Returns current moved toward target by at most up_rate (rising) or down_rate (falling) per second.
    dt: seconds since the last step. A slew-rate limiter that smooths speed and steering changes"""
    if target > current:
        return min(target, current + up_rate * dt)
    return max(target, current - down_rate * dt)


class Controller(object):
    """Turns perception results into wheel speeds. Keeps the last steering and speed (for rate limiting and for the
    log) and the smoothed lane_x of the D term. One instance per run; reset() clears it after a stop."""

    def __init__(self, baseline=False, use_curve=True):
        self.baseline = baseline    # stock JetBot style for the comparison run: plain P, constant speed
        self.use_curve = use_curve  # False: our steering at the baseline speed
        self.lane_x = 0.0
        self.ahead = 0.0            # predicted lane_x (see update), for the log
        self.sent = []              # steering * dt of the last PREDICT_STEPS commands, oldest first
        self.d_lane_x = None        # smoothed predicted lane_x, only for the D term
        self.steering = 0.0
        self.speed = config.SPEED_SHARP  # start at the slowest speed that moves the robot, then ramp up

    def reset(self):
        """Forget the past, for example after the robot stopped"""
        self.__init__(self.baseline, self.use_curve)

    def target_speed(self, curve_probs, lane_x):
        """Returns the target speed (0..1): the slower of the curve model's speed and the steering's speed.
        curve_probs: [p_straight, p_gentle, p_sharp]; lane_x: -1..1.
        model_speed = sum(p_i * SPEED_i), the speeds blended by the curve probabilities.
        steering_speed goes linearly from SPEED_STRAIGHT down to SPEED_SHARP as |lane_x| rises from TURN_SLOW_START to
        TURN_SLOW_FULL. The robot stays slow while it is still turning, also when the curve model already sees the
        straight ahead"""
        model_speed = sum(p * v for p, v in zip(curve_probs, SPEEDS))
        turning = clamp((abs(lane_x) - config.TURN_SLOW_START) / (config.TURN_SLOW_FULL - config.TURN_SLOW_START), 0, 1)
        steering_speed = config.SPEED_STRAIGHT - turning * (config.SPEED_STRAIGHT - config.SPEED_SHARP)
        return min(model_speed, steering_speed)

    def curve_turn(self, curve_probs, curve_dir):
        """Returns the base turn (steering units, positive right) for the curve ahead, 0 when the bend direction is
        unclear (|curve_dir| < FEEDFORWARD_MIN_DIR).
        size = p_gentle * FEEDFORWARD_GENTLE + p_sharp * FEEDFORWARD_SHARP, from how sharp the curve is;
        the sign is the sign of curve_dir (the curve model's p_right - p_left), from which way it bends"""
        if abs(curve_dir) < config.FEEDFORWARD_MIN_DIR:
            return 0.0
        size = curve_probs[1] * config.FEEDFORWARD_GENTLE + curve_probs[2] * config.FEEDFORWARD_SHARP
        return size if curve_dir > 0 else -size

    def feedforward(self, curve_probs, curve_dir):
        """Returns the curve turn (see curve_turn), or 0 when the robot is already inside the curve, that is lane_x
        points to the outside of the curve (opposite sign to curve_dir) by more than FEEDFORWARD_MAX_INSIDE. Then P
        steers it back"""
        if self.lane_x * curve_dir < 0 and abs(self.lane_x) > config.FEEDFORWARD_MAX_INSIDE:
            return 0.0
        return self.curve_turn(curve_probs, curve_dir)

    def update(self, lane_x, curve_probs, curve_dir, dt, speed_limit=None):
        """Returns (left, right) wheel speeds for one step of lane following (ROAD_FOLLOWING, SLOW_DOWN).
        lane_x: lane center, -1..1; curve_probs: [p_straight, p_gentle, p_sharp]; curve_dir: bend direction, -1..1
        (negative left); dt: seconds since the last step; speed_limit: optional cap on the target speed (SLOW_DOWN).
        steering = SCHEDULE * (KP * lane_x + KD * d(lane_x)/dt) + feedforward, rate limited. Speed: target_speed,
        capped by speed_limit, rate limited. See the module docstring"""
        if self.baseline:
            self.steering = config.STEERING_KP * lane_x
            self.speed = config.BASELINE_SPEED
            return self.wheels()
        self.lane_x = lane_x
        # the camera still shows the road from before the last commands: steer on where lane_x will be
        self.ahead = lane_x - config.PREDICT_GAIN * sum(self.sent)
        # D on a smoothed value: on the raw value every frame-to-frame jump was a steering jerk
        last = self.d_lane_x
        self.d_lane_x = self.ahead if last is None else last + config.D_SMOOTHING * (self.ahead - last)
        change = 0.0 if last is None else (self.d_lane_x - last) / dt
        # gain scheduling: the faster the robot, the more a correction moves it before the next frame
        schedule = config.STEERING_REF_SPEED / max(self.speed, config.STEERING_REF_SPEED)
        damping = clamp(config.STEERING_KD * change, -config.STEERING_D_MAX, config.STEERING_D_MAX)
        wanted = schedule * (config.STEERING_KP * self.ahead + damping) + self.feedforward(curve_probs, curve_dir)
        self.steering = limit_change(wanted, self.steering, config.STEERING_RATE, config.STEERING_RATE, dt)
        self.remember(dt)
        if self.use_curve:
            target = self.target_speed(curve_probs, lane_x)
            if speed_limit is not None:
                target = min(target, speed_limit)
            self.speed = limit_change(target, self.speed, config.SPEED_UP_RATE, config.SPEED_DOWN_RATE, dt)
        else:
            self.speed = config.BASELINE_SPEED  # the runs differ only in steering
        return self.wheels()

    def hold(self, curve_probs, curve_dir, dt):
        """Returns (left, right) for a short gap without the lane (lane_x is not trained on such frames).
        In a curve the robot keeps turning into it at least as hard as the curve turn: the steering is rate limited
        up to curve_turn when it is smaller or points the other way. On a straight it keeps the last command.
        curve_probs, curve_dir: as in update; dt: seconds since the last step"""
        turn = self.curve_turn(curve_probs, curve_dir)
        if turn != 0.0 and (self.steering * turn <= 0.0 or abs(self.steering) < abs(turn)):
            self.steering = limit_change(turn, self.steering, config.STEERING_RATE, config.STEERING_RATE, dt)
        self.remember(dt)
        return self.wheels()

    def remember(self, dt):
        """Keeps the steering command just sent (times dt, the time it acts) for the prediction in update"""
        self.sent = (self.sent + [self.steering * dt])[-config.PREDICT_STEPS:]

    def avoid(self, phase, side, elapsed):
        """Returns (left, right) for a swerve phase (decision.avoid_action).
        phase: 'brake', 'turn_out', 'arc', 'pass', 'turn_in' or 'turn_back'; side: the pass side, 'left' or 'right';
        elapsed: seconds in the phase.
        brake: stand still (a short reverse pulse); turn_out, turn_in: turn in place toward the pass side; arc: curve
        away from it around the cup, wheel speeds ARC_WHEELS (outer, inner) mirrored by side, with the motor trim;
        pass: straight on at ARC_STRAIGHT; turn_back: turn in place away from the pass side"""
        if phase == 'brake':
            return self.stop(phase, elapsed)
        if phase == 'pass':
            return config.ARC_STRAIGHT, config.ARC_STRAIGHT
        toward = -1.0 if side == 'left' else 1.0  # positive turns right
        if phase == 'arc':
            outer, inner = config.ARC_WHEELS
            left, right = (inner, outer) if toward > 0 else (outer, inner)
            # the left motor is stronger: without the trim the curve to the left was much wider
            return round(left + config.MOTOR_TRIM, 3), round(right - config.MOTOR_TRIM, 3)
        spin = toward * turn_speed(elapsed)
        if phase == 'turn_back':
            spin = -spin
        return spin, -spin

    def stop(self, phase, elapsed):
        """Returns (left, right) in front of a cup (decision.STOP_PHASES).
        phase: 'brake', 'back' or 'wait'; elapsed: seconds in the phase.
        brake: a reverse pulse of BRAKE seconds (at 0 the motor board lets the wheels coast), then off;
        back: slowly backwards at BACKUP_SPEED; wait: off"""
        if phase == 'back':
            return -config.BACKUP_SPEED, -config.BACKUP_SPEED
        if phase == 'brake' and elapsed < config.BRAKE[1]:
            return -config.BRAKE[0], -config.BRAKE[0]
        return 0.0, 0.0

    def park(self, phase, side, elapsed, lot_error=0.0, nudge=0, slide=0.0):
        """Returns (left, right) in PARKING after the pass beside the lot (decision.PARK_PHASES, SLIDE_PHASES).
        phase: 'brake', 'turn', 'align', 'center', 'slide_turn', 'slide' or 'enter'; side: the lot's side, 'left' or
        'right'; elapsed: seconds in the phase; lot_error: the lot's middle, -1..1 (> 0: turn right), 0 without it;
        nudge: -2, -1, 0, 1, 2; slide: seconds the slide backs up.
        brake: reverse pulse, then off;
        turn: in place toward the lot's side, at the kick speed TURN_KICK at first, then the steady PARK_TURN_SPEED;
        align, slide_turn: one small turn of PARK_NUDGE speed, on both wheels in place (nudge +-2) or on one wheel with
        the other standing (nudge +-1), + turns right, - left; nudge 0 stands still; center: stands still;
        slide: straight backwards as in leave('back') for `slide` seconds, then a forward BRAKE pulse;
        enter: slowly forward at PARK_SPEED with steering = PARK_KM * lot_error (at most PARK_STEER_MAX). PARK_SPEED
        is just above the stall speed, so the steering speeds up the outer wheel and leaves the inner one as it is"""
        if phase == 'turn':  # steady after the kick: the same roll-on each time
            speed = config.TURN_KICK[0] if elapsed < config.TURN_KICK[1] else config.PARK_TURN_SPEED
            spin = (-1.0 if side == 'left' else 1.0) * speed
            return spin, -spin
        if phase in ('align', 'slide_turn'):  # one wheel forward, the other standing: a smaller turn than both wheels
            if abs(nudge) == 2:  # both wheels: in place, about 5 degrees
                spin = config.PARK_NUDGE[0] if nudge > 0 else -config.PARK_NUDGE[0]
                return spin, -spin
            return (config.PARK_NUDGE[0] if nudge > 0 else 0.0), (config.PARK_NUDGE[0] if nudge < 0 else 0.0)
        if phase == 'center':
            return 0.0, 0.0
        if phase == 'slide':
            if elapsed < slide:
                return self.leave('back', None, elapsed)
            return (config.BRAKE[0], config.BRAKE[0]) if elapsed < slide + config.BRAKE[1] else (0.0, 0.0)
        if phase == 'enter':
            self.steering = clamp(config.PARK_KM * lot_error, -config.PARK_STEER_MAX, config.PARK_STEER_MAX)
            self.speed = config.PARK_SPEED
            left = self.speed + config.MOTOR_TRIM + 2.0 * max(self.steering, 0.0)
            right = self.speed - config.MOTOR_TRIM + 2.0 * max(-self.steering, 0.0)
            return left, right
        return self.stop('brake', elapsed)

    def leave(self, phase, direction, elapsed, back_error=0.0, nudge=0, slow=False):
        """Returns (left, right) leaving the lot (decision.LEAVE_PHASES).
        phase: 'back', 'align', 'square' or 'turn'; direction: 'cw' (turn right) or 'ccw'; elapsed: seconds in the
        phase; back_error: the lane line's angle in degrees (> 0: turn right), 0 until it is in view; nudge: as in
        park; slow: True near the lane.
        back: straight backwards at LEAVE_SPEED (LEAVE_KICK at the start to break free) with the motor trim, turn =
        clamp(LEAVE_KA * back_error, +-LEAVE_TURN_LIMIT) once the lane line is in view (> 0: turn right, the left
        wheel backs slower);
        align: a forward BRAKE pulse first, which stops the backward roll, then the nudges of park('align');
        square: the nudges of squaring up before parking;
        turn: in place toward the driving direction at TURN_BACK_SPEED, at TURN_SPEED when slow"""
        if phase == 'back':
            turn = clamp(config.LEAVE_KA * back_error, -config.LEAVE_TURN_LIMIT, config.LEAVE_TURN_LIMIT)
            speed = config.LEAVE_KICK[0] if elapsed < config.LEAVE_KICK[1] else config.LEAVE_SPEED  # break free
            # the left motor is stronger (MOTOR_TRIM < 0): backwards it, too, gets the smaller speed
            return -speed - config.MOTOR_TRIM + turn, -speed + config.MOTOR_TRIM - turn
        if phase == 'align' and elapsed < config.BRAKE[1]:  # stop the backward roll at once
            return config.BRAKE[0], config.BRAKE[0]
        if phase in ('align', 'square'):
            return self.park('align', None, elapsed, 0.0, nudge)
        spin = (1.0 if direction == 'cw' else -1.0) * (config.TURN_SPEED if slow else config.TURN_BACK_SPEED)
        return spin, -spin

    def recover(self, side):
        """Returns (left, right) while the lane is not seen in ROAD_RECOVERY: slowly forward at RECOVER_SPEED with a
        gentle steering of RECOVER_TURN away from the pass side ('left' pass side: turn right, positive steering)"""
        self.steering = config.RECOVER_TURN if side == 'left' else -config.RECOVER_TURN
        self.speed = config.RECOVER_SPEED
        return self.wheels()

    def wheels(self):
        """Returns (left, right) wheel speeds from the current speed and steering, clamped to -1..1:
        left = speed + steering + MOTOR_TRIM, right = speed - steering - MOTOR_TRIM (differential drive, trimmed)"""
        left = self.speed + self.steering + config.MOTOR_TRIM
        right = self.speed - self.steering - config.MOTOR_TRIM
        return clamp(left, -1.0, 1.0), clamp(right, -1.0, 1.0)
