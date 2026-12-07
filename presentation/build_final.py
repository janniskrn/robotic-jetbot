"""Build the final presentation as PowerPoint: presentation/final.pptx.

Look: the locked Tape theme (design/THEME.md), the same as the weekly HTML decks. Text and numbers come from
report/REPORT.md, figures from report/images/, photos from pictures-finals/. Speaking notes go into each
slide's notes field. The demo video is embedded when DEMO_VIDEO exists, otherwise its slide shows a placeholder.

Run on the host: python3 presentation/build_final.py   (needs python-pptx: pip3 install --user python-pptx)
"""
import io
import os
import re

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "report", "images")
PHOTO = os.path.join(ROOT, "pictures-finals")
OUT = os.path.join(ROOT, "presentation", "final.pptx")
# Not in git (STORAGE.md). Building somewhere else: DEMO_VIDEO=/path/to/demo.mp4 python3 presentation/build_final.py
DEMO_VIDEO = os.environ.get("DEMO_VIDEO", "/home/jetbot/usb/videos/final_demo.mp4")

# Tape tokens (design/THEME.md, with the 2026-11-02 amendment)
GROUND, RAISE, INK = "DEDCD5", "EFEEE9", "1B1E23"
MUTED, FAINT, RULE = "3C4047", "5A5F67", "C6C4BC"
ACCENT, ACCENT_INK = "1E5FA8", "184B84"
ALARM, OK, CAT1 = "7A2418", "2F6F5E", "9C5120"
OK_SOFT, ALARM_SOFT = "D2DCD5", "DCCDC7"  # the soft tints flattened onto the ground (PowerPoint fills have no alpha here)
DISPLAY = "Arial Narrow"  # Archivo Narrow cannot be embedded in a pptx; Arial Narrow ships with Office
MONO = "Consolas"

# The deck is laid out in the px grid of the weekly decks: 1280 x 720, 1 px = 9525 EMU, 1 px of type = 0.75 pt.
W, H = 1280, 720
PAD = 64
EMU_PER_PX = 9525


def px(v):
    return Emu(int(round(v * EMU_PER_PX)))


def rgb(hex_color):
    return RGBColor.from_string(hex_color)


# ---------- drawing helpers ----------

def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, px(x), px(y), px(w), px(h))
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(0.75)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = min(0.5, 8 / min(w, h))  # about 8 px corner radius
    return s


MARK = re.compile(r"(\*\*.+?\*\*|`.+?`)")


def add_runs(par, line, size, color, font, bold):
    """Write one line into a paragraph: **bold** in ink, `mono` in the mono font."""
    for part in MARK.split(line):
        if not part:
            continue
        r = par.add_run()
        f = r.font
        f.size, f.name, f.bold, f.color.rgb = Pt(size * 0.75), font, bold, rgb(color)
        if part.startswith("**"):
            r.text, f.bold, f.color.rgb = part[2:-2], True, rgb(INK)
        elif part.startswith("`"):
            r.text, f.name, f.size = part[1:-1], MONO, Pt(size * 0.75 * 0.88)
        else:
            r.text = part


def text(slide, x, y, w, h, lines, size=19, color=MUTED, font=DISPLAY, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, gap=0, spacing=None, caps=False):
    """A text box with no inset. lines: one string or a list of paragraphs."""
    box = slide.shapes.add_textbox(px(x), px(y), px(w), px(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(lines, str):
        lines = [lines]
    for i, line in enumerate(lines):
        par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        par.alignment = align
        par.line_spacing = 0.95 if size >= 40 else 1.12
        if i and gap:
            par.space_before = Pt(gap * 0.75)
        add_runs(par, line.upper() if caps else line, size, color, font, bold)
        if spacing:  # letter spacing, in hundredths of a point
            for r in par.runs:
                r.font._element.set("spc", str(spacing))
    return box


def on_ground(path):
    """A report figure with its white background repainted in the slide's ground color, as PNG bytes."""
    im = Image.open(path).convert("RGB")
    ground = tuple(int(GROUND[i:i + 2], 16) for i in (0, 2, 4))
    im.putdata([ground if min(p) > 246 else p for p in im.getdata()])
    buf = io.BytesIO()
    im.save(buf, "PNG")
    buf.seek(0)
    return buf


def picture(slide, path, x, y, w=None, h=None, border=False, max_px=1800):
    """Place an image scaled to width w or height h; big photos are shrunk before they go in the file.
    Figures from report/images/ are put on the ground color."""
    im = Image.open(path)
    iw, ih = im.size
    if path.startswith(FIG):
        path = on_ground(path)
    if w is None:
        w = h * iw / ih
    if h is None:
        h = w * ih / iw
    elif iw > max_px:
        im = im.convert("RGB").resize((max_px, int(ih * max_px / iw)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        buf.seek(0)
        path = buf
    pic = slide.shapes.add_picture(path, px(x), px(y), px(w), px(h))
    if border:
        pic.line.color.rgb = rgb(RULE)
        pic.line.width = Pt(0.75)
    return pic, w, h


def table(slide, x, y, col_w, rows, size=15, row_h=30, header=True, first_col_ink=True):
    """A plain table: mono header in faint caps, rows alternating card and ground, no grid lines."""
    nrows, ncols = len(rows), len(col_w)
    gf = slide.shapes.add_table(nrows, ncols, px(x), px(y), px(sum(col_w)), px(row_h * nrows))
    tbl = gf.table
    tbl._tbl.tblPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}tableStyleId").text = \
        "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"  # "No Style, No Grid"
    tbl.first_row = tbl.horz_banding = False
    for c, cw in enumerate(col_w):
        tbl.columns[c].width = px(cw)
    for r, row in enumerate(rows):
        tbl.rows[r].height = px(row_h)
        is_head = header and r == 0
        for c, value in enumerate(row):
            cell = tbl.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(GROUND if is_head or r % 2 == 0 else RAISE)
            cell.margin_left, cell.margin_right = px(8), px(8)
            cell.margin_top = cell.margin_bottom = px(3)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            par = tf.paragraphs[0]
            if is_head:
                add_runs(par, value.upper(), size * 0.8, FAINT, MONO, True)
            else:
                color = INK if (c == 0 and first_col_ink) else MUTED
                add_runs(par, value, size, color, DISPLAY, c == 0 and first_col_ink)
    return gf


def chain(slide, x, y, w, h, saw, cause, fix, size=15.5, labels=("We saw", "Cause", "Fix")):
    """One failure as three boxes: what we saw, why, what we changed (the .chain of the weekly decks)."""
    gap = 10
    bw = (w - 2 * gap) / 3
    fills = (RAISE, RAISE, OK_SOFT)
    label_colors = (ALARM, FAINT, OK)
    for i, body in enumerate((saw, cause, fix)):
        bx = x + i * (bw + gap)
        rect(slide, bx, y, bw, h, fills[i], RULE)
        text(slide, bx + 12, y + 9, bw - 24, 16, labels[i], size=11.5, color=label_colors[i], font=MONO,
             bold=True, caps=True, spacing=100)
        text(slide, bx + 12, y + 29, bw - 24, h - 36, body, size=size, color=MUTED)


def frame(prs, n, eyebrow, headline, lead=None, notes=""):
    """A new slide on the ground with the eyebrow, headline, optional lead, the lane at its foot and the page number."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = rgb(GROUND)
    # the lane: two blue tape lines along the foot of the slide, nothing else decorative
    rect(s, 0, H - 10, W * 0.38, 10, ACCENT)
    rect(s, W * 0.62, H - 10, W * 0.38, 10, ACCENT)
    text(s, W - PAD - 100, H - 36, 100, 16, "%02d" % n, size=12, color=FAINT, font=MONO, align=PP_ALIGN.RIGHT)
    if eyebrow:
        text(s, PAD, 40, 900, 18, eyebrow, size=13, color=ACCENT_INK, font=MONO, bold=True, caps=True, spacing=200)
    if headline:
        text(s, PAD, 64, W - 2 * PAD, 46, headline, size=38, color=INK, bold=True)
    if lead:
        text(s, PAD, 114, W - 2 * PAD, 28, lead, size=19, color=MUTED)
    s.notes_slide.notes_text_frame.text = notes.strip()
    return s


def caption(slide, x, y, w, words):
    text(slide, x, y, w, 18, words, size=12.5, color=FAINT, font=MONO)


# ---------- the slides ----------

def s01_cover(prs):
    s = frame(prs, 1, "Robotics · JCFS · Prof. Ryu KiL Hyen · Final presentation · 7 December 2026", None, notes="""
Good morning. We are Niklas and Aleksandr, and this is our JetBot project.
In one sentence: we turned a JetBot into a small autonomous vehicle that follows a taped lane, drives around cups
and parks in a lot, and every decision on the way is made by our own program.
We go in four parts: what the robot has to do, how the program is built, how we built each behavior and what went
wrong on the way, and the results with the demo video.""")
    text(s, PAD, 112, 580, 140, ["JetBot mini", "autonomous vehicle"], size=60, color=INK, bold=True)
    text(s, PAD, 280, 540, 110, "A JetBot that follows a taped lane, drives around cups and parks in a lot. "
         "Every decision is made by our own program, and every move is measured by its camera.", size=21)
    text(s, PAD, 420, 540, 26, "**Niklas Jannis Korn  ·  Aleksandr Avdeev**", size=21, color=INK)
    picture(s, os.path.join(PHOTO, "track.jpg"), 680, 96, w=536, border=True)
    caption(s, 680, 504, 536, "Our course: an oval of blue tape, three cups, the yellow lot")
    rect(s, PAD, 548, W - 2 * PAD, 1, RULE)
    agenda = [("01", "Objectives", "the course and the four tasks"),
              ("02", "System design", "three layers, one loop, the cockpit"),
              ("03", "Implementation", "each behavior, and what failed first"),
              ("04", "Results and demo", "the numbers and the video")]
    cw = (W - 2 * PAD - 3 * 22) / 4
    for i, (n, t, d) in enumerate(agenda):
        x = PAD + i * (cw + 22)
        text(s, x, 566, cw, 16, n, size=13, color=ACCENT_INK, font=MONO, bold=True)
        text(s, x, 586, cw, 26, t, size=21, color=INK, bold=True)
        text(s, x, 614, cw, 40, d, size=15.5)


def s02_objectives(prs):
    s = frame(prs, 2, "01 · Objectives", "What the robot has to do",
              "A taped course with a straight, a gentle curve, a second straight and a sharp curve.", notes="""
This is our course: two parallel blue tape lines on the light floor. The obstacles are white paper cups with a red
tape band, and beside one straight there is a parking lot in yellow tape with a P at its far end.
From the project guide we worked on four tasks: adaptive road following, collision avoidance, parking, and the
state machine that puts everything into one program. All four run on the track.
Traffic signs, intersections and adaptive cruise control are not part of this version.""")
    picture(s, os.path.join(PHOTO, "track.jpg"), PAD, 160, w=560, border=True)
    caption(s, PAD, 586, 560, "Blue tape lane, cups with a red band, yellow lot with a P")
    tasks = [("Task 1", "Adaptive road following", "Stable steering with our own control layer; faster on the "
              "straights, slower in the sharp curve"),
             ("Task 2", "Collision avoidance", "Around a cup and back into the lane, without manual help"),
             ("Task 5", "Parking", "Park in the lot and drive out again, in both driving directions, with a retry"),
             ("Task 6", "State machine", "One program, nine explicit states, each with entry, action, exit "
              "and priority")]
    x, y = 664, 160
    for k, t, d in tasks:
        rect(s, x, y, 552, 86, RAISE, RULE)
        text(s, x + 16, y + 12, 80, 16, k, size=12.5, color=ACCENT_INK, font=MONO, bold=True, caps=True)
        text(s, x + 16, y + 32, 380, 24, t, size=21, color=INK, bold=True)
        rect(s, x + 432, y + 12, 104, 22, OK, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(s, x + 432, y + 14, 104, 18, "runs on track", size=11.5, color="FFFFFF", font=MONO, bold=True,
             align=PP_ALIGN.CENTER)
        text(s, x + 16, y + 58, 520, 24, d, size=15)
        y += 98
    text(s, x, y + 6, 552, 44, "Not in this version: traffic signs, intersections and adaptive cruise control "
         "(Tasks 3, 4 and 7).", size=15.5, color=FAINT)


def s03_hardware(prs):
    s = frame(prs, 3, "02 · System design", "Hardware and software",
              "Everything runs in the stock JetBot container on the robot. We installed no extra packages.", notes="""
The robot is the Waveshare JetBot with a Jetson Nano. It has a wide-angle camera and no wheel encoders, so it cannot
measure how far it drove or turned. That shaped a lot of our design, as you will see.
Software is the stock JetBot image and container. From NVIDIA's example notebooks we reused only the camera access
and the training code. Steering, speed, avoidance, recovery, parking and the state machine we wrote ourselves.""")
    picture(s, os.path.join(PHOTO, "jetbot.jpg"), PAD, 164, w=440, border=True)
    caption(s, PAD, 500, 440, "Waveshare JetBot, Jetson Nano, IMX219-160 camera")
    text(s, PAD, 530, 440, 120, ["**Reused** from the NVIDIA notebooks: camera access, training code.",
                                 "**Our own:** steering, speed, avoidance, recovery, parking, state machine."],
         size=16, gap=6)
    x = 548
    table(s, x, 164, [130, 538], [
        ["Hardware", ""],
        ["Robot", "Waveshare JetBot, Jetson Nano 4 GB; motor driver and INA219 battery monitor on I2C"],
        ["Encoders", "none: the camera is the only motion sensor"],
        ["Camera", "IMX219-160 wide angle on CSI, fixed mount, frames at 224 x 224"],
        ["Battery", "3S lithium-ion (3 x 18650); drive only from 11.4 V at rest"],
        ["Network", "laptop and robot on the same Wi-Fi; cockpit on port 8080"],
    ], size=15, row_h=34)
    table(s, x, 390, [180, 488], [
        ["Software", "Version"],
        ["JetBot SD card image", "0.4.3 for JetPack 4.5 (L4T 32.5.0)"],
        ["Container", "`jetbot/jetbot:jupyter-0.4.3-32.5.0`, Python 3.6"],
        ["PyTorch / torchvision", "1.7.0 / 0.8.0"],
        ["TensorRT, torch2trt", "7.1"],
        ["OpenCV, NumPy", "4.1.1, 1.19.4"],
    ], size=15, row_h=34)


def s04_architecture(prs):
    s = frame(prs, 4, "02 · System design", "Three layers, one loop",
              "Each layer has one job. Only the control loop writes to the motors.", notes="""
The program has three layers. Perception turns a camera frame into numbers: where the lane is, how sharp the curve
ahead is, whether a cup or the lot is in view and where exactly. Decision is the state machine: it reads these
numbers and picks one state per frame. Control turns the state into two wheel speeds.
The loop in drive.py runs these three once per frame, about 20 times a second, and stops the motors when the battery
is low or the camera freezes.
Inside perception we follow one rule: the models recognize, the color masks measure. A network says what is in the
image, a simple mask on the tape or the cup band says where, with exact pixel geometry.""")
    picture(s, os.path.join(FIG, "fig_architecture.png"), 115, 156, w=1050)
    cols = [("Perception", "`perception.py`", "turns a frame into numbers: lane center, curve class, cup and lot "
             "position"),
            ("Decision", "`decision.py`", "the state machine: picks one state per frame from these numbers"),
            ("Control", "`control.py`", "turns the state into two wheel speeds"),
            ("The loop", "`drive.py`", "one pass per frame at about 20 Hz; battery guard, camera watchdog")]
    cw = (W - 2 * PAD - 3 * 20) / 4
    for i, (t, f, d) in enumerate(cols):
        x = PAD + i * (cw + 20)
        rect(s, x, 540, cw, 1, RULE)
        text(s, x, 548, cw, 24, "**%s**  %s" % (t, f), size=18, color=INK)
        text(s, x, 574, cw, 50, d, size=15.5)
    rect(s, PAD, 630, W - 2 * PAD, 34, RAISE, RULE)
    text(s, PAD + 16, 636, W - 2 * PAD - 32, 24, "**The rule inside perception:** the models recognize what is "
         "there, the color masks measure where it is.",
         size=16.5)


def s05_approach(prs):
    s = frame(prs, 5, "03 · Implementation process", "The cockpit showed us why",
              "From outside you see that the robot does something wrong, almost never why.", notes="""
We had no fixed design at the start. Almost every change went through the same cycle: observe on the track, explain
the cause, make one small change, test it, and keep it or revert it. Before a change went to the track, an offline
check replayed logged runs through the decision and control code; at the end that was 173 checks.
For a long time the explain step was the hard one. That changed when we built the web cockpit: the robot's view, its
detections and its state on one screen. From then on most of our improvements came out of the cockpit.
An example: sometimes the robot did not come back to its lane after a cup and drove off diagonally. On the track it
looked random. In the cockpit we saw that it took the tape on the other side of the floor for its own lane. So now
the arc around the cup must turn back about 90 degrees before any line may end it.""")
    picture(s, os.path.join(FIG, "fig_approach.png"), PAD, 160, w=540)
    text(s, PAD, 376, 540, 90, ["Every change went once around this cycle: **one small change at a time**.",
                                "Before the track, **173 offline checks** replayed logged runs and frames through "
                                "decision and control."], size=16.5, gap=8)
    picture(s, os.path.join(PHOTO, "cockpit-cup.png"), 636, 156, w=580, border=True)
    caption(s, 636, 482, 580, "The cockpit during a swerve: robot view, overlay, state, values")
    chain(s, PAD, 516, W - 2 * PAD, 118,
          "After a cup the robot sometimes did not return to its lane and drove off diagonally. On the track this "
          "looked random.",
          "In the cockpit: it took the tape line on the other side of the floor for its own lane and turned to it.",
          "While the robot still curves away, any line ahead belongs elsewhere: the arc must turn back about 90 "
          "degrees before a line may end it.", labels=("We saw", "The cockpit showed", "Fix"))


def s06_perception(prs):
    s = frame(prs, 6, "03 · Implementation · perception", "Four models recognize",
              "ResNet18 networks trained on our own recordings, run as TensorRT engines on every frame.", notes="""
Four ResNet18 networks: lane, curve, obstacle and park. The park model runs only when yellow tape is in view.
We did not label a single frame by hand. The labels come from the color masks: the blue mask gives lane center and
curvature, the red mask the cup band, the yellow mask the lot. We checked the masks by eye on review sheets.
For validation we held out whole recording sessions, never random single frames. Neighboring frames look almost the
same, so a random split would test the model on frames it has already seen.
On the robot each model runs in TensorRT. For the lane model that took 66 ms per frame down to 10.6 ms.""")
    table(s, PAD, 160, [110, 330, 360], [
        ["Model", "Output", "Result on held-out recordings"],
        ["lane", "lane visible; lane center `lane_x` (-1 to 1)", "visible correct in 99.6 %; mean error 0.022"],
        ["curve", "straight, gentle or sharp, left or right", "88.8 %; 1 of 188 curve frames wrong way"],
        ["obstacle", "cup visible; row and x of the cup", "96-99 % found up to 50 cm; 0.4 % false alarms"],
        ["park", "lot visible; row and x of the lot", "0 false lots; 83 of 86 lot frames found"],
    ], size=15.5, row_h=40)
    picture(s, os.path.join(FIG, "fig_robot_view.png"), PAD, 384, w=800)
    caption(s, PAD, 622, 800, "The robot's view: (a) the lane, (b) a cup, (c) the lot, (d) the yellow mask of (c)")
    facts = [("0", "frames labeled by hand: the color masks wrote the labels"),
             ("whole sessions", "held out for validation, never random frames (no leakage)"),
             ("66 to 10.6 ms", "lane model per frame, PyTorch to TensorRT, same outputs")]
    y = 162
    for n, l in facts:
        rect(s, 912, y, 304, 1, RULE)
        text(s, 912, y + 12, 304, 40, n, size=32, color=INK, bold=True)
        text(s, 912, y + 54, 304, 50, l, size=13, color=FAINT, font=MONO)
        y += 140


def s07_road(prs):
    s = frame(prs, 7, "03 · Implementation · Task 1", "Road following: PD, speed by curve",
              "The robot steers toward the lane center at a fixed lookahead row.", notes="""
Steering is a PD controller. P steers toward the lane center, D damps the swing. With gain scheduling the gains get
smaller at higher speed, because the same correction moves the robot further before the next frame arrives.
In a curve the robot needs a constant turn, so the curve model gives a feedforward into the curve. The curve
probabilities also blend the speed: 0.40 on the straight, 0.35 gentle, 0.31 sharp.
It took four attempts. Full PID with smoothing swung with growing amplitude; the mask showed the lane model was
right, the cause was the delay we added, so we went back to plain PD. Then the feedforward direction came from the
sign of lane_x, which flips near zero in the sharp curve, so we retrained the curve model with five classes. Then
a wobble after curves: the D term peaked at twice the P term, and a cap of 0.04 halved the worst swing.
Last, a swing on the straight between the sharp curves. We measured how late the robot sees its own steering: the
image starts to turn 147 milliseconds after a command and is halfway after 252. The D term fed that old steering
back, so we halved KD and let P and D act on the lane position predicted from the commands already sent. The largest
swing went from 0.43 to 0.33; the overall wobble stayed about the same.""")
    code = ["ahead    = lane_x - 9.0 * sum(steering * dt, last 6)",
            "steering = schedule * (KP * ahead",
            "           + clamp(KD * d(ahead)/dt, -0.04, 0.04))",
            "           + feedforward",
            "schedule = 0.32 / max(speed, 0.32)",
            "speed    = min(curve speed, steering speed)"]
    rect(s, PAD, 160, 600, 156, RAISE, RULE)
    text(s, PAD + 18, 172, 570, 140, code, size=16, color=INK, font=MONO)
    pts = ["**P** (KP 0.15) steers toward the center; **D** (KD 0.03) damps the swing.",
           "**Prediction:** the camera shows steering about 0.3 s late, so P and D act on `ahead`.",
           "**Feedforward:** a base turn into the curve, weighted by gentle and sharp, direction from the "
           "curve model.",
           "**Speed by curvature:** 0.40 straight, 0.35 gentle, 0.31 sharp; slow while steering hard."]
    text(s, 696, 160, 520, 180, pts, size=16.5, gap=8)
    y = 330
    text(s, PAD, y, 600, 20, "What failed first", size=12.5, color=FAINT, font=MONO, bold=True, caps=True, spacing=150)
    chain(s, PAD, y + 24, W - 2 * PAD, 72, "PID with a filter on the lane position: the robot swung wider and wider.",
          "Not the model (the mask agreed on the same frames): smoothing and the I term added delay.",
          "Back to plain PD.", size=14)
    chain(s, PAD, y + 102, W - 2 * PAD, 72, "In the sharp curve the feedforward sometimes steered the wrong way.",
          "Direction came from the sign of `lane_x`, which flips near zero there.",
          "Curve model retrained with 5 classes: the direction comes from perception.", size=14)
    chain(s, PAD, y + 180, W - 2 * PAD, 72, "A wobble when leaving a curve or a maneuver.",
          "The D term made short peaks up to 0.11, about twice the P term.",
          "D capped at 0.04: worst swing after a maneuver **0.57 to 0.29**.", size=14)
    chain(s, PAD, y + 258, W - 2 * PAD, 72, "A swing on the straight between the sharp curves.",
          "The robot sees its steering about 0.3 s late (measured 147 / 252 ms): D fed the old steering back.",
          "KD 0.06 to 0.03, P and D on the predicted `lane_x`: largest swing **0.43 to 0.33**.", size=14)


def s08_avoidance(prs):
    s = frame(prs, 8, "03 · Implementation · Task 2", "Avoidance: every phase ends on a mark",
              "Without encoders the robot cannot count its turns, so the camera decides when a phase is over.",
              notes="""
The obstacle model decides whether a cup is there. The distance comes from the size of the red band: 405 divided by
the square root of the band area. The robot calibrated that constant itself: it started at a cup, backed away in
short pulses and saved a frame at every stop, 139 stops at 5 places.
At first the model also gave the distance. With people standing behind the cup it was off by up to 28 rows, the
maneuver started half a meter early and four maneuvers failed. Since then the model recognizes and the mask measures.
The maneuver: brake at 28 cm, turn out until the cup leaves the image, arc until the lane border is crossed, turn in
until the lane is found, then ROAD_RECOVERY back to the center. Timed moves did not work: the turn rate varied by
25 percent. In a curve the robot passes on the inside, and where it turns back in depends on the crossing angle.""")
    picture(s, os.path.join(FIG, "fig_avoidance.png"), PAD, 150, w=760)
    rect(s, 860, 160, 356, 112, RAISE, RULE)
    text(s, 876, 170, 330, 16, "Distance from the band", size=12, color=FAINT, font=MONO, bold=True, caps=True,
         spacing=100)
    text(s, 876, 194, 330, 28, "distance_cm = 405 / √area", size=20, color=INK, font=MONO, bold=True)
    text(s, 876, 228, 330, 40, "405 calibrated by the robot itself: 139 stops at 5 places", size=14.5)
    text(s, 860, 290, 356, 130, ["**In a curve** it always passes on the inside.",
                                 "**Turn in** earlier after a steep crossing, later after a flat one."],
         size=16, gap=6)
    y = 432
    chain(s, PAD, y, W - 2 * PAD, 74, "With people behind the cup, the maneuver started half a meter early: "
          "4 failed.", "The model's distance was off by up to 28 rows: it had learned the background too.",
          "The model only recognizes the cup; the band's size measures it.", size=15)
    chain(s, PAD, y + 82, W - 2 * PAD, 74, "Timed turns: once about 130 degrees instead of the planned angle.",
          "At slow turn speeds the turn rate varied by about 25 %.",
          "Each phase ends on a camera mark (cup leaves the image, border crossed).", size=15)
    chain(s, PAD, y + 164, W - 2 * PAD, 74, "Too far out after some swerves on the straight, too short after others.",
          "The logs: it depends on the angle at which the lane border was crossed.",
          "Turn-in point set by the crossing angle.", size=15)


def s09_recovery(prs):
    s = frame(prs, 9, "03 · Implementation · recovery", "When the lane is lost",
              "LINE_RECOVERY searches in three stages, from quick to thorough.", notes="""
If the lane is lost anyway, for half a second or because a phase ran into its time limit, LINE_RECOVERY takes over.
It first undoes the last one and a half seconds of wheel commands, which usually brings the lane back. If not, it
sweeps about 100 degrees to each side, and at last it makes a full turn in small steps.
Before it accepts a lane, situation.py reads the whole floor area of the image and checks that the robot is really
inside a lane and not only looking at a line far away. If nothing is found, the robot stops instead of guessing.
On the right you see the cockpit back in road following: both lane lines found, and the state machine with the
current state lit.""")
    stages = [("1", "Undo", "replay the last 1.5 s of wheel commands backwards"),
              ("2", "Sweep", "about 100 degrees to each side"),
              ("3", "Full turn", "in small steps, looking after each")]
    y = 164
    for n, t, d in stages:
        rect(s, PAD, y, 520, 86, RAISE, RULE)
        text(s, PAD + 18, y + 14, 50, 56, n, size=44, color=ACCENT, bold=True)
        text(s, PAD + 80, y + 16, 420, 26, t, size=22, color=INK, bold=True)
        text(s, PAD + 80, y + 46, 420, 30, d, size=16.5)
        y += 98
    text(s, PAD, 466, 520, 170, ["**Before it accepts a lane,** `situation.py` reads the whole floor area: is "
                                 "the robot inside a lane, or only looking at a line far away?",
                                 "**Not found:** the robot stops (HALT) with the reason in the cockpit. It never "
                                 "keeps driving on a guess."], size=16.5, gap=10)
    picture(s, os.path.join(PHOTO, "cockpit straight.png"), 636, 164, w=580, border=True)
    caption(s, 636, 490, 580, "Back in ROAD_FOLLOWING: both lane lines found, current state lit in the diagram")


def s10_parking(prs):
    s = frame(prs, 10, "03 · Implementation · Task 5", "Parking: find the lot, park, leave",
              "A yellow mask finds the tape, the park model decides that it really is the lot.", notes="""
To find the lot, a yellow mask looks for tape that is brighter and more yellow than the floor around it. A fixed
color threshold took sunlit floor and wooden chair legs for tape, so the park model now decides whether the shape is
the lot, and the mask gives its exact position. Parking is armed with a button in the cockpit.
These are the robot's own frames. Parking: pass beside the lot, brake, turn in one move, a small adjustment if the
lane line is more than 5 degrees off square. Then it stands still and measures how far it is off the lot's center
line; if more than 0.06, it turns 30 degrees away and backs up sideways, at most twice. It drives in steering on the
lot's middle, and stops when the P reaches a fixed row. We took that row from a frame where we had placed the robot
by hand in the perfect position.
Leaving: back out steered on the lane line, square up, turn onto the lane, and lane following takes over. Park
again is the retry: from the lot it backs out, squares up and parks again.
Our first version had a long correction routine after the turn; one steady turn plus a small adjustment was better.
After that the robot was inside the lot but often too far left or right, up to 0.5 off the center line. With the
measurement and the sideways correction, three of three test parks ended within 0.06, about 1 cm short.""")
    picture(s, os.path.join(FIG, "fig_parking.png"), PAD, 156, w=640)
    caption(s, PAD, 530, 640, "The robot's frames: parking P1-P4, leaving L1-L4; dashed line = target row")
    picture(s, os.path.join(PHOTO, "parked.jpg"), 736, 156, w=480, border=True)
    caption(s, 736, 520, 480, "Parked: inside the lines, the P ahead")
    text(s, PAD, 556, 580, 110, ["**Park:** pass, brake, one turn, square up, center on the lot (slide sideways if "
                                 "> 0.06 off), enter steering on its middle, stop when the P reaches its row.",
                                 "**Leave:** back out on the lane line, square up, turn onto the lane.",
                                 "**Park again** (retry): back out, square up, park again."],
         size=15.5, gap=5)
    rect(s, 664, 556, 552, 96, OK_SOFT, RULE)
    text(s, 680, 564, 520, 16, "Centered in the lot", size=11.5, color=OK, font=MONO, bold=True, caps=True,
         spacing=100)
    text(s, 680, 584, 524, 64, "Parks stood up to 0.5 off the lot's center line. Now the robot measures the offset "
         "and slides sideways first: **3 of 3** test parks within 0.06.", size=15.5)


def s11_state_machine(prs):
    s = frame(prs, 11, "03 · Implementation · Task 6", "One program, nine states",
              "In every frame only the handler of the current state runs. Higher priority wins.", notes="""
All behaviors run in one program with nine states. Each state has an entry condition, an action, an exit condition
and a priority. HALT always wins: low battery, frozen camera, the STOP button, lane not found, or parked.
Then the maneuvers and recoveries, then stop, parking and leaving, then slow down, and road following last.
The longer states are sequences of phases. Each phase ends on a camera mark and has a time limit; if the mark never
comes, the robot searches for the lane or stops, so it never keeps driving on a guess.
LEAVE_PARKING can also hand over to PARKING: that is park again, the retry, which starts at the centering step.
The full table and this diagram are in STATE_MACHINE.md, which we kept in step with decision.py.""")
    picture(s, os.path.join(FIG, "fig_state_machine.png"), PAD - 10, 150, w=780)
    table(s, 852, 160, [44, 320], [
        ["#", "States by priority"],
        ["1", "HALT"],
        ["2", "OBSTACLE_AVOIDANCE, ROAD_RECOVERY, LINE_RECOVERY"],
        ["3", "STOP, PARKING, LEAVE_PARKING"],
        ["4", "SLOW_DOWN"],
        ["5", "ROAD_FOLLOWING"],
    ], size=15, row_h=40)
    text(s, 852, 420, 364, 220, ["**Phases** inside the long states, each ending on a camera mark.",
                                 "**Time limit** on every phase: no mark means search or stop.",
                                 "`STATE_MACHINE.md` is kept in step with `decision.py`."], size=16, gap=10)


def s12_safety(prs):
    s = frame(prs, 12, "03 · Implementation · safety", "Two incidents, four guards",
              "Both rules came from something that went wrong on the track early in the project.", notes="""
Two incidents shaped our safety rules. In the first, the robot drove 47 seconds on a frozen camera image into a
chair, because a training job used up the memory. Since then a camera watchdog stops the motors after half a second
without a new frame, and nothing heavy runs while the robot drives.
In the second, the Jetson lost power after about four minutes of driving, because the battery sagged under load.
Now a battery guard refuses to start below 11.4 volts and stops below 10.8 under load.
Every program that moves the motors stops them on Ctrl-C and on any error, and the STOP button in the cockpit, or
Space or Escape, stops the robot at once.""")
    chain(s, PAD, 164, W - 2 * PAD, 130, "The robot drove **47 s** on a frozen camera image into a chair.",
          "A training job used up the memory while it drove: the camera froze.",
          "**Camera watchdog:** motors off after 0.5 s without a new frame. Nothing heavy while driving.", size=17)
    chain(s, PAD, 310, W - 2 * PAD, 130, "The Jetson lost power after about **4 minutes** of driving and turning.",
          "The battery voltage sagged under the motor load.",
          "**Battery guard:** no start below 11.4 V at rest, stop below 10.8 V under load.", size=17)
    guards = [("Camera watchdog", "0.5 s without a frame"), ("Battery guard", "11.4 V start, 10.8 V stop"),
              ("Ctrl-C and errors", "motors stopped in `finally`"), ("STOP button", "or Space / Esc in the cockpit")]
    cw = (W - 2 * PAD - 3 * 20) / 4
    for i, (t, d) in enumerate(guards):
        x = PAD + i * (cw + 20)
        rect(s, x, 492, cw, 1, RULE)
        text(s, x, 506, cw, 28, t, size=24, color=INK, bold=True)
        text(s, x, 540, cw, 40, d, size=17)


def s13_results(prs):
    s = frame(prs, 13, "04 · Results", "What the runs measured",
              "60-second runs for road following, three full runs with three cups for avoidance, three test parks.", notes="""
Road following: PD steering plus the curve feedforward, with the speed set by the curve class. These runs were
made with an earlier version of it, before the cap on the D term, the lower KD and the prediction, and we did not
repeat them with the final version. It drove the full minute in both directions, counterclockwise and clockwise,
and it was faster on average than a constant speed because it speeds up on the straights. If you ask what it is compared to:
the stock approach, plain P steering at a constant speed, lost the lane after about 20 seconds, and our PD steering
without the curve model lost it in the sharp counterclockwise curve after 11 seconds. We do not use either of them.
Avoidance: the first version, distance from the model and phases ended on the tape, came back 5 of 9 times. With the
distance from the band and phases on the cup, 14 of 18. The final version, with the turn-in point from the crossing
angle: three runs with three cups, both directions, 21 of 21. That is 7 swerves per run, all back on the lane.
Parking: three test parks with the final version, clockwise, counterclockwise and park again. All three parked
inside the lines, within 0.06 of the lot's center line; before the centering, parks were up to 0.5 off.""")
    text(s, PAD, 160, 700, 18, "Task 1 · road following", size=12.5, color=FAINT, font=MONO, bold=True, caps=True,
         spacing=150)
    table(s, PAD, 186, [180, 60, 230, 100, 90], [
        ["Run", "Dir", "Driven", "Wobble", "Speed"],
        ["adaptive", "ccw", "**60 s, time up**", "0.088", "**0.37**"],
        ["adaptive", "cw", "**60 s, time up**", "0.099", "**0.37**"],
    ], size=16.5, row_h=46)
    text(s, PAD, 346, 700, 18, "The speed the curve class sets", size=12.5, color=FAINT, font=MONO, bold=True,
         caps=True, spacing=150)
    speeds = [("straight", "0.40"), ("gentle curve", "0.35"), ("sharp curve", "0.31")]
    for i, (what, value) in enumerate(speeds):
        x = PAD + i * 220
        text(s, x, 376, 200, 34, value, size=28, color=INK, bold=True)
        text(s, x, 414, 200, 24, what, size=16.5)
    caption(s, PAD, 468, 660, "Wobble = std of lane_x; adaptive = PD + curve feedforward + speed by curve")
    caption(s, PAD, 486, 660, "Measured with an earlier version: before the D cap, KD 0.03 and the prediction")
    x = 780
    text(s, x, 160, 436, 18, "Task 2 · back on the lane", size=12.5, color=FAINT, font=MONO, bold=True, caps=True,
         spacing=150)
    bars = [("distance from model, phases on tape", 5, 9, CAT1), ("distance from band, phases on cup", 14, 18, "4C7A8C"),
            ("final: turn-in by crossing angle", 21, 21, OK)]
    y = 192
    for label, a, b, color in bars:
        text(s, x, y, 436, 20, label, size=16.5)
        rect(s, x, y + 28, 340, 28, RULE)
        rect(s, x, y + 28, 340 * a / b, 28, color)
        text(s, x + 352, y + 28, 90, 26, "%d / %d" % (a, b), size=19, color=INK, font=MONO, bold=True)
        y += 92
    text(s, x, y + 2, 436, 40, "Final: three runs, three cups, both directions, 7 swerves per run.", size=15,
         color=FAINT)
    rect(s, PAD, 510, W - 2 * PAD, 1, RULE)
    cw = (W - 2 * PAD - 20) / 2
    text(s, PAD, 524, cw, 24, "Task 5 · parking", size=12.5, color=FAINT, font=MONO, bold=True, caps=True, spacing=150)
    text(s, PAD, 550, cw, 80, "**3 of 3** test parks inside the lines, both directions and park again: within "
         "**0.06** of the lot's center line (before: up to 0.5).", size=19)
    text(s, PAD + cw + 20, 524, cw, 24, "Task 6 · state machine", size=12.5, color=FAINT, font=MONO, bold=True,
         caps=True, spacing=150)
    text(s, PAD + cw + 20, 550, cw, 80, "One program, nine states. From the cockpit: **leave the lot, drive laps, "
         "park at the next lot**.", size=19)


def s14_demo(prs):
    s = frame(prs, 14, "04 · Results", "Demo: from the lot and back",
              "Leave the lot, laps with cups, park at the next lot, all from the cockpit.", notes="""
This is the full cycle in one run. The robot starts parked in the lot and leaves it. Then it drives laps; watch how
it brakes in front of each cup, turns out, arcs around it and finds its lane again. When we press Park at next lot
in the cockpit, it slows down at the lot, turns in and stops with the P in front of it.""")
    x, y, w, h = 200, 156, 880, 495
    if os.path.exists(DEMO_VIDEO):
        poster = os.path.join(PHOTO, "track.jpg")
        s.shapes.add_movie(DEMO_VIDEO, px(x), px(y), px(w), px(h), poster_frame_image=poster, mime_type="video/mp4")
    else:
        rect(s, x, y, w, h, RAISE, RULE)
        text(s, x, y + h / 2 - 40, w, 40, "Demo video", size=30, color=INK, bold=True, align=PP_ALIGN.CENTER)
        text(s, x, y + h / 2 + 4, w, 30, "goes here once it is recorded: `%s`" % DEMO_VIDEO, size=16,
             color=FAINT, align=PP_ALIGN.CENTER)


def s15_conclusions(prs):
    s = frame(prs, 15, "Conclusions", "What we learned",
              "Limits: the masks depend on the light, the wobble is smaller but not gone, parks stop about 1 cm short.",
              notes="""
Five lessons. The most important step was the cockpit: before it we guessed, after it we could see what the robot
saw and which state it was in. Second, the split between models and measurements: a network answers whether there
is a cup, a mask answers how far and where. Third, without encoders the camera had to be our motion sensor, so every
maneuver ends on something visible. Fourth, the simpler solution won several times. Fifth, replaying logged runs
offline caught mistakes before the track, for example a retrained lane model with a constant offset.
The limits: the color masks depend on the light. For the lot tape in dim evening light we added a second test,
checked on recorded frames but not yet driven in the dark. The wobble is smaller but not gone, and the robot parks
about 1 cm short of the perfect position.
We did the whole project together, at the track, and both of us can explain every part. Thank you, we are happy
to take questions.""")
    lessons = [("The cockpit", "turned guessing into seeing: most progress came from it"),
               ("Models recognize, masks measure", "the cup distance error taught us this"),
               ("The camera is the motion sensor", "no encoders: every move ends on something visible"),
               ("The simpler solution won", "plain PD over PID; one turn over a correction routine"),
               ("Replay before the track", "173 offline checks caught a lane model with a constant offset")]
    y = 160
    for i, (t, d) in enumerate(lessons):
        text(s, PAD, y, 40, 30, "%d" % (i + 1), size=26, color=ACCENT, bold=True)
        text(s, PAD + 44, y, 320, 30, t, size=21, color=INK, bold=True)
        text(s, PAD + 380, y + 3, 380, 30, d, size=16.5)
        rect(s, PAD, y + 50, 760, 1, RULE)
        y += 66
    x = 880
    rect(s, x, 160, 336, 236, RAISE, RULE)
    text(s, x + 18, 172, 300, 16, "Contribution", size=12, color=FAINT, font=MONO, bold=True, caps=True, spacing=100)
    text(s, x + 18, 196, 300, 190, ["**Niklas Jannis Korn** and **Aleksandr Avdeev** worked on the whole project "
                                    "together, in joint sessions at the track.",
                                    "Planning, data and models, every behavior, the cockpit, the tests: both of us "
                                    "were responsible, and both can explain every part."], size=16, gap=10)
    text(s, PAD, 520, W - 2 * PAD, 60, "Thank you.", size=44, color=INK, bold=True)
    text(s, PAD, 582, W - 2 * PAD, 30, "Questions are welcome.", size=21)


def main():
    prs = Presentation()
    prs.slide_width, prs.slide_height = px(W), px(H)
    for build in (s01_cover, s02_objectives, s03_hardware, s04_architecture, s05_approach, s06_perception,
                  s07_road, s08_avoidance, s09_recovery, s10_parking, s11_state_machine, s12_safety,
                  s13_results, s14_demo, s15_conclusions):
        build(prs)
    prs.save(OUT)
    print("wrote", OUT, "%.1f MB" % (os.path.getsize(OUT) / 1e6), "video:", os.path.exists(DEMO_VIDEO))


if __name__ == "__main__":
    main()
