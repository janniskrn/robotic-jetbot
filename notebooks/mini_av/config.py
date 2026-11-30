"""All tuning values of the driving program in one place. The history of each value is in DECISIONS.md (IDs)."""

import os

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(HERE, 'models')        # SD card
LOG_ROOT = '/workspace/usb/logs'                # USB stick (inside the Jupyter container)

# Perception
LANE_VISIBLE_THRESHOLD = 0.5  # lane model probability above which the lane counts as visible
CURVE_EVERY = 2               # run the curve model every Nth frame (the curvature changes slowly)
OBSTACLE_EVERY = 2            # run the obstacle model every Nth frame, between the curve frames (saves 12 ms per step)
LOT_EVERY = 2                 # look for the parking lot every Nth frame unless parking is armed or under way: the lot
                              # mask and the park model on every frame slowed the loop from 0.056 to 0.060 s (90 %:
                              # 0.058 to 0.069) and the robot wobbled (user, PARK24)
CURVE_SMOOTHING = 0.3         # weight of a new curve prediction in the running average (single frames flickered)

# Steering (D4, D4c): PD on the lane center, lane_x -1 (left edge) .. 1 (right edge), plus a curve feedforward (D4f)
STEERING_KP = 0.15      # wheel speed difference per unit of lane_x (0.35 made the robot swing)
STEERING_KD = 0.06      # per unit of lane_x change per second (damping; 0.03 let the swing grow at 0.39)
D_SMOOTHING = 0.5       # weight of the new lane_x in the smoothed value the D term uses (P stays on the raw value)
STEERING_D_MAX = 0.04   # largest turn the D term may add: its spikes at curve exits and rejoins drove the wobble (STEER4)
FEEDFORWARD_GENTLE = 0.015  # base turn in a gentle curve (times the curve model's probability)
FEEDFORWARD_SHARP = 0.04    # base turn in a sharp curve (0.07 cut over the inner line)
FEEDFORWARD_MIN_DIR = 0.2   # |curve_dir| below which the curve's direction is unclear: no feedforward (DATA2)
FEEDFORWARD_MAX_INSIDE = 0.10  # lane_x toward the outside of the curve from which no feedforward is added (already inside)
STEERING_REF_SPEED = 0.32  # speed the gains were tuned at; at higher speeds they shrink by REF/speed
STEERING_RATE = 2.0     # maximum change of the steering command per second
MOTOR_TRIM = -0.01      # added to the left wheel, subtracted from the right: the robot drifts right

# Speed (D5): speed per curve class, blended by the curve model's probabilities
SPEED_STRAIGHT = 0.40
SPEED_GENTLE = 0.35
SPEED_SHARP = 0.31      # the robot does not move below about 0.27
TURN_SLOW_START = 0.10  # |lane_x| from which the robot counts as turning and slows down
TURN_SLOW_FULL = 0.30   # |lane_x| from which it drives at SPEED_SHARP
SPEED_UP_RATE = 0.10    # maximum speed increase per second
SPEED_DOWN_RATE = 0.40  # maximum speed decrease per second (brake faster than accelerate)
BASELINE_SPEED = 0.32   # comparison run: stock JetBot style, constant speed, plain P steering

# Decision
LANE_LOST_TIMEOUT = 0.5  # seconds without a visible lane before the lane counts as lost
SLOW_DOWN_ENTER = 0.5    # p_sharp above which the state machine enters SLOW_DOWN
SLOW_DOWN_EXIT = 0.3     # p_sharp below which it returns to ROAD_FOLLOWING (hysteresis)
# Driving direction (DIR1): set once at the first sharp curve; on the oval all curves bend the same way (right = cw)
DIRECTION_SHARP = 0.5    # p_sharp from which a step counts (a gentle curve once decided wrong)
DIRECTION_MIN_DIR = 0.5  # |curve_dir| from which the curve's direction is clear
DIRECTION_FRAMES = 5     # steps in a row with a sharp curve the same way

# Cups (OBST9, LEARN1): distance in cm = CUP_SIZE_CM / sqrt(red band pixels), from the cup mask
OBSTACLE_VISIBLE_THRESHOLD = 0.5  # obstacle model probability above which a cup counts as seen
CUP_SIZE_CM = 405.0
BAND_CUT_ROW = 222 / 224.0  # a band reaching this row is cut off by the image edge: right in front of the robot
APPROACH_CM = 65.0         # a cup in the lane this close slows the robot (SLOW_DOWN)
OBSTACLE_CM = 40.0         # stop-only: a cup in the lane this close stops the robot (it rolls on about 15 cm)
AVOID_CM = 28.0            # a cup in the lane this close starts the swerve: 30 % closer than 40 cm, a tighter turn
                           # around the cup (AVOID5)
OBSTACLE_CLEAR_CM = 60.0   # the cup counts as gone when no band is this close (hysteresis)
OBSTACLE_FRAMES = 4        # steps in a row with a close cup before the robot counts as blocked
OBSTACLE_CLEAR_FRAMES = 5  # steps in a row with the cup gone before it drives on (stop_only)
CUP_IN_LANE = 0.4          # |band x - lane_x| below which a cup is in the lane
CUP_DEAD_AHEAD = 0.25      # |band x| below which a cup is straight ahead, whatever the lane model says (it hides the lane)

# Stop in front of a cup (stop_only)
BRAKE = (0.31, 0.1)        # reverse wheel speed and seconds right after a stop (at 0 the wheels coast)
BACKUP_CM = 20.0           # standing with the nearest band this close, the robot backs up
BACKUP_TARGET_CM = 26.0    # until the band is further than this
BACKUP_SPEED = 0.31        # backwards, the slowest that moves the robot
BACKUP_MAX = 2.0           # seconds of backing up at most

# Swerve (AVOID3, AVOID4): turn 90 degrees toward the pass side, curve around the cup, turn back onto the lane.
# No encoders or gyro (MOVE2): every phase ends on a camera mark (HYBRID) and has a time limit
AVOID_BRAKE = 0.3          # seconds standing still before the first turn (turning while rolling overshot)
TURN_SPEED = 0.28          # slowest wheel speed that turns reliably in place (0.27 stalled)
TURN_KICK = (0.35, 0.1)    # wheel speed and seconds at the start of a turn, to break the robot free
TURN_RAMP = (0.8, 0.05, 0.33)  # a turn still going after 0.8 s speeds up 0.05 per second, up to 0.33: right turns
                               # are slower and stalled twice with tape under the nose (ARC12)
TURN_EARLY = 13.0          # tape angle (degrees) before horizontal at which a turn stops (it turns on 11-14 degrees)
TURN_LOST = 25.0           # within this many degrees of horizontal, the edge leaving the image also ends the turn
TURN_JUMP = 10.0           # degrees the angle may jump back before it counts as another tape piece
TURN_OUT_MAX = 2.5         # seconds the turn out may take
TURN_IN_MIN = 0.4          # seconds the turn back lasts at least (it starts on the lane, crossing it at an angle)
TURN_IN_MAX = 2.2          # seconds the turn back may take (longer: it turned past the lane)
TURN_IN_CENTERED = 0.4     # |lane_x| below which the turn back ends; ROAD_RECOVERY then centers the robot
TURN_PAST = 0.5            # seconds without the lane after it was seen in the turn back: turned past it (TURN1)
TURN_BACK_MAX = 1.5        # seconds the turn the other way may take
TURN_BACK_SURE = 0.6       # lane model value that ends a turn back without the two-line check (TURN1, TURN2)
CUP_NEAR_CM = 50.0         # during a swerve only bands this close count (cups further back are not this one)
CUP_EDGE = 0.6             # image x (0..1 toward the edge) from which a cup that is gone counts as left sideways
ARC_WHEELS = (0.38, 0.30)  # outer and inner wheel in the curve around the cup, before MOTOR_TRIM: passing left
                           # 0.37 / 0.31 (ARC6), passing right 0.29 / 0.39, so both curves are alike (ARC9)
ARC_STRAIGHT = 0.335       # both wheels while the cup is in view during the curve: drive on past it
ARC_STOP_CM = 16.0         # a band this close in the middle of the image during the curve: stop
ARC_STOP_X = 0.5           # |band x| below which that band counts as in the middle
ARC_TURN_MIN = 2.5         # seconds of curving before the curve may end: about 90 degrees (ARC1, ARC6; an estimate,
                           # measure with the motion test `arc`)
ARC_MIN = 1.5              # seconds of curve before tape under the nose counts: before, it is the old lane's border,
                           # once still under the nose at 1.0 s (ARC10); every real crossing came at 1.7 s or later
ARC_LANE_MIN = 2.1         # cup in a curve (ARC3, ARC6): seconds of curve before the lane found ends it
ARC_PAST = 0.5             # straights: seconds straight on after the lane's border was crossed before the turn in at
                           # the latest, when the far border is not seen coming (ARC5, ARC7)
ARC_PAST_CURVE = 0.2       # cup in a curve: seconds straight on after the crossing, always (ARC2, ARC4, ARC8)
ARC_EARLY = 5.0            # tape angle (degrees) before horizontal at which the curve ends
TAPE_UNDER_ROW = 215 / 224.0  # lowest tape at this row: the lane's border is under the robot's nose
TAPE_PAST_ROW = 175 / 224.0   # lowest tape back above this row: the border is crossed
TAPE_MIDDLE_ROW = 160 / 224.0  # straights: after the crossing, the far border down to this row: turn in; the robot
                               # rolls on a few cm into the lane's middle (ARC7, ARC13: 185 rolled onto the far border
                               # with the tighter curve, the rejoins rated good turned in at 156-161). Not in curves (ARC8);
                               # used when no far border angle was seen
MIDDLE_ROWS = (140 / 224.0, 175 / 224.0)  # that row when the robot crosses the lane steeply / flat: a steep crossing
MIDDLE_ANGLES = (8.0, 22.0)               # needs a long turn in that rolls the robot on, a flat one a short turn; by
                                          # the far border's tape angle, 8 degrees or less = steep, 22 or more = flat,
                                          # in between in proportion (ARC14; both sides ARC15)
ARC_STRAIGHT_AFTER = 2.9   # seconds after which the curve goes straight (after ARC_TURN_MIN): no circling (ARC6)
ARC_MAX = 8.0              # seconds the curve may take in all

# Road recovery
RECOVER_SPEED = 0.31       # forward speed while the lane is not seen (the slowest that moves the robot)
RECOVER_TURN = 0.04        # gentle turn while the lane is not seen
RECOVER_CENTERED = 0.15    # |lane_x| below which the lane counts as found (and the lane mask sees the robot aligned)
RECOVER_FRAMES = 5         # steps in a row with the lane found before normal following resumes
RECOVER_TIMEOUT = 4.0      # seconds without finding the lane before LINE_RECOVERY

# Parking (PARK1): the cockpit's "Park at next lot" button arms it; unarmed, the lot is only shown
PARK_VISIBLE_THRESHOLD = 0.5  # park model probability above which the yellow tape is the lot
PARK_NEAR_ROW = 0.55       # the lot's lowest tape row (mask) from which it is near: the pass beside it starts (the
                           # near corner reaches about 0.57-0.72 before it leaves the image at the side)
PARK_FRAMES = 2            # steps in a row with the lot near before the pass starts
PARK_PASS = {'left': 1.5, 'right': 0.7}  # seconds of lane following at SPEED_SHARP from there until the robot is
                           # beside the lot, by the lot's side (PARK5, PARK8, PARK11, PARK12, PARK19): clockwise 1.5
                           # centered (park_cycle14); anticlockwise 1.45 too far (+0.84), 0.55 early (-0.18), 0.45 early
                           # (-0.30): 0.7
PARK_TURN_MAX = 2.5        # seconds the turn toward the lot may take (it ends when the lane edge ahead looks horizontal)
PARK_TURN_LEAD = 0.15      # seconds the turn rolls on after the stop (camera lag and coasting: 0.11-0.18 s at 85-120
                           # degrees per second, 28 turns today): it ends when angle + turn rate * this reaches the
                           # horizontal, one move without nudges (user: "clean and in one move"; PARK25). A fixed 20
                           # degrees early (PARK14) ended between -15 and +8
PARK_ALIGN_DEG = 5.0       # the lane edge ahead further off than this: square up with nudges (PARK4); below it the
                           # heading hold while driving in (PARK_KA) takes out the rest in one move (PARK25)
PARK_FINE_DEG = 5.0        # further off than this a nudge uses both wheels (about 5 degrees), closer one wheel (about 1)
PARK_NUDGE = (0.36, 0.05)  # wheel speed and seconds of one small turn while squaring up, on one wheel (the other
                           # stands): both wheels turned 2-10 degrees per nudge (park_cycle5_ccw), one wheel about half
                           # (the turn overshoots about 14 degrees, turn test 04-53-10; PARK5, PARK11); one wheel at
                           # 0.33 often did not move it (park_cycle22): 0.36 (PARK23)
PARK_NUDGE_LONGER = (0.5, 0.03, 0.15)  # a nudge that turned less than 0.5 degrees: the next one 0.03 s longer, up to
                           # 0.15 s (park_cycle12: stuck at -7.6 degrees for 4 s of 0.05 s nudges, PARK17)
PARK_NUDGE_WAIT = 0.35     # seconds standing still before the angle is read again (camera lag about 0.15 s)
PARK_ALIGN_MAX = 5.0       # seconds the squaring up may take (3.0 ran out at 3-8 degrees off, PARK14)
PARK_MID_PER_DEG = 0.019   # the lot's middle x moves this much per degree of the lane edge's angle: the heading part,
                           # taken out before the offset is judged (-0.27 at -10.9 degrees, -0.11 at -2.7: both -0.06;
                           # park_cycle7_ccw, PARK14)
PARK_OFF = 0.12           # squared up, the lot's middle further than this from PARK_MID_X (about 4 cm): line up
                           # again (0.2 let the robot drive in up to 8 cm off; user: not clean enough, PARK11). The
                           # P's own target was taken inside the lot (-0.04); squared up in front it reads 0.05
                           # when centered, so park_cycle6 lined up twice too often and gave up (PARK12). Each
                           # line-up scatters it by about 0.05, so 0.08 went back and forth (park_cycle12, PARK17)
PARK_RETRIES = 2           # times the robot lines up again before it gives up (PARK7)
PARK_SHIFT_PER_X = 0.8     # seconds of driving along the lane per unit of the lot's offset: a shift moves it about
                           # 1.25 per second (park_cycle16_ccw: 0.345 s took -0.30 to +0.14; PARK8, PARK19)
PARK_SHIFT_MAX = 2.0       # seconds one shift may take
TURN_BACK_SPEED = 0.35     # wheel speed of the turns onto the lane (leaving, lining up again): at 0.28-0.33 the turn
                           # stalled after about 20 degrees (run park_cycle1, PARK7)
PARK_SPEED = 0.30          # driving into the lot, slowly (the robot does not move below about 0.27)
PARK_KA = 0.004            # driving in: steering per degree of the lane line's angle while it is in view, then
                           # straight on: steering on the lot's middle turned the robot about 4 degrees left (user:
                           # parked twisted to the left, park_cycle24; PARK24)
PARK_MID_X = 0.05          # the lot's middle x (park_mask.MID_ROW) with the robot squared up in front of the lot and
                           # centered (park_cycle2, which parked like the user's perfect pose; PARK12)
PARK_STOP_TOP = 0.51       # the lot tape's highest row (the top of the P) at which the robot stops: parked perfectly
                           # it is at 0.56; 0.52 stopped at 0.58, about 1 cm too far (park_cycle2; PARK3, PARK5, PARK8)
PARK_ENTER_MAX = 2.5       # seconds driving in may take
PARK_LOST = 0.5            # seconds without the lot's tape in view while driving in: stop

# Leaving the lot (PARK6): the run starts parked, backs out into the lane and turns the chosen way
PARK_INSIDE_ROW = 0.65     # standing in the lot, its tape reaches this row (parked perfectly: the P to 0.85, the corners
                           # 0.99; in dim light the corners are missed and the P alone reaches 0.71, PARK22)
LEAVE_SPEED = 0.30         # backwards, slowly
LEAVE_KA = 0.004           # backing out: steering per degree of the lane line's angle once it is in view (PARK23);
                           # steering on the lot tape or the P went wrong when pieces left the view (park_cycle22)
LEAVE_LINE_ROW = 0.95      # the lane line counts once its lowest tape is above this row (at the bottom edge the angle
                           # jumped between +38 and -53 degrees)
LEAVE_LINE_ANGLE = 45.0    # angles this steep or steeper are not the lane line
LEAVE_TURN_LIMIT = 0.06    # largest steering while backing out
LEAVE_LANE_ROW = 0.85      # backing out, the lane's near line (now ahead) up to this row: stop; the robot rolls on to
                           # about 0.12 less (0.70 ended at 0.62-0.63, 0.77 at 0.64-0.66; user both times: too far
                           # backwards; PARK11, PARK21, PARK24)
LEAVE_BACK_MAX = 4.0       # seconds backing out may take (2.0 from a straight pose; 3.0 was too short from a pose 22 degrees off, park_cycle4_ccw)
TURN_BACK_MIN = 0.6        # seconds of the line-up's turn back before the lane counts: 90 degrees at TURN_BACK_SPEED
                           # take about 0.75 s; 0.4 let it end at about 50 degrees (park_cycle15_ccw, PARK18)
LEAVE_TURN_MIN = 0.3       # leaving: seconds of the fast turn before the lane model counts (facing out it sees no lane)
LEAVE_X_DEG = 40.0         # leaving, squaring up to the lane: lane_x as degrees for the nudges (0.05 is 2 degrees);
                           # the fast turn stops at the first lane seen, the robot rolls on about 20 degrees, and
                           # stopping at the lane found went past it and lost it (park_cycle17, 19; PARK21)
LEAVE_ALIGN_X = 0.3        # |lane_x| (lane aligned) from which lane following takes over and steers on smoothly
                           # instead of nudges (PARK25)
LEAVE_SQUARE_MAX = 3.0     # seconds squaring along the lane may take; then lane following steers on (PARK23)
LEAVE_LANE_HINT = 0.15     # lane model value that ends the fast turn: it rolls on about 0.15 s past the stop; at 0.54
                           # it ended past the lane (park_cycle20, PARK22)
LEAVE_TURN_MAX = 3.0       # seconds the turn onto the lane may take
