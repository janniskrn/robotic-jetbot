"""Builds presentation/week5.html (Week 5: parking, 6 slides). The look, the code panels and the note arrows come
from week4.html; the camera frames come from the stick (usb/images/presentation/week5, drawn from run park_cycle24
by frames.py in that folder) and are embedded, so the HTML stays one file.

    python3 presentation/build_week5.py && python3 presentation/print_week5.py
"""
import base64
import html
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGES = '/home/jetbot/usb/images/presentation/week5'
TOTAL = 6

week4 = open(os.path.join(HERE, 'week4.html')).read()
BASE_CSS = re.search(r'<style>\n(.*?)</style>', week4, re.S).group(1)
SCRIPT = week4[week4.index('<script>'):week4.index('</body>')]


def img(name):
    with open(os.path.join(IMAGES, name + '.jpg'), 'rb') as f:
        return 'data:image/jpeg;base64,' + base64.b64encode(f.read()).decode()


def page(n):
    return '<span class="pg">%d / %d</span>' % (n, TOTAL)


CSS = BASE_CSS + '''
/* ---------- week 5 ---------- */
:root{--lot:#C08A12; --lot-fill:rgba(214,160,30,.22); --mask:#E8820C; --leave:#9C5120}
.agenda{grid-template-columns:repeat(5,1fr)}
.cv{display:grid; grid-template-columns:1fr 470px; gap:48px; align-items:center}
.cv figure{margin:0; display:flex; flex-direction:column; gap:8px}
.cv figure img{width:470px; display:block; border-radius:8px; border:1px solid var(--rule)}

/* approach: the top-down sketch and the rulers */
.ap{display:grid; grid-template-columns:640px 1fr; gap:40px; margin-top:12px; flex:1; min-height:0}
.ap svg{width:640px; height:470px; display:block; background:var(--raise); border:1px solid var(--rule); border-radius:8px}
.ap svg text{font-family:var(--mono); font-size:13px; fill:var(--muted)}
.ap svg .lbl{font-family:var(--display); font-size:17px; font-weight:600; fill:var(--ink)}
.ap svg .num{font-family:var(--mono); font-size:13px; font-weight:600; fill:#fff}
.rulers{display:flex; flex-direction:column; gap:0}
.ru{display:grid; grid-template-columns:1fr; gap:3px; padding:12px 0; border-top:1px solid var(--rule-soft)}
.ru:first-child{border-top:0; padding-top:0}
.ru .m{font-size:21px; font-weight:700; line-height:1.15}
.ru .u{font:500 12.5px var(--mono); color:var(--accent-ink); letter-spacing:.04em}
.ru .d{font-size:16px; line-height:1.35; color:var(--muted)}
.key{font-size:16px; line-height:1.35; color:var(--muted); margin-top:12px; padding-top:10px; border-top:1px solid var(--rule)}

/* model pipeline */
.pipe{display:grid; grid-template-columns:262px 28px 262px 28px 230px 28px 1fr; align-items:stretch; margin-top:12px}
.pb{background:var(--raise); border:1px solid var(--rule); border-radius:8px; padding:10px 12px 12px; display:flex; flex-direction:column; gap:6px}
.pb img{width:100%; display:block; border-radius:4px}
.pb .pn{font-size:19px; font-weight:700; line-height:1.1}
.pb .pfm{font:400 12px/1.45 var(--mono); color:var(--faint)}
.pb .pd{font-size:15px; line-height:1.33; color:var(--muted)}
.pb.net{background:var(--ink); border-color:var(--ink)}
.pb.net .pn{color:#fff} .pb.net .pd{color:#C9CDD3} .pb.net .pfm{color:#9AA0A8}
.layers{display:flex; flex-direction:column; gap:4px; margin:4px 0}
.layers span{height:12px; border-radius:2px; background:#4C7A8C}
.outs{display:flex; flex-direction:column; gap:7px; margin-top:2px}
.out{display:grid; grid-template-columns:96px 1fr; gap:8px; align-items:baseline}
.out .k{font:600 13px var(--mono)} .out .v{font-size:14.5px; color:var(--muted); line-height:1.3}
.pa{display:flex; align-items:center; justify-content:center; font-size:24px; color:var(--accent)}
.gate{font:500 12.5px/1.4 var(--mono); color:var(--alarm); border-top:1px dashed var(--rule); padding-top:6px; margin-top:auto}
.mrow{display:grid; grid-template-columns:1fr 1fr 1.25fr; gap:28px; margin-top:16px; padding-top:14px; border-top:1px solid var(--rule)}
.mc .t{font:600 12.5px var(--mono); letter-spacing:.1em; text-transform:uppercase; color:var(--accent-ink); margin-bottom:5px}
.mc .d{font-size:15.5px; line-height:1.36; color:var(--muted)}
.nums{display:grid; grid-template-columns:repeat(3,1fr); gap:12px}
.nums .n{font-size:32px; font-weight:700; line-height:1}
.nums .l{font:400 12px/1.35 var(--mono); color:var(--faint); margin-top:4px}

/* state machine */
.smw{margin-top:10px; flex:1; min-height:0; display:flex; flex-direction:column; gap:10px}
.smw svg{width:1152px; height:470px; display:block}
.smw svg text{font-family:var(--mono); font-size:12.5px; fill:var(--muted)}
.smw svg .st{font-family:var(--display); font-size:19px; font-weight:700; fill:var(--ink)}
.smw svg .st.w{fill:#fff}
.smw svg .ph{font-family:var(--mono); font-size:13.5px; font-weight:600; fill:var(--ink)}
.smw svg .gr{fill:var(--faint)}
.smw svg .cond{font-size:12px; fill:var(--muted)}

/* phases in frames */
.fr{display:grid; grid-template-columns:78px repeat(4,1fr); gap:10px 14px; margin-top:12px; align-items:start}
.fr .rl{font:600 13px var(--mono); letter-spacing:.12em; text-transform:uppercase; color:var(--accent-ink); padding-top:6px}
.fr .rl small{display:block; letter-spacing:0; text-transform:none; font-weight:400; color:var(--faint); font-size:11.5px; margin-top:4px; line-height:1.35}
.fx{display:flex; flex-direction:column; gap:5px}
.fx img{width:100%; display:block; border-radius:5px; border:1px solid var(--rule)}
.fx .h{display:flex; gap:8px; align-items:baseline}
.fx .h b{font:600 12px var(--mono); color:#fff; background:var(--accent); border-radius:3px; padding:1px 6px}
.fx.lv .h b{background:var(--leave)}
.fx .h span{font-size:17px; font-weight:700}
.fx .c{font-size:14px; line-height:1.3; color:var(--muted)}
.fx .e{font:400 11.5px/1.4 var(--mono); color:var(--ink); background:var(--raise); border:1px solid var(--rule-soft); border-radius:4px; padding:3px 7px}
.legend{display:flex; gap:24px; font:400 12px var(--mono); color:var(--faint); margin-top:auto; padding-top:8px}
.legend i{display:inline-block; width:20px; height:9px; vertical-align:middle; margin-right:6px; border-radius:2px}
'''

# ---------------------------------------------------------------- 1 cover
S1 = '''<section class="slide cover">
  <div class="eyebrow">JetBot mini autonomous vehicle · Week 5 · Parking</div>
  <div class="cv">
    <div style="display:flex; flex-direction:column; gap:22px">
      <h1>Parking: find the lot,<br>park in it, leave again</h1>
      <p class="lead">A new model finds the lot. Two new states park and leave. With no wheel encoders,
        every move is measured by the camera.</p>
    </div>
    <figure><img alt="The robot's camera, parked: the yellow P just above the lot's far line" src="%s">
      <p class="src">The robot's own camera, parked: the lot's tape in orange, the top of the P dashed.</p></figure>
  </div>
  <div class="agenda">
    <div><span class="n">01</span><span class="t">Approach</span><span class="d">The camera as compass and ruler</span></div>
    <div><span class="n">02</span><span class="t">The model</span><span class="d">Color mask finds yellow, the park model says "lot"</span></div>
    <div><span class="n">03</span><span class="t">State machine</span><span class="d"><code>PARKING</code> and <code>LEAVE_PARKING</code></span></div>
    <div><span class="n">04</span><span class="t">Parking logic</span><span class="d">Each phase in the robot's own frames</span></div>
    <div><span class="n">05</span><span class="t">The code</span><span class="d"><code>decision.py</code>, line by line</span></div>
  </div>
  %s
</section>''' % (img('p4_parked'), page(1))

# ---------------------------------------------------------------- 2 approach: top-down sketch
def robot(x, y, angle, fill='var(--ink)', opacity=1):
    """A robot seen from above at (x, y), nose toward angle (0 = right, 90 = down)"""
    return ('<g transform="translate(%g,%g) rotate(%g)" opacity="%g"><rect x="-26" y="-21" width="52" height="42" rx="6" '
            'fill="%s"/><rect x="17" y="-8" width="7" height="16" rx="2" fill="#fff"/></g>' % (x, y, angle, opacity, fill))


def marker(x, y, n, fill='var(--accent)'):
    return ('<circle cx="%g" cy="%g" r="11" fill="%s"/><text class="num" x="%g" y="%g" text-anchor="middle">%s</text>'
            % (x, y, fill, x, y + 4.5, n))


SKETCH = """<svg viewBox="0 0 640 470" aria-label="Top view: the lane's straight, the lot beside it, the parking and leaving paths">
  <defs>
    <marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="var(--ink)"/></marker>
    <marker id="ahl" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="var(--leave)"/></marker>
  </defs>
  <text x="24" y="32">top view · driving clockwise, right to left</text>
  <line x1="24" y1="70" x2="616" y2="70" stroke="#4C7A8C" stroke-width="7"/>
  <line x1="24" y1="180" x2="616" y2="180" stroke="#4C7A8C" stroke-width="7"/>
  <text x="600" y="58" text-anchor="end">a straight of the oval lane</text>
  <path d="M282,186 V284 H358 V186" fill="var(--lot-fill)" stroke="var(--lot)" stroke-width="6"/>
  <text x="320" y="322" text-anchor="middle" style="font-family:var(--display); font-size:36px; font-weight:700; fill:var(--lot)">P</text>
  <text x="372" y="258">lot: a little wider</text><text x="372" y="275">and longer than the robot</text>
  <path d="M600,125 H352" fill="none" stroke="var(--ink)" stroke-width="2.5" marker-end="url(#ah)"/>
  <path d="M334,150 V206" fill="none" stroke="var(--ink)" stroke-width="2.5" marker-end="url(#ah)"/>
  <path d="M304,212 V166 H60" fill="none" stroke="var(--leave)" stroke-width="2.5" stroke-dasharray="7 5" marker-end="url(#ahl)"/>
  %(r1)s %(r2)s %(r3)s
  %(m)s
  <line x1="24" y1="350" x2="616" y2="350" stroke="var(--rule)"/>
  %(legend)s
</svg>""" % {
    'r1': robot(520, 125, 180, opacity=.3), 'r2': robot(320, 125, 180, opacity=.5), 'r3': robot(320, 240, 90),
    'm': ''.join([marker(520, 92, 1), marker(320, 92, 2), marker(376, 206, 3), marker(376, 312, 4),
                  marker(262, 236, 'a', 'var(--leave)'), marker(262, 190 - 4, 'b', 'var(--leave)'),
                  marker(150, 190 - 4, 'c', 'var(--leave)')]),
    'legend': ''.join([
        marker(36, 374, 1), '<text x="54" y="379">lot near: the pass starts</text>',
        marker(36, 400, 2), '<text x="54" y="405">beside it: brake, turn 90°, nudge</text>',
        marker(36, 426, 3), '<text x="54" y="431">drive in straight</text>',
        marker(36, 452, 4), '<text x="54" y="457">stop at the P</text>',
        marker(356, 374, 'a', 'var(--leave)'), '<text x="374" y="379">leave: back out straight</text>',
        marker(356, 400, 'b', 'var(--leave)'), '<text x="374" y="405">square, turn onto the lane</text>',
        marker(356, 426, 'c', 'var(--leave)'), '<text x="374" y="431">square along it, drive on</text>']),
}

S2 = '''<section class="slide">
  <div class="eyebrow">01 · Approach</div>
  <h2>No wheel encoders: the camera is our compass and our ruler</h2>
  <div class="ap">
    %s
    <div class="rulers">
      <div class="ru"><span class="m">Where is the lot?</span><span class="u">yellow mask + park model</span>
        <span class="d">Its nearest tape comes down to row 0.55: the robot is about to pass it. Its x says the side.</span></div>
      <div class="ru"><span class="m">Exactly 90 degrees?</span><span class="u">angle of the blue lane line</span>
        <span class="d">Facing the lot, the lane line lies flat: 0° means square. The same line keeps the robot straight
          when it drives in and when it backs out.</span></div>
      <div class="ru"><span class="m">Far enough in?</span><span class="u">image row of the top of the P</span>
        <span class="d">The P comes down the image as the robot drives in. Stop at row 0.51, the row it had when we
          placed the robot perfectly by hand.</span></div>
      <div class="ru"><span class="m">Back on the lane?</span><span class="u">lane model</span>
        <span class="d">The turn out of the lot ends when the lane model first sees the lane, then lane following takes over.</span></div>
    </div>
  </div>
  <div class="key">Armed by one cockpit button, "Park at next lot": unarmed, the lot is ignored. Anticlockwise the lot
    is on the right and every turn is mirrored.</div>
  %s
</section>''' % (SKETCH, page(2))

# ---------------------------------------------------------------- 3 the model
S3 = '''<section class="slide">
  <div class="eyebrow">02 · The model</div>
  <h2>The color mask finds yellow, the park model says whether it is the lot</h2>
  <div class="pipe">
    <div class="pb"><span class="pn">1 · Camera frame</span><img alt="The floor ahead with the lot" src="%s">
      <span class="pd">Only the floor part is read (below row 0.40): no chair legs, no yellow flag.</span></div>
    <div class="pa">→</div>
    <div class="pb"><span class="pn">2 · Yellow mask</span><img alt="The yellow mask: only the lot's tape" src="%s">
      <span class="pfm">hue 15-35 · brightness ≥ 140<br>saturation ≥ 25 above the floor around it<br>blobs ≥ 25 px, not tall and thin</span>
      <span class="gate">no yellow: no lot, model not run</span></div>
    <div class="pa">→</div>
    <div class="pb net"><span class="pn">3 · Park model</span>
      <div class="layers"><span style="width:100%%"></span><span style="width:86%%"></span><span style="width:72%%"></span><span style="width:58%%"></span><span style="width:44%%"></span><span style="width:30%%"></span></div>
      <span class="pd">ResNet18, the same network as our lane and obstacle models. TensorRT on the robot.</span>
      <span class="pfm">224 × 224 in, 3 numbers out</span></div>
    <div class="pa">→</div>
    <div class="pb"><span class="pn">4 · What decision.py gets</span>
      <div class="outs">
        <div class="out"><span class="k">lot_visible</span><span class="v">is it the lot? here <b>0.99</b></span></div>
        <div class="out"><span class="k">lot_row</span><span class="v">how near (0 top, 1 bottom)</span></div>
        <div class="out"><span class="k">lot_x</span><span class="v">which side (−1 left, +1 right)</span></div>
        <div class="out"><span class="k">lot</span><span class="v">the mask's exact tape rows and x: <b>the ruler</b></span></div>
      </div>
      <span class="gate" style="color:var(--ok)">lot seen: tape <b>and</b> model ≥ 0.5</span></div>
  </div>
  <div class="mrow">
    <div class="mc"><div class="t">Why both</div><div class="d">The mask alone took a sunlit floor patch or a wooden chair leg for tape.
      The model alone gives no exact row to stop at. The model recognizes, the mask measures.</div></div>
    <div class="mc"><div class="t">Labels without hand work</div><div class="d">The mask labels every recorded frame (<code>tools/park_label.py</code>).
      Every frame from before the lot was taped is a "no lot" example: chairs, wood, glare.</div></div>
    <div class="mc"><div class="t">On drives it never saw</div>
      <div class="nums">
        <div><div class="n">0</div><div class="l">false lots</div></div>
        <div><div class="n">83 / 86</div><div class="l">lot frames found</div></div>
        <div><div class="n">0.03</div><div class="l">row error (image heights)</div></div>
      </div></div>
  </div>
  %s
</section>''' % (img('m_raw'), img('m_mask'), page(3))

# ---------------------------------------------------------------- 4 state machine
def state(x, y, w, h, name, fill='var(--raise)', stroke='var(--rule)', cls='st', dash=''):
    return ('<rect x="%g" y="%g" width="%g" height="%g" rx="9" fill="%s" stroke="%s" stroke-width="1.5" %s/>'
            '<text class="%s" x="%g" y="%g" text-anchor="middle">%s</text>'
            % (x, y, w, h, fill, stroke, dash, cls, x + w / 2, y + h / 2 + 6.5, name))


def phases(x0, y, names, conds, width=118, gap=40, color='var(--accent)'):
    out = []
    for i, n in enumerate(names):
        x = x0 + i * (width + gap)
        out.append('<rect x="%g" y="%g" width="%g" height="34" rx="17" fill="#fff" stroke="%s" stroke-width="1.6"/>'
                   '<text class="ph" x="%g" y="%g" text-anchor="middle">%s</text>' % (x, y, width, color, x + width / 2, y + 22, n))
        if i < len(names) - 1:
            out.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="var(--ink)" stroke-width="1.6" marker-end="url(#sa)"/>'
                       % (x + width + 3, y + 17, x + width + gap - 4, y + 17))
        lines = conds[i].split('|')
        for k, line in enumerate(lines):
            out.append('<text class="cond" x="%g" y="%g" text-anchor="middle">%s</text>'
                       % (x + width / 2, y + 54 + 15 * k, html.escape(line)))
    return '\n'.join(out)


def arrow(d, label='', lx=0, ly=0, anchor='middle', color='var(--ink)', dash=''):
    s = '<path d="%s" fill="none" stroke="%s" stroke-width="1.8" %s marker-end="url(#sa)"/>' % (d, color, dash)
    if label:
        for k, line in enumerate(label.split('|')):
            s += '<text x="%g" y="%g" text-anchor="%s">%s</text>' % (lx, ly + 15 * k, anchor, html.escape(line))
    return s


SM = '''<svg viewBox="0 20 1152 470" aria-label="State diagram with the two new states and their phases">
  <defs><marker id="sa" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="var(--ink)"/></marker></defs>
  <!-- LEAVE_PARKING -->
  <circle cx="14" cy="104" r="8" fill="var(--ink)"/>
  %(a_start)s
  <rect x="44" y="40" width="620" height="150" rx="12" fill="var(--accent-soft)" stroke="var(--leave)" stroke-width="2"/>
  <text class="st" x="62" y="68">LEAVE_PARKING</text><text x="216" y="67">new · a run started in the lot ("Leave lot" buttons)</text>
  %(leave)s
  %(rf)s %(sd)s
  %(a_leave_rf)s %(a_rf_sd)s %(a_sd_rf)s
  <!-- PARKING -->
  <rect x="44" y="282" width="800" height="150" rx="12" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="2"/>
  <text class="st" x="62" y="310">PARKING</text><text x="160" y="309">new · one turn plus a small adjustment, then straight in</text>
  %(park)s
  %(a_sd_park)s %(a_park_rf)s
  %(halt)s %(a_park_halt)s %(a_fail)s
  %(others)s %(a_leave_lr)s
</svg>''' % {
    'a_start': arrow('M22,104 H42'),
    'leave': phases(66, 92, ['back', 'align', 'turn', 'square'],
                    ['straight back,|steered on the line', 'line at row 0.95:|brake, nudge > 5°',
                     'in place,|slow near the lane', 'nudge on lane_x|until aligned'], width=124, gap=34,
                    color='var(--leave)'),
    'rf': state(800, 84, 200, 48, 'ROAD_FOLLOWING'),
    'sd': state(800, 200, 200, 48, 'SLOW_DOWN'),
    'a_leave_rf': arrow('M664,100 H796', 'lane found', 730, 90),
    'a_rf_sd': arrow('M930,134 V196', 'armed and|lot seen', 938, 160, 'start'),
    'a_sd_rf': arrow('M870,198 V136', 'lot gone', 862, 172, 'end'),
    'park': phases(66, 334, ['pass', 'brake', 'turn', 'align', 'enter'],
                   ['lane following|1.55 s (cw) / 0.7 s', 'stand still|0.3 s', 'in place, ends 14°|before square',
                    'nudge only|if > 5° off', 'hold heading;|stop: P top 0.51'], width=118, gap=40),
    'a_sd_park': arrow('M960,250 V300 Q960,306 954,306 H848', 'armed and lot near:|tape at row 0.55,|2 frames in a row', 968, 268, 'start'),
    'a_park_rf': arrow('M760,280 V122 H796', 'disarmed|in the pass', 752, 236, 'end', dash='stroke-dasharray="5 4"'),
    'halt': state(990, 334, 130, 48, 'HALT', fill='var(--ink)', stroke='var(--ink)', cls='st w'),
    'a_park_halt': arrow('M844,358 H986', 'parked', 915, 350),
    'a_fail': arrow('M844,410 H1055 V386', 'a mark not found, a cup,|lane lost: stop, never guess', 862, 452, 'start',
                    dash='stroke-dasharray="5 4"'),
    'a_leave_lr': arrow('M450,190 V226', 'turn too long', 458, 212, 'start', dash='stroke-dasharray="5 4"'),
    'others': ('<rect x="300" y="230" width="300" height="34" rx="8" fill="none" stroke="var(--rule)" stroke-width="1.5" stroke-dasharray="4 3"/>'
               '<text class="gr" x="450" y="252" text-anchor="middle">LINE_RECOVERY and the other states as before</text>'),
}

S4 = '''<section class="slide">
  <div class="eyebrow">03 · State machine</div>
  <h2>Two new states, each a fixed chain of phases</h2>
  <div class="smw">%s</div>
  <div class="key"><b>Priority:</b> a cup close ahead is checked before the lot. <b>Every phase has a time limit:</b>
    past it the robot stops (HALT) and the cockpit shows why. The cockpit draws the active phase inside its state.</div>
  %s
</section>''' % (SM, page(4))

# ---------------------------------------------------------------- 5 parking logic in frames
def frame(name, n, title, text, ends, leave=False):
    return ('<div class="fx%s"><div class="h"><b>%s</b><span>%s</span></div><img alt="%s" src="%s">'
            '<div class="c">%s</div><div class="e">%s</div></div>'
            % (' lv' if leave else '', n, title, title, img(name), text, ends))


S5 = '''<section class="slide">
  <div class="eyebrow">04 · Parking logic</div>
  <h2>Every phase ends on something the camera measures</h2>
  <div class="fr">
    <div class="rl">Park<small>lot on the left, driving clockwise</small></div>
    %s %s %s %s
    <div class="rl">Leave<small>the same run, the start</small></div>
    %s %s %s %s
  </div>
  <div class="legend"><span><i style="background:var(--mask)"></i>lot tape (mask)</span>
    <span><i style="background:#1E5FA8; height:4px"></i>lane line, its angle</span>
    <span><i style="border-top:3px dashed var(--ink); height:0; border-radius:0"></i>measured tape row</span>
    <span>Only the floor part of each frame is shown: the masks read nothing above it.</span></div>
  %s
</section>''' % (
    frame('p1_pass', 1, 'Pass', 'Lot tape down to the dashed row: keep following the lane until beside the lot.',
          'ends: 1.55 s at slow speed'),
    frame('p2_turn', 2, 'Turn, align', 'One turn in place toward the lot. Here the line is still 7° off: one nudge.',
          'ends: lane line within 5° of flat'),
    frame('p3_enter', 3, 'Enter', 'Slowly in, heading held on the lane line while it is in view. The P comes down.',
          'ends: P top at row 0.51'),
    frame('p4_parked', 4, 'Parked', 'P top at 0.50, and the park model agrees it is the lot.', 'HALT: parked'),
    frame('l1_back', 'a', 'Back', 'Straight backwards with the motor trim. The P moves up and away.',
          'ends: lane line up at row 0.95', True),
    frame('l2_align', 'b', 'Align', 'Brake pulse, then square to the lane line. Here 0.5° off: no nudge.',
          'ends: within 5° of flat', True),
    frame('l3_turn', 'c', 'Turn', 'In place toward the driving direction, slower from the first trace of the lane.',
          'ends: lane model 0.15', True),
    frame('l4_square', 'd', 'Square', 'Small nudges on the lane position until lane following can take over.',
          'ends: lane_x within 0.3', True),
    page(5))

# ---------------------------------------------------------------- 6 the code
CODE = [
    ('302', 'armed = self.armed()', ''),
    ('303', 'self.near_frames = count(self.near_frames, armed and lot_near(percept))', 'a'),
    ('304', 'if self.near_frames >= config.PARK_FRAMES:', ''),
    ('306', "    self.park_side = 'left' if percept['lot'][0] < 0 else 'right'", 'b'),
    ('307', '    self.enter(PARKING, now)', ''),
    ('', '', 'gap'),
    ('368', 'def update_parking(self, percept, now):', ''),
    ('', '    ...', 'el'),
    ('378', "    if phase == 'pass':", ''),
    ('', '        ...  # a cup close ahead or the lane lost: HALT', 'el'),
    ('385', '        elif self.state == PARKING and elapsed >= config.PARK_PASS[self.park_side]:', 'c'),
    ('386', '            self.next_park_phase(now)', ''),
    ('', '    ...', 'el'),
    ('390', "    elif phase == 'turn':", ''),
    ('393', '        if reached_horizontal(angle, toward, config.PARK_TURN_EARLY) or ...:', 'd'),
    ('395', '            self.next_park_phase(now)', ''),
    ('399', "    elif phase == 'align':", ''),
    ('400', "        if self.square_up(percept['tape_angle'], elapsed, now):", 'e'),
    ('401', "            if percept['lot'] is None:  # never drive in blind", 'f'),
    ('402', "                self.park_halt('parking: the lot is not in view after the turn', now)", ''),
    ('', '            ...', 'el'),
    ('406', '    else:  # enter', ''),
    ('407', '        self.heading = line_angle(percept) or 0.0', 'g'),
    ('411', '        if lot_seen(percept) and lot[3] >= config.PARK_STOP_TOP:', 'h'),
    ('412', "            self.park_halt('parked', now)", ''),
    ('413', '        elif now - self.lot_seen_at >= config.PARK_LOST:', 'i'),
    ('', '            ...  # also PARK_ENTER_MAX: HALT, never drive on', 'el'),
]
NOTES = [
    ('a', '303', '<b>Entry:</b> armed by the cockpit button, and the lot near in 2 frames in a row'),
    ('b', '306', 'The lot\'s x picks the side, so every turn mirrors itself'),
    ('c', '385', '<b>pass:</b> on beside the lot, timed per side'),
    ('d', '393', '<b>turn:</b> ends 14° before square; the robot rolls on the rest by itself'),
    ('e', '400', '<b>align:</b> stand, read the angle, nudge only if more than 5° off'),
    ('f', '401', 'No lot in view after the turn: stop instead of driving in blind'),
    ('g', '407', '<b>enter:</b> the lane line\'s angle becomes the steering'),
    ('h', '411', '<b>Exit:</b> P top at 0.51 <b>and</b> the model agrees: parked'),
    ('i', '413', 'Lost the lot while driving in: HALT'),
]


def code_rows():
    out = []
    for ln, text, k in CODE:
        if k == 'gap':
            out.append('<div class="r el"><span class="ln"></span><span class="tx"> </span></div>')
            out.append('<div class="r"><span class="ln"></span><span class="tx"><span class="tk-c"># the PARKING state, one call per camera frame</span></span></div>')
            continue
        cls = 'r el' if k == 'el' else ('r hl' if k else 'r')
        key = ' data-k="%s"' % k if k and k != 'el' else ''
        out.append('<div class="%s"%s><span class="ln">%s</span><span class="tx">%s</span></div>' % (cls, key, ln, html.escape(text)))
    return '\n        '.join(out)


S6 = '''<section class="slide">
  <div class="rail"><span>drive.py · the loop</span><i>:</i><span>camera</span><i>→</i><span>perception.py · lot</span><i>→</i><span class="on">decision.py · PARKING</span><i>→</i><span>control.py · wheels</span><i>→</i><span>motors</span></div>
  <h2>The decisions: model numbers become tests, tests move the phase</h2>
  <div class="cw">
    <div class="codes">
      <div class="code sm">
        <div class="cf">decision.py · update_driving() 302-307 and update_parking() 368-416, shortened</div>
        %s
      </div>
    </div>
    <div class="notes">
      %s
    </div>
  </div>
  %s
</section>''' % (code_rows(),
                 '\n      '.join('<div class="note" data-k="%s"><span class="nn">%s</span><span class="nt">%s</span></div>' % n
                                 for n in NOTES),
                 page(6))

DOC = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JetBot Week 5</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo+Narrow:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;600&display=swap">
<style>
%s</style>
</head>
<body>

%s

%s
</body>
</html>
''' % (CSS, '\n\n'.join([S1, S2, S3, S4, S5, S6]), SCRIPT)

open(os.path.join(HERE, 'week5.html'), 'w').write(DOC)
print('week5.html', len(DOC) // 1024, 'KB')
