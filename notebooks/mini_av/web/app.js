// Robot cockpit page: state from /events (Server-Sent Events), video from /stream.mjpg.
'use strict';

const RETRY_MS = 1000;      // wait before the video reconnects
const STALE_MS = 1500;      // no state for this long: the link counts as stale
const LOW_BATTERY_V = 11.4; // do not drive below this voltage at rest (about 50 % charge)
const HISTORY_LEN = 8;      // states shown in the history row
const FLASH_MS = 1000;      // how long an edge of the state machine drawing lights up after a state change
const COLOR = { green: '#2ecc71', yellow: '#f1c40f', orange: '#e67e22', red: '#e74c3c', gray: '#7f8c8d' };
const STATE_COLOR = {
  IDLE: COLOR.gray, ROAD_FOLLOWING: COLOR.green, SLOW_DOWN: COLOR.yellow, STOP: COLOR.yellow,
  OBSTACLE_AVOIDANCE: COLOR.orange, ROAD_RECOVERY: COLOR.orange, LINE_RECOVERY: COLOR.orange, HALT: COLOR.red,
  PARKING: COLOR.yellow, LEAVE_PARKING: COLOR.yellow,
  MOTION_TEST: COLOR.yellow, CUP_LEARN: COLOR.yellow,
};
// what to set up before a job: by job, and by test for the motion tests
const HINTS = {
  drive: 'put the robot on the lane',
  arc: 'open floor, about 1 m free ahead and to the right: measure the turned angle by hand (about 90 degrees)',
  turn: 'on the lane: turns left until the edge looks horizontal, then back right until the lane is found',
  swerve: 'on a straight with 1 m of lane ahead: turn out, curve, turn in',
  u_turn: 'on the lane: turns left until the lane is found the other way round (drive the lap the other way)',
  delay: 'on a straight, about 1.5 m free ahead: drives with a left and a right step in the turn command',
  cup_learn: 'the robot starts touching the cup and backs away (70 cm free behind it); 0 pulses: one look, motors off',
};

// State machine drawing (viewBox 720 x 420): state: [label, centre x, centre y]; edges as in STATE_MACHINE.md,
// for the runs the cockpit starts (adaptive, with LINE_RECOVERY)
const NODE_W = 110, NODE_H = 44, PAIR_GAP = 6;
const NODES = {
  STOP: ['STOP', 70, 70], SLOW_DOWN: ['SLOW', 250, 70], PARKING: ['PARKING', 500, 70],
  IDLE: ['IDLE', 70, 200], ROAD_FOLLOWING: ['FOLLOW', 250, 200], OBSTACLE_AVOIDANCE: ['AVOID', 430, 200],
  HALT: ['HALT', 630, 200], LINE_RECOVERY: ['LINE REC', 250, 330], ROAD_RECOVERY: ['ROAD REC', 430, 330],
  LEAVE_PARKING: ['LEAVE', 70, 330],
};
// [from, to, control point of a curved edge (optional)]
const EDGES = [
  ['IDLE', 'ROAD_FOLLOWING'], ['ROAD_FOLLOWING', 'SLOW_DOWN'], ['SLOW_DOWN', 'ROAD_FOLLOWING'],
  ['ROAD_FOLLOWING', 'STOP'], ['SLOW_DOWN', 'STOP'], ['STOP', 'ROAD_FOLLOWING'],
  ['ROAD_FOLLOWING', 'OBSTACLE_AVOIDANCE'], ['SLOW_DOWN', 'OBSTACLE_AVOIDANCE'],
  ['OBSTACLE_AVOIDANCE', 'ROAD_RECOVERY'], ['ROAD_RECOVERY', 'OBSTACLE_AVOIDANCE'],
  ['ROAD_RECOVERY', 'ROAD_FOLLOWING'], ['ROAD_RECOVERY', 'LINE_RECOVERY'],
  ['OBSTACLE_AVOIDANCE', 'LINE_RECOVERY'], ['ROAD_FOLLOWING', 'LINE_RECOVERY'], ['LINE_RECOVERY', 'ROAD_FOLLOWING'],
  ['SLOW_DOWN', 'LINE_RECOVERY', { x: 110, y: 200 }],
  ['OBSTACLE_AVOIDANCE', 'HALT'], ['LINE_RECOVERY', 'HALT'],  // FOLLOW -> HALT only in baseline runs
  ['ROAD_FOLLOWING', 'PARKING'], ['SLOW_DOWN', 'PARKING'], ['PARKING', 'ROAD_FOLLOWING'], ['PARKING', 'HALT'],
  ['IDLE', 'LEAVE_PARKING'], ['LEAVE_PARKING', 'ROAD_FOLLOWING', { x: 150, y: 270 }],
  ['LEAVE_PARKING', 'HALT', { x: 380, y: 410 }], ['LEAVE_PARKING', 'LINE_RECOVERY'],
  ['LEAVE_PARKING', 'PARKING', { x: 185, y: 100 }],  // park again; the curve keeps 8 px from every other box
  ['HALT', 'IDLE', { x: 350, y: 560 }],
];

const $ = (id) => document.getElementById(id);
const put = (id, text) => { $(id).textContent = text; };
const fmt = (v, digits = 2) => (typeof v === 'number' && isFinite(v) ? v.toFixed(digits) : '-');
const yesNo = (v) => (v == null ? '-' : v ? 'yes' : 'no');
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

const stateLog = [];  // {state, t}: the last states and when they were entered
let lastState = null;
let lastMessage = 0;
let driving = false;
let wasDown = false;  // the link was lost: reload the video once it is back
let parkArmed = false;  // as the cockpit last said

// --- bars ---
function setSigned(id, v) {  // fill grows from the centre toward v (-1..1)
  const x = typeof v === 'number' ? clamp(v, -1, 1) : 0;
  $(id).style.left = (x < 0 ? 50 + x * 50 : 50) + '%';
  $(id).style.width = Math.abs(x) * 50 + '%';
}
function setUnsigned(id, v) {  // 0..1
  $(id).style.width = (typeof v === 'number' ? clamp(v, 0, 1) : 0) * 100 + '%';
}
// moves the lane_x marker (-1..1) along its bar; hidden without a value
function setLaneX(v) {
  $('lane-x').style.display = typeof v === 'number' ? '' : 'none';
  $('lane-x').style.left = (clamp(v ?? 0, -1, 1) + 1) * 50 + '%';
}

// --- state machine ---
const centre = (name) => ({ x: NODES[name][1], y: NODES[name][2] });

function boxEdge(a, b) {  // where the line from centre a toward point b leaves a's box
  const dx = b.x - a.x, dy = b.y - a.y;
  const s = Math.min(dx ? NODE_W / 2 / Math.abs(dx) : Infinity, dy ? NODE_H / 2 / Math.abs(dy) : Infinity);
  return { x: a.x + dx * s, y: a.y + dy * s };
}

// SVG path of one edge: a curve through ctrl if given, else a straight line
function edgePath(from, to, ctrl) {
  const a = centre(from), b = centre(to);
  if (ctrl) {
    const p = boxEdge(a, ctrl), q = boxEdge(b, ctrl);
    return `M${p.x},${p.y} Q${ctrl.x},${ctrl.y} ${q.x},${q.y}`;
  }
  const len = Math.hypot(b.x - a.x, b.y - a.y);  // shift sideways so A->B and B->A do not overlap
  const nx = -(b.y - a.y) / len * PAIR_GAP, ny = (b.x - a.x) / len * PAIR_GAP;
  const p = boxEdge(a, b), q = boxEdge(b, a);
  return `M${p.x + nx},${p.y + ny} L${q.x + nx},${q.y + ny}`;
}

// draws the states (NODES) and transitions (EDGES) once into the svg #sm
function drawStateMachine() {
  const arrow = '<marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="6" markerHeight="6" ' +
                'orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#5a6372"/></marker>';
  const edges = EDGES.map(([a, b, ctrl]) =>
    `<path id="e-${a}-${b}" class="edge" marker-end="url(#arrow)" d="${edgePath(a, b, ctrl)}"/>`).join('');
  const nodes = Object.entries(NODES).map(([name, [label, x, y]]) =>
    `<g id="n-${name}" class="node" style="color:${STATE_COLOR[name]}" ` +
    `transform="translate(${x - NODE_W / 2},${y - NODE_H / 2})"><title>${name}</title>` +
    `<rect width="${NODE_W}" height="${NODE_H}" rx="10"/><text x="${NODE_W / 2}" y="${NODE_H / 2}">${label}</text></g>`
  ).join('');
  $('sm').innerHTML = `<defs>${arrow}</defs>${edges}${nodes}`;
}

// lights up the transition just taken, in the color of the new state
function flashEdge(from, to) {
  const el = $(`e-${from}-${to}`);
  if (!el) return;  // a run that ended by time or by hand: no drawn edge
  el.style.stroke = STATE_COLOR[to];
  el.classList.remove('flash');
  void el.getBoundingClientRect();  // restart the animation
  el.classList.add('flash');
  setTimeout(() => { el.classList.remove('flash'); el.style.stroke = ''; }, FLASH_MS);
}

// the history row: the last HISTORY_LEN states and how long each lasted
function renderHistory() {
  const now = Date.now();
  $('hist').innerHTML = stateLog.map((h, i) => {
    const end = i + 1 < stateLog.length ? stateLog[i + 1].t : now;
    return `<span class="chip" style="background:${STATE_COLOR[h.state]}">${NODES[h.state][0]} ` +
           `${((end - h.t) / 1000).toFixed(1)}s</span>`;
  }).join('');
}

const PHASED = { PARKING: 'PARK', LEAVE_PARKING: 'LEAVE' };  // these nodes show their phase while active

// marks the current state in the drawing, flashes the transition to it and keeps the history;
// PARKING and LEAVE_PARKING also show their phase
function updateStateMachine(name, phase) {
  for (const [n, short] of Object.entries(PHASED)) {
    $('n-' + n).querySelector('text').textContent = n === name && phase ? `${short}: ${phase}` : NODES[n][0];
  }
  const known = name in NODES;
  if (known && name !== lastState) {
    if (lastState) flashEdge(lastState, name);
    stateLog.push({ state: name, t: Date.now() });
    if (stateLog.length > HISTORY_LEN) stateLog.shift();
    lastState = name;
  }
  for (const n of Object.keys(NODES)) $('n-' + n).classList.toggle('on', known && n === name);
}

// --- one state ---
// shows one state message from /events: state, buttons, battery, wheel bars, model outputs, parking, timing
function render(s) {
  const v = s.values || {};
  const name = v.mode || s.mode || '-';
  driving = s.mode === 'DRIVING';
  $('badge').textContent = name;
  $('badge').style.background = STATE_COLOR[name] || COLOR.gray;
  updateStateMachine(name, v.phase);
  put('phase', v.phase || (driving ? '' : 'motors off'));
  $('start').disabled = driving;
  $('leave-cw').disabled = driving;
  $('leave-ccw').disabled = driving;
  $('repark').disabled = driving;

  put('battery', typeof v.battery_v === 'number'
    ? `${v.battery_v.toFixed(2)} V  ${s.battery_pct == null ? '-' : Math.round(s.battery_pct)} %` : '-');
  $('battery').classList.toggle('low', typeof v.battery_v === 'number' && v.battery_v < LOW_BATTERY_V);

  for (const key of ['left', 'right', 'speed', 'steering']) {
    setSigned(key, v[key]);
    put(key + '-v', fmt(v[key]));
  }
  setUnsigned('lane-vis', v.lane_visible);
  put('lane-vis-v', fmt(v.lane_visible));
  setLaneX(v.lane_x);
  put('lane-x-v', fmt(v.lane_x));

  put('direction', v.direction || '-');
  put('pass-side', v.pass_side || '-');
  put('curve-class', v.curve_class ?? '-');
  put('curve-dir', fmt(v.curve_dir));
  put('probs', `${fmt(v.p_straight)} / ${fmt(v.p_gentle)} / ${fmt(v.p_sharp)}`);
  put('lane-aligned', yesNo(v.lane_aligned));
  put('cup-visible', fmt(v.cup_visible));
  put('band-cm', fmt(v.band_cm, 1));
  parkArmed = Boolean(s.park_armed);
  put('park-armed', yesNo(s.park_armed));
  $('park').classList.toggle('armed', parkArmed);
  const parking = v.mode === 'PARKING' && v.phase !== 'pass';  // after the pass only STOP cancels (decision.py)
  put('park', parking ? 'Parking: STOP to cancel' : parkArmed ? 'Parking armed: press to cancel' : 'Park at next lot');
  put('lot-visible', fmt(v.lot_visible));
  put('lot-pos', v.lot_x == null ? '-' : `${fmt(v.lot_x)} / ${fmt(v.lot_row)}`);

  put('time', fmt(v.time, 1));
  put('hz', v.dt > 0 ? fmt(1 / v.dt, 1) : '-');
  put('fps', fmt(s.fps, 1));
  put('stream-fps', `${fmt(s.stream_fps, 1)} / ${fmt(s.overlay_fps, 1)}`);
  put('cam-fps', `${fmt($('overlay').checked ? s.overlay_fps : s.stream_fps, 0)} fps`);
  put('inference', fmt(v.inference_ms, 1));
  put('reason', 'last run: ' + (s.last_reason ?? '-'));
  put('job-now', s.job ? 'running: ' + s.job : '');
  renderRuns(s.runs || []);
}

// --- recent runs ---
let shownRuns = '';
// the list of recent runs: start time, job, length, result and log folder
function renderRuns(runs) {
  const key = JSON.stringify(runs);
  if (key === shownRuns) return;  // the state comes about 20 times a second, the list changes once per run
  shownRuns = key;
  const box = $('runs');
  box.textContent = runs.length ? '' : '-';
  for (const r of runs) {  // textContent only: names and results are not HTML
    const row = document.createElement('div');
    row.className = 'run';
    const head = document.createElement('div');
    head.textContent = `${r.started}  ${r.job}  ${fmt(r.seconds, 1)} s`;
    const result = document.createElement('div');
    result.className = 'run-result';
    result.textContent = r.result + (r.folder ? `  (${r.folder.split('/').pop()})` : '');
    row.append(head, result);
    box.append(row);
  }
}

// --- link: connected / stale / down ---
// the connection dot and text: live, stale or down
function setLink(kind, text) {
  $('conn-dot').className = 'dot ' + kind;
  put('conn', text);
}

// every 250 ms: marks the link stale after STALE_MS without a state, and updates the history times
function watchLink() {
  const age = Date.now() - lastMessage;
  put('age', lastMessage ? String(age) : '-');
  if (lastMessage && age > STALE_MS && $('conn-dot').classList.contains('live')) setLink('stale', 'no new state');
  renderHistory();
}

let events = null;

// opens the Server-Sent Events stream /events: one message per state
function connectEvents() {
  events = new EventSource('/events');
  events.onopen = () => {
    setLink('live', 'live');
    if (wasDown) setStream();
    wasDown = false;
  };
  events.onmessage = (e) => {
    lastMessage = Date.now();
    if (!$('conn-dot').classList.contains('live')) setLink('live', 'live');
    render(JSON.parse(e.data));
  };
  events.onerror = () => {  // EventSource reconnects by itself
    wasDown = true;
    setLink('down', 'disconnected, retrying');
  };
}

// --- video and buttons ---
// (re)loads the video, raw or with the overlay; the time parameter keeps the browser from reusing an old stream
function setStream() {
  $('cam').src = `/stream.mjpg?overlay=${$('overlay').checked ? 1 : 0}&t=${Date.now()}`;
}

// POSTs a JSON body to the cockpit and shows its answer or the error in the status line
async function send(path, body) {
  try {
    const res = await fetch(path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    });
    const answer = await res.json().catch(() => ({}));
    put('status', res.ok ? `${path.slice(1)}: ok` : `${path.slice(1)}: ${answer.error || 'HTTP ' + res.status}`);
  } catch (e) {
    put('status', `${path.slice(1)}: failed (${e.message})`);
  }
}

const stop = () => send('/stop');

// --- job choice ---
// shows the options of the chosen job and the setup hint for it
function showOptions() {
  const job = $('job').value;
  for (const el of document.querySelectorAll('.options')) el.hidden = el.dataset.job !== job;
  put('hint', HINTS[job === 'motion_test' ? $('test').value : job]);
}

function startBody() {  // the start request for the chosen job (cockpit.parse_start checks it)
  const job = $('job').value;
  if (job === 'drive') {
    const body = { job, mode: $('mode').value, seconds: Number($('seconds').value),
                   stop_only: $('cups').value === 'stop', pass_side: $('pass-side-choice').value };
    if ($('name').value.trim()) body.name = $('name').value.trim();
    return body;
  }
  if (job === 'motion_test') return { job, test: $('test').value, repeats: Number($('repeats').value) };
  return { job, label: $('label').value.trim(), pulses: Number($('pulses').value) };
}

$('cam').onerror = () => { if (!document.hidden) setTimeout(setStream, RETRY_MS); };
$('overlay').onchange = setStream;
$('start').onclick = () => send('/start', startBody());
$('job').onchange = showOptions;
$('test').onchange = showOptions;
$('stop').onclick = stop;
$('park').onclick = () => send('/park', { armed: !parkArmed });
const leaveBody = (start) => Object.assign(startBody(), { job: 'drive', start });  // the drive options, from the lot
$('leave-cw').onclick = () => { $('job').value = 'drive'; showOptions(); send('/start', leaveBody('lot_cw')); };
$('leave-ccw').onclick = () => { $('job').value = 'drive'; showOptions(); send('/start', leaveBody('lot_ccw')); };
$('repark').onclick = () => { $('job').value = 'drive'; showOptions(); send('/start', leaveBody('lot_park')); };
document.addEventListener('keydown', (e) => {  // Esc always stops; Space stops unless typing in a field
  const typing = ['INPUT', 'SELECT'].includes(document.activeElement.tagName);
  if (e.key === 'Escape' || (e.key === ' ' && !typing)) {
    e.preventDefault();
    stop();
  }
});

// a hidden tab closes its two long connections: the browser allows few per host, and STOP must get through
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    events.close();
    $('cam').removeAttribute('src');
    setLink('down', 'paused (tab hidden)');
  } else {
    connectEvents();
    setStream();
  }
});

drawStateMachine();
showOptions();
setStream();
connectEvents();
setInterval(watchLink, 250);
