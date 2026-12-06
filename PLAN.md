# Plan: from today's robot to the final challenge

Working plan toward `guide/GOAL.md`. Update it as work progresses: tick steps, add results, move the "Now" marker.
Decisions that come out of it go into `DECISIONS.md`. Every step follows CLAUDE.md 6.1 (propose, go, implement,
test, approval, commit). The weekly course rhythm (Thursday upload, Tuesday presentation with a demo) is in
`guide/WEEKLY.md`.

Version: 2026-10-26, draft 3 (no dates in the repo; order of section 6 approved, decision ORDER).

## 1. Where we are against the goal

| Milestone | Status | What exists | Gap |
| :--- | :--- | :--- | :--- |
| M1 Adaptive road following | **done** | lane model, curve model (5 classes), PD + gain scheduling + curve feedforward, curve-based speed; 60 s in both directions (`T1RUNS`, `FF2`); table `results/week1/task1_results.md` | `STEER2` (motor trim -0.01, smoothed D) still "revisit"; the table predates it |
| M2 Avoidance + recovery | **coded, not driven** | obstacle model v3, stop at a cup shown live (`DEMO1`), timed swerve + `ROAD_RECOVERY` (`AVOID1`) | track test; `PASS2` (no trigger in sharp curves) not in `decision.py` |
| M3 Signs | not started | nothing | signs are being bought |
| M4 Intersection | not started | nothing | intersection not taped yet |
| M5 Parking | **in progress** | yellow lot beside a straight; `park_mask.py` + park model (`PARK1`); cockpit "Park at next lot" and "Leave lot clockwise / anticlockwise"; `PARKING` and `LEAVE_PARKING` (`PARK2`-`PARK28`); full cycles both ways without help; centered and straight: square up, slide onto the lot's center line, drive in steering on the lot's middle; retry "Park again"; pale tape test for evening light; 2026-12-06 both ways and "Park again" about 95 % perfect (user) | stops about 1 cm short (P top 0.545-0.554, perfect 0.562-0.571); parking as the end of a full course run (`S13`) |
| M6 State machine | **partial** | `decision.py` with the guide's state names, `STATE_MACHINE.md` table + Mermaid (`SM1`) | structure differs from Guide #2 (section 2); TURN / PARKING / STOP-sign states missing |
| M7 ACC | not started | speed is already `min(curve speed, steering speed)` | second JetBot, lead detection, lead program, gap control |
| M8 Final + slides | not started | run logs, `tools/analyze_runs.py`, experiment records in `DECISIONS.md` | videos, slides, data summary, ZIP |

Only the signs and the second JetBot are bought or borrowed. **The intersection and the parking space are tape on
the floor: the team can build them now (S0).**

## 2. Architecture: today vs Guide #2

| Guide #2 asks for | Our code today | Change |
| :--- | :--- | :--- |
| one `update_state(state, road, obstacle, sign)` with a fixed priority order | `Decision.update`: priority spread over early returns and the `stop_only` branch | **A2:** one `update_state` as an if/elif chain in priority order, like the slide's pseudo code; counters and timers stay in the `Decision` object |
| only the current state's behavior runs: `<state>_step(...) -> (steering, speed)` | if/elif in `drive.py`, controller methods return wheel speeds | **A3:** one `<state>_step` per state in `control.py`, each returning `(steering, speed)` (a pivot is speed 0, steering +-0.35) |
| one `set_motor_commands(steering, speed)`, the only motor write | motors written in four places in `drive.py` (lines 122, 130, 134, 138); line 138 without the watchdog lock (`REVIEW2`) | **A4:** one function: clamp, motor trim, write under the lock. Negative wheel speeds stay allowed (pivots, reversing) |
| perception returns one result per model | `Perception.observe` returns one flat dict | **A1:** `road`, `obstacle`, `sign` results; done together with the sign model (S9), not as its own step |
| avoidance sub-phases `SLOW_DOWN -> TURNING -> PASSING -> RECOVERY` | three camera-ended phases `AVOID_PHASES` (`AVOID3`) | **A6:** name the phases after the guide in logs and docs |
| `ROAD_LOST -> ROAD_RECOVERY` | lane lost 0.5 s -> `HALT` | **A5, deferred to M4 and changes `AVOID1` / `SM1`:** only when turns need it. Search = pivot in place toward the side the lane was last seen, no forward motion, short timeout -> `HALT`. Driving forward blind is not safe (the lane model once said "visible 0.99" on distant tape, run `v3_ccw_3`) |

`STATE_MACHINE.md` stays hand-written next to the code (`SM1`); no generator script.

A2-A4 change no behavior. They come before the first new state (TURN, PARKING or STOP, whichever is first), so
each new state is one `<state>_step`, one branch in `update_state` and one table row.

## 3. Models: ML recognizes, scripts measure and decide

**Principle `HYBRID` (user, 2026-10-26):** combine models and Python scripts for better results. A model
recognizes (is there a lane, a cup, a sign; roughly where). Plain scripts measure exact geometry with the classical
color masks we already have (`lane_mask.py`, `cup_mask.py`) and run the maneuvers and the checks that end them. A
check that decides a state change uses a script measurement whenever one exists. First use: run `avoid_ccw_1`
(S1).

The same pipeline for every model, as for lane and cup: record sessions -> labels from a color mask or the session
settings -> spot check on review sheets -> train (`tools/train.py`, epoch picked by the error that matters) ->
TensorRT -> `tools/replay.py` before driving. Models only measure; every decision is a named constant and a branch in
`update_state`.

| Result | Network(s) | Outputs | Labels from | Used by |
| :--- | :--- | :--- | :--- | :--- |
| `road` | lane model + curve model (both exist; two networks per `D2`, a merged retrain risks an offset as in `LANE2`) | lane_visible, lane_x; curve class and direction | blue-tape mask | following, SLOW_DOWN, turn end, intersection (P2) |
| `obstacle` | obstacle model (exists; extended in M7) | cup visible / row / x; later lead visible / row / x | red-band mask; lead marker mask | AVOIDANCE, ACC |
| `sign` | sign model (new) | STOP / LEFT / RIGHT / NONE, sign x, sign size | class from the session (one sign type per session), position and size from a color mask | STOP, remembered turn |
| parking lines | mask first; a model on mask labels only if the mask fails | line offset, angle, distance to the end line | parking-line mask | PARKING |

Compute: the loop is about 46 ms with three models (curve and obstacle alternate). A fourth network shares the
slot, so the obstacle model would run every third frame. **Measure before building (S3)** and express debounce
counts in fresh model readings, not in control steps.

## 4. State machine target

Priority 1 = highest. "Interruptible by" answers the slide's "priority when multiple events occur".

| # | State | Entry | Action | Exit | Interruptible by | Milestone |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `HALT` | battery, camera frozen, Ctrl-C, timeouts, mission done | motors off, run ends | none | - | exists |
| 2 | `OBSTACLE_AVOIDANCE` | cup close and in the lane for N fresh readings, not in a sharp curve (`PASS2`) | timed swerve (phases A6) | time up -> `ROAD_RECOVERY` | HALT only (blind) | exists |
| 3 | `STOP` | STOP sign close for N readings, not the sign already stopped at (`STOP_IGNORE` s) | motors off `STOP_WAIT` s | time up -> `ROAD_FOLLOWING` (a remembered turn stays remembered) | HALT | M3 |
| 4 | `TURN_LEFT` / `TURN_RIGHT` | intersection reached with a remembered LEFT / RIGHT sign (until signs exist: direction from the command line) | timed entry, then steer on the lane | lane centered for N steps -> `ROAD_FOLLOWING`; timeout -> `HALT` | HALT only (timed part) | M4 |
| 5 | `PARKING` | parking lot seen and route done | approach, align, stop inside the lines; retry: reverse and approach again | inside -> `HALT` (done); `PARK_RETRIES` used -> `HALT` | HALT, cup (-> stop, not avoid) | M5 |
| 6 | `ROAD_RECOVERY` | after the swerve; lane lost (A5, M4) | after swerve: as today; lane lost: pivot toward the last lane side | lane centered for N steps -> `ROAD_FOLLOWING`; timeout -> `HALT` | HALT | exists |
| 7 | `SLOW_DOWN` | sharp curve, **or** turn sign remembered | lane following, speed capped | curve cause: p_sharp < exit threshold; sign cause: turn started, or `SIGN_MEMORY` s passed (the sign is forgotten) | rows 1-6 | exists, extended M4 |
| 8 | `ROAD_FOLLOWING` | default | lane following, `speed = min(curve_speed, safe_following_speed)` | other rows | rows 1-7 | exists, ACC in M7 |

Intersection cases (M4): no sign -> straight through; at the stem of a T there is no straight, so a sign is
required (no sign -> `HALT`); STOP and a turn sign at the same intersection -> stop first, then turn.

Start in the parking space: a fixed opening maneuver that ends on the lane, or a start state `LEAVE_PARKING`.
Decide with the parking layout (S13).

```mermaid
stateDiagram-v2
    [*] --> ROAD_FOLLOWING
    ROAD_FOLLOWING --> SLOW_DOWN: sharp curve / turn sign remembered
    SLOW_DOWN --> ROAD_FOLLOWING: curve over / sign forgotten
    SLOW_DOWN --> TURN_LEFT: intersection, LEFT remembered
    SLOW_DOWN --> TURN_RIGHT: intersection, RIGHT remembered
    TURN_LEFT --> ROAD_FOLLOWING: lane centered
    TURN_RIGHT --> ROAD_FOLLOWING: lane centered
    ROAD_FOLLOWING --> STOP: STOP sign close
    SLOW_DOWN --> STOP: STOP sign close
    STOP --> ROAD_FOLLOWING: waited STOP_WAIT
    ROAD_FOLLOWING --> OBSTACLE_AVOIDANCE: cup close in lane
    OBSTACLE_AVOIDANCE --> ROAD_RECOVERY: swerve done
    ROAD_RECOVERY --> ROAD_FOLLOWING: lane centered
    ROAD_RECOVERY --> HALT: timeout
    ROAD_FOLLOWING --> PARKING: parking lot, route done
    PARKING --> HALT: parked
    HALT --> [*]
```

(Target only; `notebooks/mini_av/STATE_MACHINE.md` shows what is built.)

## 5. Visualization

| What | Tool | When |
| :--- | :--- | :--- |
| V1 State table + Mermaid diagram in `STATE_MACHINE.md`, by hand (`SM1`) | GitHub renders it | with every state machine change |
| V2 Code architecture: modules, models, data flow, links to file and line | `diagrams-archify` architecture via `scripts/archify.sh`; candidate JSON + HTML in `diagrams/` | after A2-A4, at M6, for M8 |
| V3 State machine for the slides | `diagrams-archify` lifecycle from the V1 Mermaid | M6, M8 |
| V4 Slide figures (system flow, result charts) | `slop-diagrams`, built-in `dataviz` | M8 |

## 6. Steps

Each step needs the team's go and has a pass/fail test. [ ] open, [x] done. Record a video of every demo and every
step test from now on (slides).

**Now**

- [ ] **S0 Team (no code):** tape a T-intersection and a parking box on the track; ask the professor what the
  unknown course looks like (tape color, lane width, sign placement). Assign one slide topic per member.
- [ ] **S1 M2 track test.** First run `avoid_ccw_1` (2026-10-26, battery 11.0-11.2 V under load): the cup was
  detected, but (1) the turn-in after the pass pointed at the cup: the cup leaves the wide-angle image while still
  beside the front of the robot; (2) recovery turned the robot further toward the lane until it stood crosswise,
  and the lane model's lane_x near 0 on the crosswise tape ended recovery; then it drove off. Fixes (`AVOID2`,
  `HYBRID`): S1a below. Remaining S1 plan unchanged:
  - [x] **S1a** (implemented, offline tested, reviewed; not yet driven) pass phase ends only after the cup mask has not seen the cup on its side for `AVOID_PASS_CLEAR`
    (timeout -> HALT); swerve made symmetric (drive back in, turn parallel again); recovery steers on lane_x as
    before and ends only when the lane mask sees two lines one lane width apart. Pass offline: the crosswise frames of
    `avoid_ccw_1` are rejected, centered lap frames accepted (measured: 0 of the crosswise frames, 378 of 379
    centered lap frames); decision test with synthetic percepts; subagent review.
  - [x] **S1b** run `avoid_ccw_2` (2026-10-29, 12.09 V): 3 of 3 swerves ended in following, recovery under 1 s,
    but each timed turn was about 130 degrees (`MOVE2`), so the turn-in pointed back at the passed cup; the run
    ended by driving into a second JetBot standing on the lane (no JetBot detection before M7: keep other robots
    off the track). Swerve replaced (`AVOID3`, user): S1c.
  - [ ] **S1c** swerve as turn 90 degrees, curve around the cup, turn 90 degrees back (`AVOID3`).
    - [x] S1c1 camera-ended turns: spin test (`MOVE2`), `lane_mask.tape_angle`, `turn_test.py`: 5 of 5 turns
      at 90 degrees (user), 5 of 5 turns back found the lane.
    - [x] S1c2 the curve (`swerve_test.py`, no cup, robot on the center of the straight): turn out, curve right
      (`ARC_WHEELS` 0.37 / 0.30, ends when the lane edge ahead is horizontal again), turn back until `lane_found`.
      0.40 / 0.27 went only just past the inner edge; 0.37 / 0.30 is the width the user wants (curve 2.85 s).
      Open: the robot ended on the right side of the lane, almost on the outer tape (user); `lane_found` also
      fires mid-curve when the robot crosses back into the lane.
    - [x] S1c3 swerve phases in `decision.py` / `control.py` (brake 0.3 s, turn out, curve, turn back), offline
      tests (27 checks, replays of the track tests), subagent review (no bugs; time limits split, edge rule).
    - [x] S1c4 track runs 2026-10-29 and 2026-11-03 (team): 9 swerves, 5 back to following. All 4 that started
      with the cup 25-30 cm away by the cup mask (band row 101-105) passed. 3 of the 4 that started at 45-55 cm
      (band row 82-90) failed: the obstacle model's distance row was up to 28 rows too close when people and the
      flag stood behind the cup at the far end of the straight; once it was the other way (model about 45 cm,
      mask about 15 cm: stopped too late). The arc mark (lane edge ahead horizontal) only came on the straight
      where it was tuned. Separately, 4 of the 7 runs on 2026-11-03 lost the lane in the sharp ccw curve
      without a cup. Continued in S1d.
  - [ ] **S1d avoidance in every position** (plan 2026-11-04, after the team's two-cup runs). Principle (`HYBRID`):
    the model says a cup is there; the cup mask measures how far it is and whether it is inside the lane; the
    swerve always starts standing still at the same distance; where the lane gives no mark (curves) the marks
    refer to the cup. One step at a time, each with the user's go:
    - [x] S1d0 (offline) lane loss: the 4 runs of 2026-11-03 explained. 2 in the sharp ccw curve: hold kept a turn
      out of the curve, fixed (`GAP2`, replay only, needs the track). 1 a growing swing at the entry of the gentle
      curve at 0.39 (lane_x -0.11, +0.24, -0.40, +0.42), cause of the swing open. 1 the robot drove the lap
      backwards after an early swerve (turn_in accepted the lane facing backwards: S1d6).
    - [x] S1d1 (offline) distance from the cup mask (`OBST6`): the nearest red band within `CUP_IN_LANE` of lane_x,
      its lower edge row against `OBSTACLE_ROW` 94 (about 35 cm); band row and count are logged. The line-based
      in-lane check was dropped (cups on a lane line hide it). Offline: right at the survey's 20, 30, 50 cm; the 4
      good swerves start at the same moments, the 4 early ones not; no cup missed. Needs the track (S1d2).
    - [ ] S1d2 (track, `--stop-only`, no swerve) approach to a fixed distance (`OBST7`; 2026-11-05: 3 runs, stops at
      about 35-40 cm after one backup; driving on and cups 2-4 still to see). Simpler setup agreed: 4 cups, 30 cm
      ruler; the user and Claude teach the distances with `cup_distance.py` (next session). Original text: a cup in the lane within about
      60 cm slows the robot to `SPEED_SHARP` while it follows the lane; it stops when the band reaches the start
      row (about 30 cm); too close (under about 18 cm) it backs up slowly to the start row. Positions: start,
      middle and end of the straight, gentle and sharp curve, two cups 60 cm and 100 cm apart, one cup beside the
      lane. Pass: stops at 30 cm plus or minus 5 cm in 9 of 10 per position (ruler in the video), never for the
      cup beside the lane.
    - [x] S1e (2026-11-08) distances taught with `cup_learn.py` (`LEARN1`) in 5 places; distance from the band's size
      (`OBST9`). Code for the cup-referenced swerve and recognition (`AVOID4`, `OBST8`, parts
      of S1d4 and S1d6) is written and passes 51 offline checks; not yet driven, not committed until approved on the
      track.
    - [ ] S1f (2026-11-09) swerve and `LINE_RECOVERY` on the track with 3 cups (`AVOID4`, `LINE1`, `LINE2`): swerves come back to
      the road in most runs (`HANDOVER.md`); next: the nudge when the turn back fails at the border, then full laps with
      cups for the pass rate. Recovery from open floor still unreliable.
    - [ ] S1g (2026-11-18, user go) swerve fixes from the analysis of 48 recorded swerves (`HANDOVER.md`): driving direction
      from the first sharp curve, kept all run (`DIR1`); turn back that went past the lane turns the other way (`TURN1`);
      a cup still close ahead in `ROAD_RECOVERY` starts a new swerve (`RECOV2`). 99 offline checks pass; not driven yet.
      Track test: one run each way with cups, also a cup just before a curve. Pass: turn backs under 1 s or caught by
      `turn_back`, no cup hit, no lap driven backwards, direction right in the run's log.
    - [ ] S1h (2026-11-19, user: analyse and fix) after the first S1g track runs: curve turns about 90 degrees before it
      may end (`ARC1`), turn back accepts a curved lane bending the driving way (`TURN2`), cockpit live during the
      search (`WEB2`). 108 offline checks pass. Track: cockpit, motion test `arc` (about 90 degrees?), then runs
      with cups, one just before a curve.
    - [ ] S1i (2026-11-22, user go) from the first cockpit runs with cups: `ARC2` drive about 5 cm on after the
      curve before the turn in (robot rejoined on the lane's border); `ARC3` with the cup in a curve bending toward the
      pass side the curve ends on the marks from before `ARC1` (it drove across the curved road). 118 offline checks.
      Track: a cup on a straight (where in the lane does it rejoin?) and a cup in a curve, one run each way.
    - [ ] S1j (2026-11-22, user go) after the S1i track runs (`04-04-01`): `ARC4` the 5 cm on count from the border
      crossing (the second straight swerve went too far); `STEER3` calmer `ROAD_RECOVERY` (wiggle after the curve
      swerve); `SIT4` the search accepts the lane near its border (it turned 30 s while standing in the lane). 131
      offline checks. Track: cups on a straight and in a curve, one run each way; motion test `arc` for `ARC_TURN_MIN`.
    - [ ] S1d3 (track) the swerve from that fixed start on the straight, at its start, middle and end. Pass: 8 of 10
      back to following without touching the cup.
    - [ ] S1d4 (offline, then track) turn out referred to the cup: turn until the cup band reaches the image edge
      on the other side (the cup at about 90 degrees to the robot, the right start for a curve around it, also in
      a curve), stopped early by the measured delay like `TURN_EARLY`. Needs turn tests with a cup on the straight
      and in a gentle curve first. The tape angle stays as a cross-check on straights.
    - [ ] S1d5 (data first) curves: record swerves in a gentle curve and decide how the arc ends where the lane
      edge is curved: the lane found while crossing back into it (it fired mid-arc on the straight), or the turn
      measured from the sideways image shift (spin test: about 15 % error; the turn back fixes the rest with
      `lane_found`). Sharp curve: swerve if a mark proves reliable there, otherwise stop in front of the cup and
      wait (team decision).
    - [ ] S1d6 safety during the swerve: a cup band close ahead during the arc or the turn back (a second cup) stops
      the robot; the turn back must not accept the lane facing backwards (run 2026-11-03_04-52-58 drove the lap
      backwards after an early swerve). Pass: replay of the two-cup runs and of that run.
    - [ ] S1d7 clockwise lap (pass right, never driven): 10 swerves, pass 8 of 10. Then the M2 demo.
  Original S1: Cup on a straight, 60 s runs, about 10 swerves, tune the swerve constants. Pass: 8 of 10
  swerves end in `ROAD_FOLLOWING` without touching the robot. Same runs decide `STEER2` (keep if no lane loss).
  Then the M2 demo.
- [ ] **S2 PASS2** in `decision.py` (no cup trigger while the curve model says sharp). Pass: replay of cup sessions
  shows the same triggers on straights, none in sharp curves.
- [ ] **S3 Compute check:** load a fourth (untrained) TensorRT ResNet18 next to the three, motors off. Pass: loop
  time and free memory logged; decide the model schedule before S9.
- [ ] **S4 Restructure A2-A4 (+A6 names).** Pass: offline, recorded percepts through old and new `update_state`
  give the same state at every step; one 60 s run per direction and one avoid run match S1 within normal spread
  (`compare_runs.py`, moved from the USB stick into the repository first).
- [ ] **S5 V2 Archify architecture diagram.** Pass: Archify checks pass; the team can explain every box.
- [ ] **S6 Task 1 table refresh** with the S1 settings (slides).

**M5 Parking (as soon as the box is taped)**

- [ ] **S7 Parking survey:** line color, mask, where the box is relative to the road; decide the start maneuver.
- [ ] **S8 PARKING** state: approach, align, final stop, retry. Pass: 8 of 10 parkings fully inside the lines,
  measured offset from the box center in a table.

**M4 Intersection (as soon as it is taped; direction from the command line until signs exist)**

- [ ] **S9a Intersection survey + P2** (how to detect it).
- [ ] **S9b TURN_LEFT / TURN_RIGHT, straight-through, A5.** Pass: 10 turns each way and 5 straight passes, lane
  reacquired every time; lane removed after a turn -> stops within the timeout.

**M3 Signs (when they arrive)**

- [ ] **S10 Sign survey:** photos at 20 / 40 / 60 cm, both sides, sunlight and evening. Pass: 0 cup detections
  (cup mask and obstacle model) and no lane_x change on the sign photos; sign readable at the planned distance.
  Decide capture size or crop **before** recording.
- [ ] **S11 Sign data, labels, sign model, A1.** Task 3 "demonstrated recognition problem": measure the miss rate
  over distance (or light), make one change (data for the weak case, crop, or color jitter), measure again.
- [ ] **S12 STOP state + remembered turn.** Pass: 10 approaches stop every time, one stop per sign; remembered
  turn drives the S9b turn.

**M6 Integration**

- [ ] **S13 Combined course:** parking -> lap with cup, STOP, turn -> parking. Pass: 3 of 5 full runs without
  touching the robot. V1, V2, V3 updated; full state table.

**M7 ACC (when a second JetBot is available)**

- [ ] **S14 Lead JetBot program** (constant speed, scripted stop and restart) and marker (Q4).
- [ ] **S15 Lead detection:** obstacle model extended with lead visible / row / x.
- [ ] **S16 ACC:** gap -> safe following speed; stop below a stop gap, go above a larger go gap (hysteresis, the robot
  does not move below wheel speed 0.27); existing rate limits. Pass: the guide's tests (constant lead, lead stops,
  lead restarts, straight and curve) with gap and speed graphs, no stop-go oscillation.

**M8 Final**

- [ ] **S17 Robustness:** new sessions in changed light and positions through `tools/replay.py`; fix the weakest case.
- [ ] **S18 Slides** (one per member, `slop-prose` for text, V2-V4 figures), training/test data summary (why each
  dataset was added, what it fixed), graphs and tables, video, ZIP `StudentID_Name_mmddyyyy_DataMining.zip`.

## 7. Risks

| Risk | Check |
| :--- | :--- |
| Red STOP sign read as a cup: AVOIDANCE outranks STOP, the robot would swerve at the sign | S10: 0 cup detections on sign photos; else sign frames as negatives in obstacle training, or cups only below a row |
| Blue LEFT / RIGHT signs disturb the lane | S10 |
| Signs too small at 224x224 | S10, decided before recording |
| Unknown course uses other tape or lanes than our blue oval | S0 question to the professor; S17 |
| Fourth network: slower loop, less memory (low memory froze the camera, chair incident) | S3 |
| Timed maneuvers drift with the battery (no encoders, `MOVE1`) | short blind phases, every maneuver ends on the camera |
| Lane-lost recovery drives off the track | A5 only as a pivot without forward motion, short timeout |
| ACC stop-go oscillation from the speed dead band | hysteresis gaps (S16) |

## 8. Open questions

| ID | Question | Who |
| :--- | :--- | :--- |
| P2 | Intersection detection: road model output with mask labels (crossing line, lane widening), the sign as trigger at a fixed distance, or both | team, after S9a |
| Q3 | When do the signs and a second JetBot arrive; sign sizes and colors | team |
| Q4 | May the lead JetBot carry a marker (like the cup band)? | team / professor |
| Q5 | How does the robot know the route is done (laps, a sign, the parking lot seen)? | team, course rules |

## 9. Change log

| Date | Change |
| :--- | :--- |
| 2026-11-29 | `STEER4` (D term capped at 0.04 against the wobble at curve exits and rejoins); track anticlockwise run `03-07-23`: worst swing 0.29 (before 0.57); clockwise run `03-09-52` as calm as before or calmer (worst 0.32); offline 157 checks |
| 2026-11-29 | `ARC15` (`ARC14` for passing left too); track anticlockwise run `02-51-03`: user: all cups and recoveries perfect; offline 156 checks |
| 2026-11-29 | `ARC14` (passing right: turn in row by the crossing angle, 140 steep to 175 flat); track: curve cup good, straights short / too far; offline 155 checks |
| 2026-11-29 | `ARC13` (straights turn in at row 160; turn in ends when the lane is found again); track 7 of 7 swerves back, user: curve perfect, straights too far / odd turn; offline 154 checks |
| 2026-11-29 | `ARC12` (`ARC11` undone; long turns speed up; far border mark one step ahead); offline 153 checks |
| 2026-11-29 | `ARC11` (turns in place with the motor trim: the clockwise turn in rolled past the middle), `AVOID5` (swerve starts at 28 cm); track: clockwise with `ARC9` 4 of 5 swerves back on the lane, user: too far; offline 152 checks |
| 2026-11-29 | `ARC10` (`ARC_MIN` 1.5 s: the old border under the nose at 1.0 s read as the crossing); track: anticlockwise 9 of 10 swerves in the middle; offline 151 checks |
| 2026-11-26 | `ARC9` (swerve curve with the motor trim: passing right 0.29 / 0.39, as tight as passing left), `tape_row` in `steps.csv`; offline 149 checks, track tests follow |
| 2026-11-26 | `ARC8` part 2 (in a curve a lane edge leaving the image no longer ends the curve: it was the near border), `COCK3` (port 8080 opens at once, the robot side loads behind it); offline only, 148 checks |
| 2026-11-26 | `ARC8` (far border mark only on straights; in a curve 0.2 s after the crossing again); track: straights good with `ARC7`, curves too early; offline only, 147 checks |
| 2026-11-25 | `ARC7` (turn in when the far border comes as near as from the lane's middle, not after a time); offline only, 147 checks |
| 2026-11-22 | `ARC5` (straights: turn in 0.5 s after the border crossing), `ARC6` (sharper swerve curve 0.37 / 0.31, angle limits scaled); offline only, 141 checks |
| 2026-11-22 | `PASS3` (in a curve pass on its inside), `RECOV3` (lane gaps in ROAD_RECOVERY held into the curve), `STEER3` undone; offline only, 137 checks |
| 2026-11-22 | S1j `ARC4` (5 cm on counted from the border crossing), `STEER3` (calmer ROAD_RECOVERY), `SIT4` (search accepts the lane near its border), offline only, 131 checks |
| 2026-11-22 | S1i `ARC2` (5 cm on after the swerve curve), `ARC3` (cup in a curve: the curve ends on the earlier marks), offline only, 118 checks |
| 2026-11-22 | Cockpit as the entry point (`COCK1`): drive modes and options, motion tests, cup distance, run history (`COCK2`); overlay 30 fps in idle (`SPEED1`). Motion tests and the S1h track runs now start from the cockpit |
| 2026-11-19 | Code review: refactor `REF1`-`REF3`, repository structure `REPO1`, startup fix `FIX1` (offline checked, same behavior otherwise) |
| 2026-11-19 | S1h `ARC1`, `TURN2`, `WEB2` (offline only) |
| 2026-11-18 | S1g swerve fixes `DIR1`, `TURN1`, `RECOV2` (offline only) |
| 2026-11-18 | Web cockpit (`WEB1`): `scripts/dashboard.sh`, open http://192.168.0.174:8080. Tested in idle and two drive starts without a lane (motors off); not yet tested during a real drive (overlay CPU cost in the loop) |
| 2026-10-26 | Draft 1 |
| 2026-10-26 | Draft 2 after critical review (section 10) |
| 2026-10-26 | S1 first run failed; principle HYBRID; S1a fixes |
| 2026-10-26 | Draft 3: deadlines removed (user: not for the repo); order approved: S4 restructure before M3-M5 (`ORDER`) |
| 2026-10-29 | S1b run; turn rates measured (`MOVE2`); new swerve with camera-ended turns (`AVOID3`), S1c1 done |
| 2026-11-04 | S1c3 and S1c4 done: early triggers from the model's distance traced; plan S1d for avoidance in every position |
| 2026-11-04 | S1d0 lane losses explained, hold fix (`GAP2`); S1d1 cup distance from the mask (`OBST6`); both offline only |
| 2026-11-05 | S1d2 stop at a fixed distance on the track (`OBST7`); next: distance teaching, simpler and wider swerve |

## 10. Review of draft 1 (2026-10-26, independent reviewer agent)

Taken: intersection and parking are tape, build now (S0); if/elif
`update_state` instead of a transition table; no diagram generator (keeps `SM1`); A1 with the sign model; A5
deferred to M4 as a pivot search; "interruptible by" column, separate SLOW_DOWN exits, sign memory timeout,
straight-through and T-stem cases; compute check before the sign model; debounce in fresh readings; S10 with
numbers and the capture size decided before recording; ACC hysteresis and a lead program; videos from now on,
slide owners early; numeric pass criteria; `compare_runs.py` into the repository; `PASS2` gap; P1 settled by `D2`
and `LANE2`. Verified in the code: four motor writes in `drive.py`, one outside the watchdog lock.
Not taken: deadline as blocker plus cut list (user: no deadlines in the repo).
Partly taken: Task 3 framing. The slide asks to "use the data to solve a demonstrated recognition problem such
as distance", so data aimed at a measured weakness counts; S11 allows data, crop or jitter as the one change.
