"""Builds the figures of REPORT.md into report/images/.

Diagrams are drawn with matplotlib; the robot-view figures are camera frames from the data folder, arranged with
captions. Run on the robot host from the repository: python3 report/build_figures.py
"""

import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Rectangle, Arc
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'images')
FRAMES = '/home/jetbot/usb/images'
DPI = 200

INK = '#1B1E23'
MUTED = '#535962'
CARD = '#EFEEE9'
RULE = '#C6C4BC'
BLUE = '#1E5FA8'
RED = '#AF3B2A'
GREEN = '#2F6F5E'
ORANGE = '#C2703A'


def box(ax, x, y, w, h, title, lines=(), color=INK, fill=CARD, size=10):
    """Draws a rounded box with a bold title and smaller lines below it, centered at (x, y)"""
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle='round,pad=0.02',
                                facecolor=fill, edgecolor=color, linewidth=1.4))
    if lines:
        ax.text(x, y + h / 2 - 0.12, title, ha='center', va='top', fontsize=size, fontweight='bold', color=color)
        ax.text(x, y + h / 2 - 0.42, '\n'.join(lines), ha='center', va='top', fontsize=size - 2.5, color=MUTED,
                linespacing=1.4)
    else:
        ax.text(x, y, title, ha='center', va='center', fontsize=size, fontweight='bold', color=color)


def arrow(ax, start, end, text='', rad=0.0, color=INK, size=7, style='-|>', dashed=False, offset=(0, 0)):
    """Draws an arrow from start to end with an optional label at its middle"""
    ax.annotate('', xy=end, xytext=start,
                arrowprops=dict(arrowstyle=style, color=color, lw=1.2, shrinkA=2, shrinkB=2,
                                linestyle='--' if dashed else '-', connectionstyle='arc3,rad=%s' % rad))
    if text:
        mx = (start[0] + end[0]) / 2 + offset[0]
        my = (start[1] + end[1]) / 2 + offset[1]
        ax.text(mx, my, text, ha='center', va='center', fontsize=size, color=MUTED,
                bbox=dict(facecolor='white', edgecolor='none', pad=1.0))


def canvas(width, height):
    """Returns a figure and an axis in data units equal to inches, without frame"""
    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis('off')
    return fig, ax


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=DPI, facecolor='white')
    plt.close(fig)


def architecture():
    fig, ax = canvas(10, 3.6)
    y = 2.3
    box(ax, 0.8, y, 1.2, 0.8, 'Camera', ['IMX219, 224 x 224'])
    box(ax, 3.0, y, 2.4, 1.75, 'Perception', ['4 ResNet18 models (TensorRT):', 'lane, curve, obstacle, park',
                                            '', 'color masks:', 'blue tape, red cup band,', 'yellow lot tape'],
        color=BLUE)
    box(ax, 5.6, y, 2.0, 1.75, 'Decision', ['state machine', '9 states, fixed priority', 'one state per frame',
                                          'phases end on', 'camera marks'], color=GREEN)
    box(ax, 7.9, y, 1.9, 1.75, 'Control', ['PD steering +', 'curve feedforward', 'speed by curvature',
                                         'maneuver phases'], color=ORANGE)
    box(ax, 9.45, y, 0.9, 0.8, 'Motors', [])
    arrow(ax, (1.4, y), (1.8, y))
    arrow(ax, (4.2, y), (4.6, y), 'percept', offset=(0, 0.25))
    arrow(ax, (6.6, y), (6.95, y), 'state', offset=(0, 0.25))
    arrow(ax, (8.85, y), (9.0, y))
    ax.text(5.6, 3.38, 'drive.py: one loop per camera frame (about 20 Hz), battery guard, camera watchdog',
            ha='center', fontsize=8, color=MUTED)
    box(ax, 5.0, 0.6, 8.6, 0.75, 'Web cockpit', ['video with overlay of what the robot sees, state and phase, '
                                                 'values, stop reason, Start / Stop'], color=INK, size=9)
    for x in (3.0, 5.6, 7.9):
        arrow(ax, (x, y - 0.9), (x, 0.98), dashed=True, color=MUTED, style='->')
    save(fig, 'fig_architecture.png')


def approach():
    fig, ax = canvas(9, 3.4)
    steps = [
        (1.1, 2.3, 'Observe', ['watch the robot', 'on the track']),
        (3.4, 2.3, 'Explain', ['cockpit view,', 'logs, saved frames']),
        (5.7, 2.3, 'Change', ['one small change,', 'offline check on', 'logged runs']),
        (8.0, 2.3, 'Test', ['new run on', 'the track']),
    ]
    for x, y, title, lines in steps:
        box(ax, x, y, 1.8, 1.05, title, lines, color=BLUE, size=10)
    for a, b in ((1.1, 3.4), (3.4, 5.7), (5.7, 8.0)):
        arrow(ax, (a + 0.92, 2.3), (b - 0.92, 2.3))
    box(ax, 4.55, 0.55, 2.6, 0.7, 'Rate: keep or revert', [], color=GREEN, size=9)
    arrow(ax, (8.0, 1.75), (5.88, 0.55), rad=-0.2)
    arrow(ax, (3.22, 0.55), (1.1, 1.75), rad=-0.2)
    save(fig, 'fig_approach.png')


def state_machine():
    fig, ax = canvas(11.2, 5.8)  # room above the top row for the park-again arc
    pos = {
        'LEAVE_PARKING': (1.4, 4.9), 'STOP': (4.4, 4.9), 'PARKING': (7.7, 4.9), 'HALT': (10.1, 4.9),
        'ROAD_FOLLOWING': (4.4, 3.4), 'SLOW_DOWN': (7.7, 3.4),
        'LINE_RECOVERY': (1.4, 1.5), 'OBSTACLE_AVOIDANCE': (5.6, 1.5), 'ROAD_RECOVERY': (9.4, 1.5),
    }
    color = {'HALT': RED, 'ROAD_FOLLOWING': GREEN, 'SLOW_DOWN': GREEN}
    for name, (x, y) in pos.items():
        box(ax, x, y, 2.3 if len(name) > 13 else 1.9, 0.55, name, [], color=color.get(name, ORANGE), size=8)

    def edge(a, b, text='', offset=(0, 0), da=(0, 0), db=(0, 0), rad=0.0):
        (xa, ya), (xb, yb) = pos[a], pos[b]
        arrow(ax, (xa + da[0], ya + da[1]), (xb + db[0], yb + db[1]), text, rad=rad, offset=offset, size=6.5)

    edge('LEAVE_PARKING', 'ROAD_FOLLOWING', 'lane found', da=(0.5, -0.28), db=(-0.9, 0.28), offset=(-0.35, -0.1))
    edge('LEAVE_PARKING', 'PARKING', 'park again (squared up)', da=(0.4, 0.28), db=(-0.4, 0.28), rad=-0.12,
         offset=(0, 0.33))  # an arc over STOP
    edge('ROAD_FOLLOWING', 'STOP', 'cup close\n(stop mode)', da=(-0.3, 0.28), db=(-0.3, -0.28), offset=(-0.55, 0))
    edge('STOP', 'ROAD_FOLLOWING', 'cup gone', da=(0.3, -0.28), db=(0.3, 0.28), offset=(0.45, 0))
    edge('ROAD_FOLLOWING', 'SLOW_DOWN', 'sharp curve, cup ahead,\nlot seen (armed)', da=(1.15, 0.1),
         db=(-0.95, 0.1), offset=(0, 0.32))
    edge('SLOW_DOWN', 'ROAD_FOLLOWING', 'clear', da=(-0.95, -0.12), db=(1.15, -0.12), offset=(0, -0.2))
    edge('SLOW_DOWN', 'PARKING', 'armed, lot near', da=(0, 0.28), db=(0, -0.28), offset=(0.6, 0))
    edge('PARKING', 'HALT', 'parked', da=(0.95, 0), db=(-0.95, 0), offset=(0, 0.17))
    edge('ROAD_FOLLOWING', 'OBSTACLE_AVOIDANCE', 'cup close\nin the lane', da=(0.4, -0.28), db=(-0.5, 0.28),
         offset=(-0.15, 0))
    edge('OBSTACLE_AVOIDANCE', 'ROAD_RECOVERY', 'turned back\nonto the lane', da=(1.15, 0.1), db=(-0.95, 0.1),
         offset=(0, 0.3))
    edge('ROAD_RECOVERY', 'OBSTACLE_AVOIDANCE', 'cup again', da=(-0.95, -0.12), db=(1.15, -0.12),
         offset=(0, -0.2))
    edge('SLOW_DOWN', 'OBSTACLE_AVOIDANCE', 'cup close', da=(-0.5, -0.28), db=(0.7, 0.28), offset=(0.3, 0.25))
    edge('ROAD_RECOVERY', 'ROAD_FOLLOWING', 'lane centered', da=(-0.6, 0.28), db=(0.9, -0.28), offset=(0.35, 0.1))
    edge('ROAD_FOLLOWING', 'LINE_RECOVERY', 'lane lost 0.5 s', da=(-1.15, -0.1), db=(0.3, 0.28),
         offset=(-0.45, 0.1))
    edge('LINE_RECOVERY', 'ROAD_FOLLOWING', 'lane found', da=(0.8, 0.28), db=(-0.7, -0.28), offset=(0.4, -0.1))
    edge('OBSTACLE_AVOIDANCE', 'LINE_RECOVERY', 'phase time limit', da=(-1.15, 0.0), db=(0.95, 0.0),
         offset=(0, 0.13))
    ax.text(0.2, 0.45, 'Any state -> HALT: battery low, camera frozen, STOP button, or LINE_RECOVERY did not find '
                       'the lane.', fontsize=7, color=MUTED)
    ax.text(0.2, 0.15, 'Priority: HALT > avoidance and recoveries > STOP, PARKING, LEAVE_PARKING > SLOW_DOWN > '
                       'ROAD_FOLLOWING', fontsize=7, color=MUTED)
    save(fig, 'fig_state_machine.png')


def avoidance():
    """Top view of the swerve on a straight: schematic, not to scale"""
    fig, ax = canvas(10, 3.6)
    s = 0.045  # inches per cm
    x0, y0 = 2.2, 1.4  # lane middle, robot start
    half = 16 * s
    for dy in (-half, half):
        ax.add_patch(Rectangle((0.2, y0 + dy - 0.03), 9.6, 0.06, color=BLUE))
    cup_x = x0 + 40 * s
    ax.add_patch(Circle((cup_x, y0), 3.5 * s, facecolor='white', edgecolor=RED, lw=2.5))
    r = 25 * s
    # path: straight to the brake point, turn in place, arc of about 180 degrees, turn in, recovery
    xb = x0 + 12 * s
    ax.plot([0.4, xb], [y0, y0], color=INK, lw=1.6)
    ax.add_patch(Arc((xb + r, y0), 2 * r, 2 * r, theta1=0, theta2=180, color=INK, lw=1.6))
    ax.plot([xb + 2 * r, 9.6], [y0, y0], color=INK, lw=1.6, linestyle='--')
    marks = [
        (xb - 0.45, y0, '1', 'brake\ncup at 28 cm', (0.0, -0.5)),
        (xb + 0.03, y0 + 0.3, '2', 'turn out 90 deg in place\nuntil the cup leaves the image', (-1.3, 0.8)),
        (xb + r, y0 + r, '3', 'arc around the cup until the\nlane border is crossed', (0.0, 0.42)),
        (xb + 2 * r, y0, '4', 'turn in until\nthe lane is found', (0.9, -0.4)),
    ]
    for x, y, n, text, (dx, dy) in marks:
        ax.add_patch(Circle((x, y), 0.12, facecolor=ORANGE, edgecolor='none', zorder=3))
        ax.text(x, y, n, ha='center', va='center', fontsize=7, color='white', fontweight='bold', zorder=4)
        ax.text(x + dx, y + dy, text, ha='center', va='center', fontsize=7.5, color=INK)
    ax.text(7.0, y0 + 0.2, '5  ROAD_RECOVERY, then ROAD_FOLLOWING', fontsize=7.5, color=INK)
    ax.text(cup_x, y0 - 0.3, 'cup', ha='center', fontsize=7, color=RED)
    ax.text(0.2, 0.15, 'Top view of a swerve on a straight (schematic, not to scale). Each phase ends on a mark the '
                       'camera sees; a time limit only stops a phase whose mark never came.',
            fontsize=7, color=MUTED)
    save(fig, 'fig_avoidance.png')


def font(size):
    try:
        return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', size)
    except IOError:
        return ImageFont.load_default()


def frames_figure(name, rows, tile=300, caption_h=46):
    """Arranges camera frames in rows, each with a short caption under it"""
    cols = max(len(r) for r in rows)
    gap = 10
    img = Image.new('RGB', (cols * (tile + gap) + gap, len(rows) * (tile + caption_h + gap) + gap), 'white')
    draw = ImageDraw.Draw(img)
    for r, row in enumerate(rows):
        for c, (path, caption) in enumerate(row):
            frame = Image.open(os.path.join(FRAMES, path)).convert('RGB').resize((tile, tile), Image.BICUBIC)
            x = gap + c * (tile + gap)
            y = gap + r * (tile + caption_h + gap)
            img.paste(frame, (x, y))
            draw.text((x + 4, y + tile + 6), caption, fill=INK, font=font(17))
    img.save(os.path.join(OUT, name))


def robot_views():
    frames_figure('fig_robot_view.png', [[
        ('track_survey/view224.jpg', '(a) the lane'),
        ('obstacle_survey/cup_30cm_05-57-56.jpg', '(b) cup at 30 cm'),
        ('presentation/week5/m_raw.jpg', '(c) parking lot'),
        ('presentation/week5/m_mask.jpg', '(d) yellow mask of (c)'),
    ]])
    w5 = 'presentation/week5/'
    frames_figure('fig_parking.png', [
        [(w5 + 'p1_pass.jpg', 'P1 pass'), (w5 + 'p2_turn.jpg', 'P2 turn, align'),
         (w5 + 'p3_enter.jpg', 'P3 enter'), (w5 + 'p4_parked.jpg', 'P4 parked')],
        [(w5 + 'l1_back.jpg', 'L1 back out'), (w5 + 'l2_align.jpg', 'L2 align'),
         (w5 + 'l3_turn.jpg', 'L3 turn'), (w5 + 'l4_square.jpg', 'L4 square')],
    ])


if __name__ == '__main__':
    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    architecture()
    approach()
    state_machine()
    avoidance()
    robot_views()
    print('figures written to', OUT)
