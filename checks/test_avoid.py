"""Offline checks of the obstacle handling (decision.py, control.py, cup_mask.py, logger). Motors off.

    python3 -B checks/test_avoid.py notebooks/mini_av     (from the repository root; data from /home/jetbot/usb)
"""
import bisect
import csv
import glob
import os
import sys
import tempfile

sys.path.insert(0, sys.argv[1])
sys.path.insert(1, os.path.join(sys.argv[1], "tools"))  # analyze_runs moved to tools/ (REF3)
import cv2  # noqa: E402

import config  # noqa: E402
import cup_mask  # noqa: E402
import lane_mask  # noqa: E402
from control import Controller  # noqa: E402
from decision import (cup_near, AVOID_PHASES, HALT, LINE_RECOVERY, OBSTACLE_AVOIDANCE, ROAD_FOLLOWING, ROAD_RECOVERY, SLOW_DOWN, STOP,  # noqa: E402
                      Decision, cup_ahead, cup_close, cup_gone, reached_horizontal)

DATA = '/home/jetbot/usb/images/datasets/'
LOGS = '/home/jetbot/usb/logs/'
DT = 0.05
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s  %s %s' % ('PASS' if ok else 'FAIL', name, detail))


def percept(**kw):
    p = dict(lane_visible=0.99, lane_x=0.0, curve_probs=[1.0, 0.0, 0.0], curve_dir=0.0, cup_visible=0.0, tape_row=0.0,
             cup_row=0.0, cup_x=0.0, lane_aligned=True, tape_angle=None, cup_bands=[])
    p.update(kw)
    return p


LOST = dict(lane_visible=0.01, lane_aligned=False, lane_x=0.5)
CLOSE = dict(cup_visible=0.99, cup_bands=[(0.0, 100 / 224.0, 250)])


def bands_of(image):
    h, w = image.shape[:2]
    return [(x / (w / 2.0) - 1.0, row / float(h), px) for x, row, px in cup_mask.find_cups(image)]


def start_swerve(side):
    d = Decision(pass_side=side)
    t = 0.0
    for _ in range(3):
        d.update(percept(), t)
        t += DT
    for _ in range(config.OBSTACLE_FRAMES):
        d.update(percept(**CLOSE), t)
        t += DT
    return d, t


def run_until_change(d, t, make, limit=10.0):
    state, phase, since = d.state, d.avoid_phase, t
    while t - since < limit:
        d.update(make(t - since), t)
        if (d.state, d.avoid_phase) != (state, phase):
            return t, t - since
        t += DT
    return t, None


# A. swerve phases, pass left
d, t = start_swerve('left')
check('A1 close cup in the lane starts the swerve with a stop', d.state == OBSTACLE_AVOIDANCE and d.avoid_phase == 'brake')
t, e = run_until_change(d, t, lambda e: percept(tape_angle=-5.0))
check('A2 brake lasts AVOID_BRAKE', d.avoid_phase == 'turn_out' and abs(e - config.AVOID_BRAKE) < 2 * DT)
t, e = run_until_change(d, t, lambda e: percept(tape_angle=-40.0 if e < 0.5 else -11.0, **LOST))
check('A3 turn_out ends at -11', d.avoid_phase == 'arc')
t, e = run_until_change(d, t, lambda e: percept(tape_angle=-3.0 if e < 0.5 else (None if e < 1.6 else 4.0), **LOST))
check('A4 arc ends at +4 after ARC_MIN', d.avoid_phase == 'turn_in' and e >= 1.6)
t, e = run_until_change(d, t, lambda e: percept() if e >= 0.6 else percept(**LOST))
check('A5 turn_in ends on the lane -> ROAD_RECOVERY', d.state == ROAD_RECOVERY)
t, e = run_until_change(d, t, lambda e: percept())
check('A6 recovery -> ROAD_FOLLOWING', d.state == ROAD_FOLLOWING)

# B. pass right mirrored
d, t = start_swerve('right')
t, e = run_until_change(d, t, lambda e: percept())
t, e = run_until_change(d, t, lambda e: percept(tape_angle=40.0 if e < 0.5 else 12.0, **LOST))
check('B1 pass right: turn_out ends at +12', d.avoid_phase == 'arc')
t, e = run_until_change(d, t, lambda e: percept(tape_angle=3.0 if e < 1.2 else -4.0, **LOST))
check('B2 pass right: arc ends at -4', d.avoid_phase == 'turn_in')

# C. limits, windows, edge rule
for phase, limit in (('turn_out', config.TURN_OUT_MAX), ('arc', config.ARC_MAX), ('turn_in', config.TURN_IN_MAX)):
    d, t = start_swerve('left')
    d.avoid_phase, d.phase_since = phase, t
    t, e = run_until_change(d, t, lambda e: percept(**LOST))
    check('C %s without its mark -> HALT at its limit' % phase, d.state == HALT and abs(e - limit) < 2 * DT)
d, t = start_swerve('left')
d.avoid_phase, d.phase_since = 'arc', t
d.update(percept(**LOST), t + config.ARC_STRAIGHT_AFTER - 0.1)
early = d.avoid_action()
d.update(percept(**LOST), t + config.ARC_STRAIGHT_AFTER + 0.1)
check('C the curve drives straight after ARC_STRAIGHT_AFTER', (early, d.avoid_action()) == ('arc', 'pass'))
check('C window: +39 does not end a left turn', not reached_horizontal(39.0, -1, config.TURN_EARLY))
d, t = start_swerve('left')
d.avoid_phase, d.phase_since = 'turn_out', t
d.update(percept(tape_angle=-16.4, **LOST), t)
d.update(percept(tape_angle=-36.8, **LOST), t + DT)
check('C edge leaving the image at -16 ends the turn out', d.avoid_phase == 'arc')

# D. control
c = Controller()
check('D1 turns and arc', c.avoid('brake', 'left', 0.1) == (0.0, 0.0)
      and c.avoid('turn_out', 'left', 0.05) == (-0.35, 0.35) and c.avoid('arc', 'left', 1.0) == (0.37, 0.31)
      and c.avoid('arc', 'right', 1.0) == (0.29, 0.39), str((c.avoid('arc', 'left', 1.0), c.avoid('arc', 'right', 1.0))))
# ARC9: with the trim the curve to the left is the mirror of the curve to the right on a robot with a stronger left motor
check('D1b both swerve curves alike once the stronger left motor is counted (ARC9)',
      abs((0.29 - config.MOTOR_TRIM) - (0.31 + config.MOTOR_TRIM)) < 1e-9 and abs((0.39 + config.MOTOR_TRIM) - (0.37 - config.MOTOR_TRIM)) < 1e-9)
c = Controller()
c.lane_x, c.steering = 0.15, 0.03  # inside a sharp left curve by lane_x, P steering right (S1d0)
c.hold([0.0, 0.05, 0.95], -0.99, 0.05)
check('D2 S1d0: a gap in a sharp left curve turns left even when lane_x says inside', c.steering < 0,
      'steering %+.3f' % c.steering)
# STEER4: a lane_x jump of 0.4 in one step adds at most STEERING_D_MAX; a small change keeps its full D term
def steer_after(step, dt=0.05):
    c = Controller(use_curve=False)  # speed stays at BASELINE_SPEED = STEERING_REF_SPEED: gains unscaled
    c.update(0.0, [1.0, 0.0, 0.0], 0.0, dt)
    c.update(step, [1.0, 0.0, 0.0], 0.0, dt)
    return c.steering
jump, small = steer_after(0.4, 0.1), steer_after(0.02)  # dt 0.1 for the jump: the steering rate limit stays out of it
check('D3 STEER4: the D term is capped on a jump, unchanged on a small change',
      abs(jump - (config.STEERING_KP * 0.4 + getattr(config, 'STEERING_D_MAX', 1.0))) < 1e-9
      and abs(small - config.STEERING_KP * 0.02 - config.STEERING_KD * config.D_SMOOTHING * 0.02 / 0.05) < 1e-9,
      'jump %+.4f small %+.4f' % (jump, small))

# E. replays of the track tests and the failed turn
rows = list(csv.DictReader(open(os.path.join(DATA, '2026-10-29_05-09-11_swerve_test', 'frames.csv'))))
for mirror in (False, True):
    d = Decision(pass_side='right' if mirror else 'left')
    d.enter(OBSTACLE_AVOIDANCE, float(rows[0]['time']))
    d.avoid_phase = 'turn_out'
    switches = []
    for i, r in enumerate(rows):
        image = cv2.imread(os.path.join(DATA, '2026-10-29_05-09-11_swerve_test', r['frame']))
        if mirror:
            image = cv2.flip(image, 1)
        before = (d.state, d.avoid_phase)
        d.update(percept(tape_angle=lane_mask.tape_angle(image), **({} if r['lane_found'] == '1' else LOST)),
                 float(r['time']))
        if (d.state, d.avoid_phase) != before:
            switches.append(i)
        if d.state != OBSTACLE_AVOIDANCE:
            break
    check('E1 swerve test replay%s: same phase frames as on the track' % (' mirrored' if mirror else ''),
          switches == [18, 119, 161], str(switches))  # ARC_TURN_MIN (ARC1, ARC6), then ARC_PAST from the crossing (ARC5)
rows = list(csv.DictReader(open(LOGS + '2026-10-29_05-19-20_avoid3_ccw_1/steps.csv')))
outs = [r for r in rows if r['avoid_phase'] == 'turn_out']
d = Decision(pass_side='left')
d.enter(OBSTACLE_AVOIDANCE, float(outs[0]['time']))
d.avoid_phase = 'turn_out'
end = None
for r in outs:
    d.update(percept(tape_angle=float(r['tape_angle']) if r['tape_angle'] else None, **LOST), float(r['time']))
    if d.avoid_phase == 'arc':
        end = float(r['time'])
        break
check('E2 avoid3_ccw_1: turn out ends when the edge leaves the image', end is not None and 4.5 < end < 4.6)

# H. S1d1 distance from the cup mask: survey photos at measured distances
survey = {}
for f in glob.glob('/home/jetbot/usb/images/obstacle_survey/cup_*cm_*.jpg'):
    cm = int(os.path.basename(f).split('_')[1][:-2])
    survey[cm] = cup_close(percept(cup_visible=0.99, cup_bands=bands_of(cv2.imread(f))))
check('H1 survey: close at 20 and 30 cm, not at 50 cm', survey == {20: True, 30: True, 50: False}, str(survey))

# I. S1d1 on the recorded drive frames: the new rule against the model's rule
ROW_50CM = 88  # a band above this row is 45 cm or further
far_new = far_old = close_new = 0
for log in ['2026-10-29_04-13-04_avoid_ccw_2', '2026-10-29_05-29-08_avoid3_ccw_2', '2026-11-03_04-48-57_adaptive',
            '2026-11-03_04-50-17_adaptive', '2026-11-03_04-52-58_adaptive']:
    steps = list(csv.DictReader(open(LOGS + log + '/steps.csv')))
    times = [float(r['time']) for r in steps]
    frames = sorted(glob.glob(DATA + '%s_drive_%s/frame_*.jpg' % (log[:19], log[20:])))
    for i, f in enumerate(frames):
        r = steps[min(len(steps) - 1, bisect.bisect(times, i * times[-1] / len(frames)))]
        if r['mode'] not in ('ROAD_FOLLOWING', 'SLOW_DOWN'):
            continue
        p = percept(lane_visible=float(r['lane_visible']), lane_x=float(r['lane_x']),
                    cup_visible=float(r['cup_visible']), cup_bands=bands_of(cv2.imread(f)))
        old = (p['cup_visible'] >= 0.5 and float(r['cup_row']) >= 88 / 224.0
               and abs(float(r['cup_x']) - p['lane_x']) < config.CUP_IN_LANE)
        new = cup_close(p)
        ahead = cup_ahead(p)
        far = ahead is None or ahead[1] * 224 < ROW_50CM
        far_old += old and far
        far_new += new and far
        close_new += new
check('I1 drive frames: the new rule never calls a cup 45 cm or further close', far_new == 0,
      '(old model rule did %d times; new rule close on %d frames)' % (far_old, close_new))

# J. which cup counts
p = percept(cup_visible=0.99, cup_bands=[(0.7, 0.60, 500), (0.05, 0.45, 250), (0.0, 0.40, 120)])
check('J1 a nearer cup beside the lane is skipped, the nearest in the lane counts', cup_ahead(p)[:2] == (0.05, 0.45))
check('J2 a cup beside the lane alone is not close', not cup_close(percept(cup_visible=0.99, cup_bands=[(0.7, 0.6, 500)])))
check('J3 no lane: a cup straight ahead still counts (it hides the lane), one to the side does not',
      cup_ahead(percept(cup_visible=0.99, cup_bands=[(0.0, 0.5, 300)], **LOST))[:2] == (0.0, 0.5)
      and cup_ahead(percept(cup_visible=0.99, cup_bands=[(0.5, 0.5, 300)], **LOST)) is None)
check('J4 cup_gone needs no lane: a close band anywhere keeps it', not cup_gone(percept(cup_bands=[(0.0, 0.5, 300)], **LOST))
      and cup_gone(percept(cup_bands=[(0.0, 0.3, 30)])) and cup_gone(percept()))

# K. stop-only
d = Decision(stop_only=True)
t = 0.0
for _ in range(config.OBSTACLE_FRAMES + 1):
    d.update(percept(**CLOSE), t)
    t += DT
stopped = d.state == STOP
for _ in range(config.OBSTACLE_CLEAR_FRAMES + 2):
    d.update(percept(cup_bands=[(0.0, 0.5, 300)], **LOST), t)  # the cup hides the lane: still there
    t += DT
held = d.state == STOP
for _ in range(config.OBSTACLE_CLEAR_FRAMES + 1):
    d.update(percept(), t)
    t += DT
check('K1 stop-only: stops for a cup in the lane, waits while it hides the lane, drives on when gone',
      stopped and held and d.state == ROAD_FOLLOWING)
d = Decision(stop_only=True)
for k in range(10):
    d.update(percept(cup_visible=0.99, cup_bands=[(0.8, 0.5, 300)]), k * DT)
check('K2 stop-only: no stop for a cup beside the lane', d.state == ROAD_FOLLOWING)

# L. approach, stop distance, brake, back up
def band(cm, x=0.0):
    return dict(cup_visible=0.99, cup_bands=[(x, 0.5, (config.CUP_SIZE_CM / cm) ** 2)])


d = Decision(stop_only=True)
d.update(percept(**band(70)), 0.0)
far = d.state
d.update(percept(**band(60)), DT)
near = d.state
d.update(percept(), 2 * DT)
check('L1 approach: SLOW_DOWN for a cup in the lane within 65 cm, not at 70 cm, back when gone',
      far == ROAD_FOLLOWING and near == SLOW_DOWN and d.state == ROAD_FOLLOWING)
d = Decision(stop_only=True)
d.update(percept(**band(60, x=0.8)), 0.0)
check('L2 no approach for a cup beside the lane', d.state == ROAD_FOLLOWING)
check('L3 close from 40 cm', not cup_close(percept(**band(41))) and cup_close(percept(**band(39))))
states = []
for cm in (35.0, config.AVOID_CM - 1):  # AVOID5: the swerve starts 30 % closer than the stop
    d, t = Decision(), 0.0
    for _ in range(config.OBSTACLE_FRAMES + 1):
        d.update(percept(**band(cm)), t)
        t += DT
    states.append(d.state)
check('L3b the swerve starts at AVOID_CM (28 cm), not at 35 cm (AVOID5)', states == [SLOW_DOWN, OBSTACLE_AVOIDANCE],
      str(states))
d = Decision(stop_only=True)
t = 0.0
for _ in range(config.OBSTACLE_FRAMES):
    d.update(percept(**band(30)), t)
    t += DT
phases = [d.stop_phase]
for row in [28, 25, 18, 16, 19, 24, 28, 30, 18, 18]:  # rolls on, too close, backs up, then rolls in again
    t += DT
    d.update(percept(**dict(band(row), **LOST)), t)
    phases.append(d.stop_phase)
check('L4 stop: brake, wait, back once while too close, wait', d.state == STOP and phases[0] == 'brake'
      and 'back' in phases and phases[-1] == 'wait' and phases.count('back') == phases.index('wait', phases.index('back')) - phases.index('back'),
      ' '.join(phases))
d = Decision(stop_only=True)
t = 0.0
for _ in range(config.OBSTACLE_FRAMES):
    d.update(percept(**band(30)), t)
    t += DT
for _ in range(int((config.BRAKE[1] + config.BACKUP_MAX) / DT) + 6):
    t += DT
    d.update(percept(**dict(band(15), **LOST)), t)
check('L5 backing up ends after BACKUP_MAX even if the band stays close', d.stop_phase == 'wait')
c = Controller()
check('L6 wheels: brake pulse, then off; back; swerve brake uses the pulse',
      c.stop('brake', 0.05) == (-0.31, -0.31) and c.stop('brake', 0.2) == (0.0, 0.0)
      and c.stop('back', 1.0) == (-0.31, -0.31) and c.stop('wait', 0.0) == (0.0, 0.0)
      and c.avoid('brake', 'left', 0.05) == (-0.31, -0.31))
rows = list(csv.DictReader(open(LOGS + '2026-11-05_05-00-49_stop_s1d2_1/steps.csv')))
run = 0
fired = None
for r in rows:
    if r['band_row'] and float(r['band_row']) >= 91 / 224.0 and float(r['cup_visible']) >= 0.5:
        run += 1
        if run == config.OBSTACLE_FRAMES:
            fired = (float(r['time']), round(float(r['band_row']) * 224))
            break
    else:
        run = 0
print('      info: stop_s1d2_1 replay: STOP would fire at %.2f s, band row %d (was 3.53 s, row 102)' % fired)

# N. AVOID4 and OBST8: marks that refer to the cup, curve pauses for the cup, turn back, recognition
def at_phase(phase, side='left'):
    d, t = start_swerve(side)
    d.avoid_phase, d.phase_since = phase, t
    return d, t


def cup(cm, x):
    return [(x, 0.5, (config.CUP_SIZE_CM / cm) ** 2)]


d, t = at_phase('turn_out')
d.update(percept(tape_angle=-40.0, cup_bands=cup(30, 0.3), **LOST), t)
d.update(percept(tape_angle=-5.0, cup_bands=cup(25, 0.7), **LOST), t + DT)
check('N1 a tape mark does not end the turn while the cup is in view', d.avoid_phase == 'turn_out')
d.update(percept(tape_angle=-30.0, **LOST), t + 2 * DT)
check('N2 the cup leaving the image on the far side ends the turn', d.avoid_phase == 'arc')
d, t = at_phase('turn_out', 'right')
d.update(percept(cup_bands=cup(25, -0.8), **LOST), t)
d.update(percept(**LOST), t + DT)
check('N3 mirrored for pass right', d.avoid_phase == 'arc')
d, t = at_phase('turn_out')
d.update(percept(cup_bands=cup(30, 0.1), **LOST), t)
d.update(percept(**LOST), t + DT)
check('N4 a band lost in the middle of the image does not end the turn', d.avoid_phase == 'turn_out')
d.update(percept(tape_angle=-5.0, **LOST), t + 2 * DT)
check('N5 without the cup in view the tape mark still ends it', d.avoid_phase == 'arc')
d, t = at_phase('arc')
d.update(percept(cup_bands=cup(30, 0.87), **LOST), t)
pause = d.avoid_action()
d.update(percept(cup_bands=cup(30, -0.6), **LOST), t + DT)
beyond = d.avoid_action()
d.update(percept(**LOST), t + 2 * DT)
check('N6 curve pauses with the cup on its inner side, goes on otherwise', (pause, beyond, d.avoid_action()) == ('pass', 'arc', 'arc'))
d, t = at_phase('arc')
d.update(percept(cup_bands=cup(60, 0.5), **LOST), t)
check('N7 a far cup does not pause the curve', d.avoid_action() == 'arc')
d, t = at_phase('arc')
d.update(percept(cup_bands=cup(14, 0.2), **LOST), t)
check('N8 a band close in the middle during the curve halts', d.state == HALT)
d, t = at_phase('arc')
d.update(percept(cup_bands=cup(14, 0.8), **LOST), t)
check('N9 a close band at the side does not halt', d.state == OBSTACLE_AVOIDANCE and d.avoid_action() == 'pass')
d, t = at_phase('turn_in')
d.update(percept(lane_x=0.3), t + config.TURN_IN_MIN)
check('N10 turn back ends on an aligned lane off center', d.state == ROAD_RECOVERY)
d, t = at_phase('turn_in')
d.update(percept(lane_x=0.3, lane_aligned=False), t + config.TURN_IN_MIN)
check('N11 turn back needs the lane aligned', d.state == OBSTACLE_AVOIDANCE)
c = Controller()
check('N12 pass drives straight', c.avoid('pass', 'left', 1.0) == (config.ARC_STRAIGHT, config.ARC_STRAIGHT))
check('N13 the trigger still needs the model', not cup_close(percept(cup_bands=cup(25, 0.0))))
check('N18 a band cut off by the lower edge counts as right in front', cup_close(percept(cup_visible=0.99, cup_bands=[(0.0, 223 / 224.0, 36)])))
check('N14 approach needs no model', cup_near(percept(cup_bands=cup(60, 0.0))))


def replay_arc(session, start, end):
    """Actions the curve would take on recorded frames between start and end seconds (4 Hz frames)"""
    log = LOGS + session + '/steps.csv'
    last = float(list(csv.DictReader(open(log)))[-1]['time'])
    frames = sorted(glob.glob(DATA + session[:16] + '*_drive_*/frame_*.jpg'))
    period = last / len(frames)
    d, t = at_phase('arc')
    actions = []
    for i, f in enumerate(frames):
        if start <= i * period <= end:
            d.update(percept(cup_bands=bands_of(cv2.imread(f)), **LOST), t + 0.01 * len(actions))
            actions.append(d.avoid_action() if d.state == OBSTACLE_AVOIDANCE else d.state)
    return actions


hit = replay_arc('2026-10-29_05-29-08_avoid3_ccw_2', 39.9, 41.6)
check('N15 the run that drove into the cup: curve pauses when it comes back, stops before the hit',
      'pass' in hit and hit[-1] == HALT, ' '.join(hit))
front = replay_arc('2026-11-03_04-50-17_adaptive', 7.9, 8.4)
check('N16 the gentle-curve run: curve pauses when the cup comes back', 'pass' in front, ' '.join(front))
good = replay_arc('2026-10-29_05-29-08_avoid3_ccw_2', 22.1, 24.4)
check('N17 a good swerve never pauses', set(good) == {'arc'}, ' '.join(good))

# O. the wider curve ends inside the lane (runs avoid4_1, avoid4_2), not at the far border
for name, low, high in (('avoid4_1', 3.3 + config.ARC_PAST, 3.7 + config.ARC_PAST + 0.01),  # ARC2: then ARC_PAST on
                        ('avoid4_2', 3.2 + config.ARC_PAST, 3.6 + config.ARC_PAST + 0.01)):
    rows = list(csv.DictReader(open(glob.glob(LOGS + '*_%s/steps.csv' % name)[0])))
    arc = [r for r in rows if r['phase'] == 'arc']
    d, t0 = at_phase('arc')
    start, end = float(arc[0]['time']), None
    for r in arc:
        d.update(percept(tape_angle=float(r['tape_angle']) if r['tape_angle'] else None,
                         lane_visible=float(r['lane_visible']), lane_x=float(r['lane_x']),
                         lane_aligned=r['lane_aligned'] == '1'), t0 + float(r['time']) - start)
        if d.avoid_phase != 'arc' or d.state != OBSTACLE_AVOIDANCE:
            end = float(r['time']) - start
            break
    check('O1 %s: the curve ends on the lane found' % name, d.avoid_phase == 'turn_in' and end is not None and low < end < high,
          'after %s s' % end)
d, t = at_phase('arc')
d.update(percept(), t + 1.5)
check('O2 the lane found before ARC_TURN_MIN does not end the curve', d.avoid_phase == 'arc')
d, t = at_phase('turn_in')
d.update(percept(), t + 0.1)
check('O3 the turn back does not end at once on the lane found', d.state == OBSTACLE_AVOIDANCE)

# P. LINE_RECOVERY
from decision import LINE_RECOVERY, curve_inside  # noqa: E402
d = Decision(line_recovery=True)
d.update(percept(), 0.0)
t = DT
for _ in range(int(config.LANE_LOST_TIMEOUT / DT) + 3):
    d.update(percept(**LOST), t)
    t += DT
check('P1 lane lost -> LINE_RECOVERY', d.state == LINE_RECOVERY)
check('P2 it stays until drive.py reports', d.update(percept(), t) == LINE_RECOVERY)
d.line_recovery_done(True, t)
check('P3 found -> ROAD_FOLLOWING, follows again', d.state == ROAD_FOLLOWING and d.update(percept(), t + DT) == ROAD_FOLLOWING)
d.enter(LINE_RECOVERY, t)
d.line_recovery_done(False, t)
check('P4 not found -> HALT', d.state == HALT)
d = Decision(pass_side='left', line_recovery=True)
d.enter(OBSTACLE_AVOIDANCE, 0.0)
d.avoid_phase, d.phase_since = 'turn_in', 0.0
d.update(percept(**LOST), config.TURN_IN_MAX + 0.1)
check('P5 a turn without its mark -> LINE_RECOVERY', d.state == LINE_RECOVERY)
d = Decision(pass_side='left', line_recovery=True)
d.enter(OBSTACLE_AVOIDANCE, 0.0)
d.avoid_phase, d.phase_since = 'arc', 0.0
d.update(percept(cup_bands=cup(14, 0.1), **LOST), 0.1)
check('P6 a cup close ahead in the curve still halts', d.state == HALT)

# Q. find_lane stages with a simulated robot, camera and perception
import numpy as np  # noqa: E402
import time as _time  # noqa: E402
import find_lane as fl  # noqa: E402
fl.SETTLE_SECONDS = 0.0
fl.TURN_PULSE = fl.PUSH_PULSE = 0.002
fl.DATASET_ROOT = tempfile.mkdtemp()
fl.UNDO_SECONDS = 1.5


class FakeCamera(object):
    @property
    def value(self):
        return np.zeros((224, 224, 3), np.uint8)


class FakeRobot(object):
    def __init__(self):
        self.commands = []

    def set_motors(self, left, right):
        self.commands.append((left, right))

    def stop(self):
        self.commands.append((0.0, 0.0))


class FakeWatchdog(object):
    def __init__(self):
        import threading
        self.lock = threading.Lock()

    def feed(self):
        pass


class FakeBattery(object):
    def check(self):
        return 12.0


class FakePerception(object):
    """Lane found from the moment `when(finder)` is true"""
    def __init__(self, when):
        self.when, self.finder = when, None

    def observe(self, frame):
        good = self.when(self.finder)
        return percept(lane_visible=0.99 if good else 0.1, lane_aligned=good, lane_x=0.0)


def finder(when):
    robot, p = FakeRobot(), FakePerception(when)
    f = fl.FindLane(p, robot, FakeCamera(), FakeWatchdog(), FakeBattery())
    p.finder = f
    return f, robot


fl.tape_close, real_tape = (lambda frame: True), fl.tape_close
HISTORY = [(0.04, 0.33, 0.3)] * 40
f, robot = finder(lambda f: True)
result = f.run(HISTORY, -1)
check('Q1 undo: wheels run backwards and the lane found ends it', result == 'undo' and robot.commands[0] == (-0.33, -0.3))
f, robot = finder(lambda f: f.stage == 'sweep' and f.heading == 2)
result = f.run(HISTORY, -1)
check('Q2 undo fails: the sweep turns toward the lane first and finds it', result == 'sweep', str(result))
f, robot = finder(lambda f: f.stage == 'sweep' and f.heading == -3)
result = f.run(HISTORY, 1)
check('Q3 sweep to the right', result == 'sweep' and f.heading == -3, '%s %d' % (result, f.heading))
f, robot = finder(lambda f: f.stage == 'search' and f.heading == 3)
result = f.run(HISTORY, 0)
check('Q4 after following: the search keeps the right way', result == 'search', str(result))
f, robot = finder(lambda f: f.stage == 'search' and f.heading == 11)
result = f.run()
check('Q4b without following: any heading counts, direction unknown', result == 'search_any', str(result))
f, robot = finder(lambda f: f.stage == 'search' and abs((f.heading % fl.PULSES_PER_TURN) - fl.PULSES_PER_TURN // 2) <= 1)
result = f.run(HISTORY, 0)
check('Q5 the lane facing the other way only counts in the last round', result == 'search_any'
      and len([r for r in f.rows]) > 3 * fl.PULSES_PER_TURN, '%s, %d stops' % (result, len(f.rows)))
f, robot = finder(lambda f: False)
result = f.run()
check('Q6 not found -> again', result == 'again' and os.path.exists(os.path.join(f.out, 'stops.csv')))
f, robot = finder(lambda f: False)
try:
    f.run(deadline=_time.time() - 1.0)
    stopped = None
except fl.StopRecovery as over:
    stopped = str(over)
check('Q7 time limit ends the search', stopped == 'time up', str(stopped))
import threading  # noqa: E402
event = threading.Event()
event.set()
f, robot = finder(lambda f: False)
try:
    f.run(stop_event=event)
    stopped = None
except fl.StopRecovery as over:
    stopped = str(over)
check('Q8 the Stop button ends the search', stopped == 'stopped by hand', str(stopped))
calls = {'n': 0}


def flicker(f):
    calls['n'] += 1
    return calls['n'] % 2 == 1


f, robot = finder(flicker)
result = f.run(HISTORY[:4], 0)
check('Q9 a lane seen only in single frames is not accepted', result == 'again', str(result))
f, robot = finder(lambda f: False)
f.run(HISTORY, 0)
first = f.undos
f.run(HISTORY, 0)
f.run(HISTORY, 0)
check('Q10 at most two undos in a row', first == 1 and f.undos == 2)
fl.tape_close = real_tape
image = np.zeros((224, 224, 3), np.uint8)
none = lane_mask.tape_row(image)
image[148:152, 40:180] = (200, 100, 30)  # blue tape in BGR
check('Q13 tape_row: 0 without tape, the lowest row with tape', none == 0 and 148 <= lane_mask.tape_row(image) <= 151, '%d %d' % (none, lane_mask.tape_row(image)))
class CupAhead(FakePerception):
    def observe(self, frame):
        return percept(lane_visible=0.1, lane_aligned=False, cup_bands=[(0.0, 0.5, (config.CUP_SIZE_CM / 15.0) ** 2)])


robot = FakeRobot()
f = fl.FindLane(CupAhead(None), robot, FakeCamera(), FakeWatchdog(), FakeBattery())
result = f.run()
check('Q14 a cup in the way does not end the search and the robot never pushes toward it',
      result == 'again' and (fl.PUSH_SPEED, fl.PUSH_SPEED) not in robot.commands, str(result))
f, robot = finder(lambda f: False)
result = f.run()
check('Q15 no tape in any direction: no forward pulses', result == 'again' and (fl.PUSH_SPEED, fl.PUSH_SPEED) not in robot.commands, str(result))
real_situation = fl.situation.situation
for center, heading, expected in ((0.2, 10.0, 'sweep'), (0.9, 10.0, 'sweep'), (1.2, 10.0, 'again'),
                                  (0.2, 60.0, 'again')):  # SIT4: center up to 1.0, lane at most 50 degrees off
    fl.situation.situation = lambda frame, c=center, h=heading: {'zone': 'in lane', 'center': c, 'heading': h}
    class Sees(FakePerception):
        def observe(self, frame):
            return percept(lane_visible=0.7, lane_aligned=False, lane_x=0.3)
    robot = FakeRobot()
    f = fl.FindLane(Sees(None), robot, FakeCamera(), FakeWatchdog(), FakeBattery())
    fl.tape_close = lambda frame: False
    result = f.run([], 1)
    fl.tape_close = real_tape
    check('Q16 lane-position rule: in lane, center %.1f, lane %.0f degrees off -> %s' % (center, heading, expected),
          result == expected if expected == 'sweep' else result not in fl.FOUND, str(result))
fl.situation.situation = real_situation
check('Q11 right way: a full turn counts as none, half a turn is wrong',
      fl.right_way(0) and fl.right_way(fl.PULSES_PER_TURN) and fl.right_way(-3) and not fl.right_way(fl.PULSES_PER_TURN // 2))
d = Decision(line_recovery=True)
d.direction = 'cw'
d.line_recovery_done(True, 1.0)
d.line_recovery_done(True, 2.0)
check('Q12 the driving direction is kept after every line recovery (DIR1)', d.direction == 'cw' and d.pass_side() == 'right')

# S. driving direction from the first sharp curve (DIR1)
SHARP_RIGHT = dict(curve_probs=[0.0, 0.2, 0.8], curve_dir=0.9)
SHARP_LEFT = dict(curve_probs=[0.0, 0.2, 0.8], curve_dir=-0.9)
GENTLE_RIGHT = dict(curve_probs=[0.3, 0.7, 0.0], curve_dir=0.7)


def drive(d, steps, t, **kw):
    for _ in range(steps):
        d.update(percept(**kw), t)
        t += DT
    return t


d = Decision()
t = drive(d, config.DIRECTION_FRAMES - 1, 0.0, **SHARP_RIGHT)
before = (d.direction, d.pass_side())
drive(d, 1, t, **SHARP_RIGHT)
check('S1 five sharp right steps: clockwise, pass right; left before', before == (None, 'left') and
      (d.direction, d.pass_side()) == ('cw', 'right'), str(before))
d = Decision()
drive(d, 20, 0.0, **GENTLE_RIGHT)
check('S2 gentle curves do not decide (run 2026-11-03_04-51-54)', d.direction is None)
d = Decision()
t = drive(d, 3, 0.0, **SHARP_RIGHT)
t = drive(d, 3, t, **SHARP_LEFT)
check('S3 a change of sign restarts the count', d.direction is None)
drive(d, 2, t, **SHARP_LEFT)
check('S4 then five left in a row: counterclockwise', d.direction == 'ccw' and d.pass_side() == 'left')
t = drive(d, 20, t, **SHARP_RIGHT)
check('S5 decided once: later curves the other way do not change it', d.direction == 'ccw')
d = Decision(pass_side='right')
drive(d, 10, 0.0, **SHARP_LEFT)
check('S6 --pass-side still wins', d.pass_side() == 'right')

# T. the turn back turns the other way after going past the lane (TURN1)
d, t = at_phase('turn_in')
d.update(percept(lane_aligned=False, lane_x=0.6), t + 0.1)  # the lane seen early, not yet aligned
d.update(percept(**LOST), t + config.TURN_IN_MIN)
d.update(percept(**LOST), t + 0.1 + config.TURN_PAST - DT)
early = d.avoid_action()
d.update(percept(**LOST), t + 0.1 + config.TURN_PAST + DT)
check('T1 lane seen, then gone for TURN_PAST: turn the other way', (early, d.avoid_action()) == ('turn_in', 'turn_back'))
c = Controller()
check('T2 turn_back spins away from the pass side', c.avoid('turn_back', 'left', 0.5) == (config.TURN_SPEED, -config.TURN_SPEED)
      and c.avoid('turn_in', 'left', 0.5) == (-config.TURN_SPEED, config.TURN_SPEED))
from control import turn_speed  # noqa: E402
check('T2b a long turn speeds up, so a stalled one breaks free (ARC12)',
      turn_speed(0.5) == config.TURN_SPEED and turn_speed(0.8) == config.TURN_SPEED and 0.29 < turn_speed(1.2) < 0.31
      and turn_speed(3.0) == config.TURN_RAMP[2], str([round(turn_speed(x), 3) for x in (0.5, 0.8, 1.2, 3.0)]))
t2 = d.phase_since
d.update(percept(lane_visible=0.7, lane_x=0.2, lane_aligned=False), t2 + 0.3)
check('T3 turn_back ends on a sure lane near the middle, no two-line check -> ROAD_RECOVERY', d.state == ROAD_RECOVERY)
d, t = at_phase('turn_in')
d.update(percept(**LOST), t + 0.1)
d.update(percept(**LOST), t + 1.5)
check('T4 never seen in the turn back: no turn_back (spins on as before)', d.avoid_action() == 'turn_in')
d, t = at_phase('turn_in')
d.update(percept(lane_aligned=False, lane_x=0.6), t + 0.1)
d.update(percept(**LOST), t + 0.1 + config.TURN_PAST + DT)
t2 = d.phase_since
d.update(percept(**LOST), t2 + config.TURN_BACK_MAX + DT)
check('T5 turn_back without the lane for TURN_BACK_MAX -> LINE_RECOVERY', d.state == LINE_RECOVERY or
      (not d.line_recovery and d.state == HALT), d.state)
d, t = at_phase('turn_in')
d.update(percept(lane_x=0.6, lane_aligned=False), t + 0.1)
d.update(percept(lane_x=0.2), t + config.TURN_IN_MIN)
check('T6 a normal turn back still ends on the aligned lane', d.state == ROAD_RECOVERY)

# U. cup check during ROAD_RECOVERY
d, t = at_phase('turn_in')
d.update(percept(lane_x=0.2), t + config.TURN_IN_MIN)
check('U1 the trigger frames of the swerve are cleared on entering ROAD_RECOVERY', d.state == ROAD_RECOVERY and d.close_frames == 0)
t += config.TURN_IN_MIN + DT
for k in range(config.OBSTACLE_FRAMES - 1):
    d.update(percept(lane_x=0.2, **CLOSE), t + k * DT)
before = d.state
d.update(percept(lane_x=0.2, **CLOSE), t + config.OBSTACLE_FRAMES * DT)
check('U2 a cup close ahead for OBSTACLE_FRAMES during recovery: new swerve', before == ROAD_RECOVERY and
      d.state == OBSTACLE_AVOIDANCE and d.avoid_phase == 'brake')
d, t = at_phase('turn_in')
d.update(percept(lane_x=0.2), t + config.TURN_IN_MIN)
t += config.TURN_IN_MIN + DT
for k in range(10):
    d.update(percept(lane_x=0.3, cup_visible=0.99, cup_bands=cup(55, 0.0)), t + k * DT)
check('U3 a cup further than OBSTACLE_CM does not start a swerve in recovery', d.state == ROAD_RECOVERY)

# R. the curve ends when the lane's border has been crossed
def tape(row):
    return dict(LOST, tape_row=row / 224.0)


d, t = at_phase('arc')
d.update(percept(**tape(223)), t + 0.5)  # the old lane at the start does not count
d.update(percept(**tape(140)), t + 0.6)
check('R1 the old lane at the start of the curve is not a crossing', d.avoid_phase == 'arc')
d.update(percept(**tape(223)), t + 2.0)
under = d.avoid_phase
d.update(percept(**tape(190)), t + 2.1)
between = d.avoid_phase
d.update(percept(**tape(140)), t + 2.2)
early = d.avoid_phase
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN + DT)
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN + DT + config.ARC_PAST + 0.01)  # ARC2: straight on first
check('R2 under the nose, then back above the past row: crossed, ending the curve once ARC_TURN_MIN is reached',
      (under, between, early, d.avoid_phase) == ('arc', 'arc', 'arc', 'turn_in'))
d, t = at_phase('arc')
for k, row in enumerate((0, 0, 150, 160, 175)):
    d.update(percept(**tape(row)), t + 1.5 + k * 0.3)
check('R3 tape only approaching does not end the curve', d.avoid_phase == 'arc')

# V. minimum turn of the curve (ARC1), turn back on a curved lane (TURN2), live recovery frames
d, t = at_phase('arc')
d.update(percept(**LOST), t + 0.5)
d.update(percept(tape_angle=-3.0, **LOST), t + 1.5)
d.update(percept(), t + 2.5)
check('V1 a horizontal edge or the lane found before ARC_TURN_MIN does not end the curve', d.avoid_phase == 'arc')
d.update(percept(), t + config.ARC_TURN_MIN + DT)
d.update(percept(), t + config.ARC_TURN_MIN + DT + config.ARC_PAST + 0.01)  # ARC2: straight on first
check('V2 the same lane after ARC_TURN_MIN ends it', d.avoid_phase == 'turn_in')
d, t = at_phase('arc')
d.update(percept(cup_bands=cup(30, 0.87), **LOST), t)  # cup on the inner side: drive straight
d.update(percept(cup_bands=cup(30, 0.87), **LOST), t + 1.0)
d.update(percept(**LOST), t + 1.1)
d.update(percept(), t + config.ARC_TURN_MIN + 0.2)
straight_counted = d.avoid_phase
d.update(percept(), t + config.ARC_TURN_MIN + 1.2)
d.update(percept(), t + config.ARC_TURN_MIN + 1.2 + config.ARC_PAST + 0.01)  # ARC2: straight on first
check('V3 the straight pass does not count as turning', (straight_counted, d.avoid_phase) == ('arc', 'turn_in'))
d, t = at_phase('arc')
d.update(percept(cup_bands=cup(30, 0.87), **LOST), t)
d.update(percept(cup_bands=cup(30, 0.87), **LOST), t + 2.0)
d.update(percept(**LOST), t + config.ARC_STRAIGHT_AFTER + 0.1)
check('V4 no straight-after before the minimum turn', d.avoid_action() == 'arc')
CURVED = dict(lane_visible=0.8, lane_x=0.2, lane_aligned=False)
for direction, turn, expected in (('cw', 0.7, ROAD_RECOVERY), ('cw', -0.7, OBSTACLE_AVOIDANCE),
                                  (None, 0.7, OBSTACLE_AVOIDANCE), ('ccw', -0.7, ROAD_RECOVERY)):
    d, t = at_phase('turn_in')
    d.direction = direction
    d.update(percept(curve_probs=[0.1, 0.3, 0.6], curve_dir=turn, **CURVED), t + config.TURN_IN_MIN)
    check('V5 turn back on an unaligned lane bending %+.1f with direction %s -> %s' % (turn, direction, expected),
          d.state == expected, d.state)
seen = []
f, robot = finder(lambda f: f.stops >= 2)
f.on_frame = lambda frame, p: seen.append(f.stage)
f.run([], 1)
check('V6 the search reports every frame it looks at (cockpit)', len(seen) >= 3 and 'sweep' in seen, str(len(seen)))

# W. straight on past the line after the curve (ARC2), earlier end with the cup in a curve (ARC3)
d, t = at_phase('arc')
d.update(percept(), t + config.ARC_TURN_MIN + DT)
ended = (d.avoid_phase, d.avoid_action())
d.update(percept(), t + config.ARC_TURN_MIN + DT + config.ARC_PAST - 0.05)
still = d.avoid_phase
d.update(percept(**LOST), t + config.ARC_TURN_MIN + DT + config.ARC_PAST + 0.01)
check('W1 after the end mark straight on for ARC_PAST, then the turn in, even with the lane out of view',
      (ended, still, d.avoid_phase) == (('arc', 'pass'), 'arc', 'turn_in'), str((ended, still, d.avoid_phase)))


def swerve_in(probs, turn, side='left'):
    """A swerve started with the curve model reading probs and turn, run to the start of the curve"""
    d, t = Decision(pass_side=side), 0.0
    curve = dict(curve_probs=probs, curve_dir=turn)
    while d.state != OBSTACLE_AVOIDANCE or d.avoid_phase == 'brake':
        d.update(percept(**dict(CLOSE, **curve)), t)
        t += DT
    d.avoid_phase, d.phase_since, d.arc_last, d.arc_turned = 'arc', t, t, 0.0
    return d, t


LEFT_CURVE, RIGHT_CURVE = ([0.1, 0.6, 0.3], -0.8), ([0.1, 0.6, 0.3], 0.8)
for (probs, turn), side, expected in ((LEFT_CURVE, 'left', True), (RIGHT_CURVE, 'right', True),
                                      (RIGHT_CURVE, 'left', False), (([0.9, 0.1, 0.0], -0.1), 'left', False)):
    d, t = swerve_in(probs, turn, side)
    check('W2 cup in a curve bending %+.1f, pass %s: counts as in the curve -> %s' % (turn, side, expected),
          d.cup_in_curve == expected)
d, t = swerve_in(*LEFT_CURVE)
d.update(percept(), t + config.ARC_LANE_MIN - 0.1)
early = d.avoid_phase, d.avoid_action()
d.update(percept(), t + config.ARC_LANE_MIN + DT)
d.update(percept(), t + config.ARC_LANE_MIN + DT + config.ARC_PAST + 0.01)
check('W3 cup in the curve: the lane found after ARC_LANE_MIN ends the curve before ARC_TURN_MIN',
      early == ('arc', 'arc') and d.avoid_phase == 'turn_in', str((early, d.avoid_phase)))
d, t = swerve_in(*LEFT_CURVE)
d.update(percept(tape_angle=3.0, **LOST), t + config.ARC_MIN + DT)  # pass left: the curve turns right
d.update(percept(**LOST), t + config.ARC_MIN + DT + config.ARC_PAST + 0.01)
check('W4 cup in the curve: the edge ahead horizontal after ARC_MIN ends it', d.avoid_phase == 'turn_in', d.avoid_phase)
d, t = swerve_in(*LEFT_CURVE)
d.update(percept(**tape(223)), t + config.ARC_MIN + 0.2)
d.update(percept(**tape(140)), t + config.ARC_MIN + 0.4)
d.update(percept(**LOST), t + config.ARC_MIN + 0.4 + config.ARC_PAST + 0.01)
check('W5 cup in the curve: the border crossed after ARC_MIN ends it', d.avoid_phase == 'turn_in', d.avoid_phase)
d, t = swerve_in(*LEFT_CURVE)
d.update(percept(), t + 0.5)
d.update(percept(tape_angle=3.0, **LOST), t + 0.6)
check('W6 cup in the curve: nothing ends the curve before ARC_MIN', d.avoid_action() == 'arc', d.avoid_action())

# X. the 5 cm on count from the border crossing (ARC4); STEER3 recovery; SIT4 search acceptance
d, t = at_phase('arc')
d.update(percept(**tape(223)), t + 1.5)
d.update(percept(**tape(140)), t + 2.0)  # crossed long before the minimum turn
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN + DT)
check('X1 border crossed long before ARC_TURN_MIN: the turn in starts at once', d.avoid_phase == 'turn_in', d.avoid_phase)
d, t = at_phase('arc')
d.update(percept(**tape(223)), t + config.ARC_TURN_MIN - 0.1)
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN + DT)  # crossed just now
just = d.avoid_phase, d.avoid_action()
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN + DT + config.ARC_PAST + 0.01)
check('X2 border crossed just now: straight on ARC_PAST, then the turn in', just == ('arc', 'pass') and
      d.avoid_phase == 'turn_in', str((just, d.avoid_phase)))
d, t = swerve_in(*LEFT_CURVE)
d.update(percept(tape_angle=3.0, **LOST), t + config.ARC_MIN + DT)  # pass left: the far line ahead
check('X3 in a curve the far line ahead ends the curve without going on', d.avoid_phase == 'turn_in', d.avoid_phase)
d, t = at_phase('arc')
d.update(percept(tape_angle=3.0, **LOST), t + config.ARC_TURN_MIN + DT)
on = d.avoid_phase, d.avoid_action()
d.update(percept(**LOST), t + config.ARC_TURN_MIN + DT + config.ARC_PAST + 0.01)
check('X4 on a straight the far line ahead: straight on ARC_PAST, then the turn in (ARC5)',
      on == ('arc', 'pass') and d.avoid_phase == 'turn_in', str((on, d.avoid_phase)))
d, t = at_phase('arc')
d.update(percept(**tape(223)), t + config.ARC_TURN_MIN - 0.3)
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN - 0.2)  # crossed 0.2 s before the minimum turn
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN + DT)
early = d.avoid_phase
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN - 0.2 + config.ARC_PAST + 0.01)
check('X5 on a straight the turn in starts ARC_PAST after the crossing, not at the minimum turn (ARC5)',
      (early, d.avoid_phase) == ('arc', 'turn_in'), str((early, d.avoid_phase)))
d, t = swerve_in(*LEFT_CURVE)
d.update(percept(**tape(223)), t + config.ARC_MIN + 0.2)
d.update(percept(**tape(140)), t + config.ARC_MIN + 0.4)
d.update(percept(**LOST), t + config.ARC_MIN + 0.4 + config.ARC_PAST_CURVE + 0.01)
check('X6 in a curve the turn in starts ARC_PAST_CURVE after the crossing', d.avoid_phase == 'turn_in', d.avoid_phase)
wheels = Controller().avoid('arc', 'left', 0.5)
check('X7 the swerve curve: outer wheel 0.37, inner 0.31 (ARC6)', wheels == (0.37, 0.31), str(wheels))

# X8-X13. ARC7: after the crossing the turn in starts once the far border is as near as from the lane's middle
d, t = at_phase('arc')
d.update(percept(**tape(223)), t + 1.8)
d.update(percept(**tape(140)), t + 1.9)  # crossed before the minimum turn
d.update(percept(**tape(145)), t + 2.0)
far = d.avoid_phase
d.update(percept(**tape(190)), t + 2.1)
check('X8 on a straight, crossed, far border at the middle row before ARC_TURN_MIN: the turn in at once',
      (far, d.avoid_phase) == ('arc', 'turn_in'), str((far, d.avoid_phase)))
d, t = at_phase('arc')
d.update(percept(**tape(223)), t + config.ARC_TURN_MIN - 0.1)
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN + DT)  # crossed just now: straight on
on = d.avoid_action()
d.update(percept(**tape(190)), t + config.ARC_TURN_MIN + DT + 0.15)
check('X9 on a straight in the pass, far border at the middle row: the turn in before ARC_PAST',
      (on, d.avoid_phase) == ('pass', 'turn_in'), str((on, d.avoid_phase)))
d, t = swerve_in(*LEFT_CURVE)
d.update(percept(**tape(223)), t + config.ARC_MIN + 0.2)
d.update(percept(**tape(140)), t + config.ARC_MIN + 0.4)
d.update(percept(**tape(190)), t + config.ARC_MIN + 0.45)
early = d.avoid_phase
d.update(percept(**tape(223)), t + config.ARC_MIN + 0.4 + config.ARC_PAST_CURVE + 0.01)
check('X10 in a curve the far border mark does not count: the turn in ARC_PAST_CURVE after the crossing (ARC8)',
      (early, d.avoid_phase) == ('arc', 'turn_in'), str((early, d.avoid_phase)))
d, t = at_phase('arc')
for k, row in enumerate((150, 190, 205, 214)):  # the near border coming closer, not yet under the nose
    d.update(percept(**tape(row)), t + 1.5 + k * 0.1)
d.update(percept(**tape(205)), t + config.ARC_TURN_MIN + DT)
check('X11 the near border at the middle row before the crossing ends nothing', d.avoid_action() == 'arc',
      d.avoid_action())
d, t = at_phase('arc')
d.update(percept(tape_angle=3.0, **LOST), t + config.ARC_TURN_MIN + DT)  # ended on a line ahead, not crossed
d.update(percept(**tape(223)), t + config.ARC_TURN_MIN + DT + 0.1)
d.update(percept(**tape(140)), t + config.ARC_TURN_MIN + DT + 0.2)
d.update(percept(**tape(190)), t + config.ARC_TURN_MIN + DT + 0.3)
check('X12 ended on the line ahead, then crossed in the pass: the turn in at the middle row, before ARC_PAST',
      d.avoid_phase == 'turn_in', d.avoid_phase)
# run 2026-11-24_04-51-17, swerve at 18.8 s: frame 80 the near border just crossed, far border at row 140; frame 81
# far border at row 196 (middle); frame 82 on the far border. On the track it turned in after frame 82 (lane lost)
d, t = at_phase('arc')
phases = []
for k, n in enumerate(range(76, 83)):
    image = cv2.imread(DATA + '2026-11-24_04-51-17_drive_adaptive/frame_%05d.jpg' % n)
    d.update(percept(tape_row=lane_mask.tape_row(image) / 224.0, tape_angle=lane_mask.tape_angle(image), **LOST),
             t + 1.9 + k * 0.1)
    phases.append(d.avoid_phase)
check('X13 replay of frames 76-82 (run 04-51-17): the turn in starts on frame 80 or 81 (steep: ARC15), not after 82',
      phases.index('turn_in') in (4, 5) if 'turn_in' in phases else False, ' '.join(phases))
# ARC8, run 2026-11-26_04-59-58 swerve at 27 s (pass right in a right curve): the near border came at -20 to -12
# degrees and left the image under the nose; the old rule turned in right there, on the lane's edge
d, t = swerve_in(*RIGHT_CURVE, side='right')
for k, (angle, row) in enumerate(((-19.3, 184), (-16.6, 200), (-14.5, 210), (-12.1, 214))):
    d.update(percept(tape_angle=angle, **tape(row)), t + 2.0 + k * 0.05)
d.update(percept(tape_angle=None, **tape(223)), t + 2.25)  # the edge has left the image: under the nose
at_edge = d.avoid_phase
d.update(percept(**tape(127)), t + 2.4)  # crossed, the far border ahead
crossed = d.avoid_phase
d.update(percept(**tape(150)), t + 2.4 + config.ARC_PAST_CURVE + 0.01)
check('X14 in a curve the near edge leaving the image is not the end: the crossing, then ARC_PAST_CURVE (ARC8)',
      (at_edge, crossed, d.avoid_phase) == ('arc', 'arc', 'turn_in'), str((at_edge, crossed, d.avoid_phase)))


def replay_curves(session):
    """Every swerve curve of a logged run (with tape_row, from 2026-11-26) replayed from its log rows: (start of the
    curve, turn in time on the track, turn in time now; None = not before the track's turn in + 1 s)"""
    rows = list(csv.DictReader(open(LOGS + session + '/steps.csv')))
    num = lambda x: float(x) if x != '' else None
    out = []
    for i, r in enumerate(rows):
        if r['phase'] != 'arc' or rows[i - 1]['phase'] != 'turn_out':
            continue
        brake = [b for b in rows[:i] if b['phase'] == 'brake'][-1]
        side = 'left' if float(rows[i - 1]['left']) < 0 else 'right'
        d = Decision(pass_side=side)
        start = float(r['time'])
        d.enter(OBSTACLE_AVOIDANCE, start - 1.0)
        d.curve_side = curve_inside(dict(curve_probs=[float(brake[k]) for k in ('p_straight', 'p_gentle', 'p_sharp')],
                                         curve_dir=float(brake['curve_dir'])))
        d.cup_in_curve = d.curve_side is not None and d.curve_side == side
        d.avoid_phase, d.phase_since, d.arc_last, d.edge_angle = 'arc', start, start, num(rows[i - 1]['tape_angle'])
        track = next((float(x['time']) for x in rows[i:] if x['phase'] not in ('arc', 'pass')), None)
        if track is None:  # the run ended during the curve
            continue
        now = None
        for x in rows[i:]:
            t = float(x['time'])
            if t > track + 1.0:
                break
            cm = num(x['band_cm'])
            bands = [(float(x['band_x']), float(x['band_row']), (config.CUP_SIZE_CM / cm) ** 2)] if cm else []
            d.update(percept(lane_visible=float(x['lane_visible']), lane_x=float(x['lane_x']),
                             lane_aligned=x['lane_aligned'] == '1', tape_angle=num(x['tape_angle']),
                             tape_row=float(x['tape_row']), cup_bands=bands, cup_visible=float(x['cup_visible'])), t)
            if d.state != OBSTACLE_AVOIDANCE or d.avoid_phase not in ('arc',):
                now = t
                break
        out.append((start, track, now))
    return out


# ARC10, run 2026-11-30_02-05-29 swerve at 39.9 s: the curve started on the old border, still under the nose at
# ARC_MIN; it leaving read as the crossing and the far border mark turned in after 1.6 s, outside the road (lane lost)
bad = [c for c in replay_curves('2026-11-30_02-05-29_adaptive') if abs(c[0] - 40.91) < 0.05][0]
check('X15 replay: the old border still under the nose at ARC_MIN is no crossing (ARC10)',
      bad[2] is None or bad[2] > bad[1] + 0.3, str(bad))
good = [c for s in ('2026-11-26_05-31-08_adaptive', '2026-11-30_02-05-29_adaptive') for c in replay_curves(s)
        if abs(c[0] - 40.91) >= 0.05]
same = [c for c in good if c[2] is not None and -0.45 < c[2] - c[1] < 0.02]  # ARC12-15: straights turn in earlier
check('X16 replay: the other %d logged curves end at the same step as on the track or up to 0.45 s earlier' % len(good),
      len(same) == len(good), ' '.join('%.2f:%.2f/%s' % (a, b, '%.2f' % c if c else '-') for a, b, c in good))
# ARC14, run 2026-11-30_02-32-20 (clockwise; user: straight cup 1 a little short, straight cup 2 too far, curve cup
# good): cup 2 crossed the lane steeply (far border -3 to +8 degrees) -> earlier; cup 1 flat (-25 degrees) -> not earlier
by_track = {round(b, 2): c for a, b, c in replay_curves('2026-11-30_02-32-20_adaptive')}
cup2 = [by_track[t] - t for t in (15.19, 39.03)]
cup1 = [by_track[t] - t for t in (29.04, 53.83)]
curve = [by_track[t] - t for t in (21.91, 46.27)]
check('X18 replay 02-32-20: steep straight cup turns in earlier, flat one not earlier, curve cup the same (ARC14)',
      all(x <= -0.08 for x in cup2) and all(x >= -0.01 for x in cup1) and all(abs(x) < 0.02 for x in curve),
      'cup2 %s cup1 %s curve %s' % (cup2, cup1, curve))
# ARC15, run 2026-11-30_02-42-34 (anticlockwise; user: cup 1 once too far, cup 3 once a little short): the steep
# crossing at cup 1 (far border -7 degrees, turn in 1.68 s) -> earlier; the flat one at cup 3 (17 degrees) -> not earlier
by_track = {round(b, 2): c for a, b, c in replay_curves('2026-11-30_02-42-34_adaptive')}
steep, flat, curve = by_track[29.8] - 29.8, by_track[44.87] - 44.87, by_track[37.74] - 37.74
check('X19 replay 02-42-34: passing left too, steep crossing earlier, flat not earlier, curve the same (ARC15)',
      steep <= -0.08 and flat >= -0.01 and abs(curve) < 0.02, 'steep %+.2f flat %+.2f curve %+.2f' % (steep, flat, curve))
# ARC13, run 2026-11-30_02-27-20 swerve at 10.8 s (user: the turn to get straight again was weird): the turn in found
# the lane, aligned and near the middle, at 14.99 s, but TURN_IN_MIN held it to 15.20 s and it turned past the lane
rows = [r for r in csv.DictReader(open(LOGS + '2026-11-30_02-27-20_adaptive/steps.csv')) if 14.76 <= float(r['time']) <= 15.3]
d, t = at_phase('turn_in', 'left')
start, ended = float(rows[0]['time']), None
for r in rows:
    d.update(percept(lane_visible=float(r['lane_visible']), lane_x=float(r['lane_x']), lane_aligned=r['lane_aligned'] == '1',
                     tape_angle=float(r['tape_angle']) if r['tape_angle'] else None, tape_row=float(r['tape_row'])),
             t + float(r['time']) - start)
    if d.state != OBSTACLE_AVOIDANCE:
        ended = float(r['time'])
        break
check('X17 replay: the turn in ends when the lane is found again (14.99 s), not after TURN_IN_MIN (15.20 s) (ARC13)',
      ended is not None and ended < 15.02, str(ended))


def in_recovery(**kw):
    d = Decision(**kw)
    d.enter(ROAD_RECOVERY, 0.0)
    return d


SEEN = dict(lane_visible=0.95, lane_x=0.3, lane_aligned=False)  # seen, not yet centered
d = in_recovery(line_recovery=True)
for k in range(int((config.RECOVER_TIMEOUT + 0.5) / DT)):
    d.update(percept(**SEEN), k * DT)
check('Y1 ROAD_RECOVERY ends after RECOVER_TIMEOUT in all (STEER3 undone)', d.state == LINE_RECOVERY, d.state)
d = in_recovery()
states = []
for k in range(config.RECOVER_FRAMES + 1):
    d.update(percept(), k * DT)
    states.append(d.state)
check('Y3 following again after RECOVER_FRAMES steps with the lane found, not before',
      states[config.RECOVER_FRAMES - 2] == ROAD_RECOVERY and states[-1] == ROAD_FOLLOWING, states[-1])

import types  # noqa: E402
fake_jetbot = types.ModuleType('jetbot')
fake_jetbot.Camera = fake_jetbot.Robot = object
sys.modules.setdefault('jetbot', fake_jetbot)
fake_perception = types.ModuleType('perception')  # drive.py only needs the name here (no torch on the host)
fake_perception.Perception = object
sys.modules.setdefault('perception', fake_perception)
import drive  # noqa: E402
SHARP_LEFT = dict(curve_probs=[0.0, 0.1, 0.9], curve_dir=-0.9)
for gap, expected in ((0.2, 'hold'), (config.LANE_LOST_TIMEOUT + 0.2, 'recover')):
    d, c = in_recovery(pass_side='left'), Controller()
    d.update(percept(lane_x=0.2, lane_aligned=False, **SHARP_LEFT), 0.0)  # the lane seen once
    d.update(percept(**dict(LOST, **SHARP_LEFT)), gap)
    left, right = drive.wheel_command(d.state, percept(**dict(LOST, **SHARP_LEFT)), d, c, DT, gap)
    got = 'hold' if left < right else 'recover'  # hold turns into the left curve; the search turns away from the pass side
    check('Y5 ROAD_RECOVERY, sharp left curve, lane gone %.1f s after it was seen: %s (RECOV3)' % (gap, expected),
          got == expected, '%s %.2f %.2f' % (got, left, right))
d, c = in_recovery(pass_side='left'), Controller()
d.update(percept(**LOST), 0.0)
left, right = drive.wheel_command(d.state, percept(**LOST), d, c, DT, 0.0)
check('Y6 ROAD_RECOVERY before the lane was seen: the search turn away from the pass side', left > right,
      '%.2f %.2f' % (left, right))

import find_lane  # noqa: E402
for session, stop, expected, what in (('2026-11-23_04-04-32_find_lane', 0, True, 'in the lane at a curve, near the right line'),
                                      ('2026-11-23_04-04-32_find_lane', 1, True, 'the same, one pulse on'),
                                      ('2026-11-23_04-04-32_find_lane', 7, False, 'facing across toward a cup'),
                                      ('2026-11-23_03-23-56_find_lane', 37, False, 'open floor near the wall')):
    row = list(csv.DictReader(open(DATA + session + '/stops.csv')))[stop]
    frame = cv2.imread(DATA + session + '/frame_%05d.png' % stop)
    ok = find_lane.in_lane(percept(lane_visible=float(row['lane_visible'])), frame)
    check('Z1 search stop %s %d (%s) accepted -> %s' % (session[5:16], stop, what, expected), ok == expected, str(ok))
print('      info: open-floor stop 03-23-56 #35 reads in lane on one frame (old rule too); the confirm frames rejected it')

# PS. in a curve always pass on its inside, both ways round (PASS3)
for (probs, turn), direction, expected, what in ((RIGHT_CURVE, None, 'right', 'right curve, direction not known yet'),
                                                 (LEFT_CURVE, 'cw', 'left', 'left curve while the direction says cw'),
                                                 (RIGHT_CURVE, 'ccw', 'right', 'right curve while the direction says ccw'),
                                                 (([0.9, 0.1, 0.0], -0.1), None, 'left', 'straight, direction not known'),
                                                 (([0.9, 0.1, 0.0], 0.1), 'cw', 'right', 'straight, direction cw')):
    d, t = Decision(), 0.0
    d.direction = direction
    while d.state != OBSTACLE_AVOIDANCE or d.avoid_phase == 'brake':
        d.update(percept(**dict(CLOSE, curve_probs=probs, curve_dir=turn)), t)
        t += DT
    wheels = Controller().avoid(d.avoid_action(), d.pass_side(), 0.2)
    turns = 'left' if wheels[0] < wheels[1] else 'right'
    check('PS %s: pass %s, turn out %s, curve rule %s' % (what, expected, turns, d.cup_in_curve),
          d.pass_side() == expected and turns == expected and d.cup_in_curve == (probs[1] >= 0.5), d.pass_side())

# G. logger
config.LOG_ROOT = tempfile.mkdtemp()
from logger import COLUMNS, RunLogger  # noqa: E402
import analyze_runs  # noqa: E402,F401
log = RunLogger('test', {})
row = {k: 0.0 for k in COLUMNS}
row.update(mode='OBSTACLE_AVOIDANCE', curve_class='straight', phase='arc', tape_angle=None, band_x=None,
           band_row=None, band_cm=None, bands=0)
log.step(**row)
log.close('test')
lines = list(csv.DictReader(open(os.path.join(log.dir, 'steps.csv'))))
check('G1 logger writes the new columns', lines[0]['band_row'] == '' and lines[0]['bands'] == '0')
check('G2 phases', AVOID_PHASES == ('brake', 'turn_out', 'arc', 'turn_in'))

# W. FIX1: a weak first frame after the startup wait does not end the run; a long gap still counts as lost
d = Decision(line_recovery=True)
d.update(percept(**LOST), 0.0)
first = d.state
for i in range(1, 12):
    d.update(percept(**LOST), i * DT)
check('W1 weak first frame: still following, lost only after LANE_LOST_TIMEOUT', first == ROAD_FOLLOWING
      and d.state == LINE_RECOVERY, '%s %s' % (first, d.state))

# M. parking: the lot's middle, the offset check, the sideways correction, driving in on the middle, park again
import math  # noqa: E402
import threading  # noqa: E402
import park_mask  # noqa: E402
from decision import LEAVE_PARKING, PARKING  # noqa: E402

perfect = park_mask.find_lot(cv2.imread('/home/jetbot/usb/images/park_calibration/perfect_1.jpg'))
right_of_lot = park_mask.find_lot(cv2.imread(DATA + '2026-12-03_04-12-00_drive_adaptive/frame_00071.jpg'))
check('M1 lot middle: parked perfectly about 0, standing right of the lot negative',
      abs(perfect[4]) < 0.05 and right_of_lot[4] < -0.1, '%.3f %.3f' % (perfect[4], right_of_lot[4]))


def lot_percept(middle, angle=0.0, top=0.45, seen=0.99):
    return percept(lane_visible=0.02, lane_aligned=False, tape_angle=angle, tape_row=0.85, lot_visible=seen,
                   lot=(middle, 0.85, 900, top, middle))


def parking_at(phase, t=0.0):
    d = Decision(park_armed=threading.Event())
    d.enter(PARKING, t)
    d.park_phase = phase
    return d


d = parking_at('center')
d.update(lot_percept(0.03, angle=1.0), 0.0)
check('M2 centered (0.03 at 1 degree): drive in', d.park_phase == 'enter', d.park_phase)
d = parking_at('center')
d.update(lot_percept(0.2, angle=-1.0), 0.0)
check('M3 lot center 0.2 to the right: correction to the right', d.park_phase == 'slide_turn' and d.slide_side == 1
      and abs(d.offset - (0.2 + config.PARK_MID_PER_DEG)) < 1e-9, '%s %d %.3f' % (d.park_phase, d.slide_side, d.offset))
t = config.PARK_NUDGE_WAIT + DT
d.update(lot_percept(0.2, angle=0.0), t)
wheels = Controller().park(d.park_phase, d.park_side, 0.01, 0.0, d.nudge)
check('M4 to go right it turns left first (backing up then moves it right)', d.nudge < 0 and wheels[0] < wheels[1],
      '%d %s' % (d.nudge, wheels))
for _ in range(int(1.0 / DT)):  # the nudge ends, the robot stands, the angle is read again
    t += DT
    d.update(lot_percept(0.2, angle=config.PARK_SLIDE_DEG - 2.0), t)
    if d.park_phase != 'slide_turn':
        break
expect = 0.2 * config.PARK_SLIDE_PER_X / math.sin(math.radians(config.PARK_SLIDE_DEG - 2.0))
check('M5 turned about PARK_SLIDE_DEG: back up offset * PER_X / sin(angle)',
      d.park_phase == 'slide' and abs(d.slide_time - expect) < 0.05, '%s %.2f %.2f' % (d.park_phase, d.slide_time, expect))
back = Controller().park('slide', d.park_side, 0.3, 0.0, 0, d.slide_time)
brake = Controller().park('slide', d.park_side, d.slide_time + 0.05, 0.0, 0, d.slide_time)
check('M6 slide backs up, then a forward brake pulse', back[0] < 0 and back[1] < 0 and brake[0] > 0 and brake[1] > 0,
      '%s %s' % (back, brake))
d.update(lot_percept(0.05, angle=2.0), t + d.slide_time + config.BRAKE[1] + 0.01)
check('M7 after the slide: square up again', d.park_phase == 'align', d.park_phase)
d = parking_at('center')
d.slides = config.PARK_SLIDES
d.update(lot_percept(0.3), 0.0)
check('M8 corrections used up: drive in as it stands', d.park_phase == 'enter', d.park_phase)
d = parking_at('slide_turn')
d.offset, d.slide_side = 0.2, 1
d.update(lot_percept(0.2, angle=None), 0.0)
d.update(lot_percept(0.2, angle=None), DT)
check('M9 no lane edge to turn by: drive in, never back up blind', d.park_phase == 'enter', d.park_phase)
d = parking_at('center')
d.update(percept(lane_visible=0.02, tape_angle=1.0, lot_visible=0.0, lot=None), 0.0)
check('M14 no lot in view in front of it: HALT, never drive in blind', d.state == HALT, d.state)
c = Controller()
right_turn = c.park('enter', 'left', 0.5, 0.1)
left_turn = c.park('enter', 'left', 0.5, -1.0)
low = config.PARK_SPEED - abs(config.MOTOR_TRIM)
check('M10 driving in: lot center right -> turn right; the inner wheel never below PARK_SPEED - trim, the turn capped',
      right_turn[0] > right_turn[1] and left_turn[1] > left_turn[0] and min(right_turn + left_turn) >= low - 1e-9
      and abs((left_turn[1] - left_turn[0]) - (2 * config.PARK_STEER_MAX - 2 * config.MOTOR_TRIM)) < 1e-9,
      '%s %s' % (right_turn, left_turn))
d = parking_at('enter')
d.lot_seen_at = 0.0
d.update(lot_percept(0.0, top=config.PARK_STOP_TOP), 0.1)
check('M11 parked when the top of the P comes down', d.state == HALT and d.halt_reason == 'parked', d.halt_reason)
d = Decision(park_armed=threading.Event())
d.leave_lot('park', 0.0)
d.leave_phase, d.phase_since = 'align', 0.0
d.start_square_up(0.0)
d.update(lot_percept(0.0, angle=1.0), config.PARK_NUDGE_WAIT + DT)
check('M12 park again: backed out and squared up -> PARKING center, no lap direction', d.state == PARKING
      and d.park_phase == 'center' and d.direction is None and d.repark, '%s %s' % (d.state, d.park_phase))
d = Decision(park_armed=threading.Event())
d.leave_lot('cw', 0.0)
d.leave_phase, d.phase_since = 'align', 0.0
d.start_square_up(0.0)
d.update(lot_percept(0.0, angle=1.0), config.PARK_NUDGE_WAIT + DT)
check('M13 leaving clockwise still turns onto the lane', d.state == LEAVE_PARKING and d.leave_phase == 'turn'
      and d.direction == 'cw', '%s %s' % (d.state, d.leave_phase))

night = cv2.imread('/home/jetbot/usb/images/park_calibration/night_2026-12-05/front_1.jpg')
pale = park_mask.find_lot(night, pale=True)
check('M15 evening light: the HSV test misses the lot, the pale tape test finds it with its middle',
      park_mask.find_lot(night) is None and pale is not None and pale[4] is not None and abs(pale[4]) < 0.05,
      str(pale))
plain = sorted(glob.glob(DATA + '2026-11-2[0-4]_*/frame_*.jpg'))[::60][:40]
extra = [f for f in plain if park_mask.lot_pixels(cv2.imread(f), pale=True).sum()
         > park_mask.lot_pixels(cv2.imread(f)).sum()]
check('M16 frames from before the lot was taped: the pale tape test adds no tape', len(plain) >= 30 and not extra,
      '%d frames, extra in %s' % (len(plain), extra[:3]))

print('%d of %d checks pass' % (sum(results), len(results)))
