# State machine (Task 6)

The code is `decision.py` (when to switch) and `control.py` (what each state does). This file and the code
describe the same machine: every version of `decision.py` matches this table and diagram. Constants are in
`config.py`.

The cockpit's "Park at next lot" arms parking. Armed, the lot near starts `PARKING`: on until beside the lot, one turn
to it in place at a steady speed, a small adjustment only if needed, a sideways correction only if the robot stands
off the lot's center line, drive in steering on the lot's middle, stop at the P. A run can start parked:
`LEAVE_PARKING` backs out straight and turns onto the lane, or parks again ("Park again").

## States

Priority 1 is the highest: when several conditions hold at once, the state with the higher priority wins.

| State | Priority | Entry condition | Action / control | Exit condition |
| :--- | :--- | :--- | :--- | :--- |
| `HALT` | 1 | the lane is not found by `LINE_RECOVERY`; in baseline runs (line recovery off) every exit that otherwise goes to `LINE_RECOVERY` (the lane lost 0.5 s, `RECOVER_TIMEOUT`, a swerve phase at its time limit, `LEAVE_TURN_MAX`); a band very close ahead during the arc; `PARKING` parked or failed; `LEAVE_PARKING` without the lane line in view within `LEAVE_BACK_MAX`; no lane at the start, battery low, camera frozen or Ctrl-C (in `drive.py`) | motors off, run ends, reason logged and shown in the cockpit | none (end of run) |
| `OBSTACLE_AVOIDANCE` | 2 | the cup mask's nearest red band in the way (abs(band x - lane_x) < `CUP_IN_LANE`, or abs(band x) < `CUP_DEAD_AHEAD` without needing the lane) is within `AVOID_CM` (28 cm; stop-only: `OBSTACLE_CM`, 40 cm) and the obstacle model sees a cup, for `OBSTACLE_FRAMES` steps. The distance comes from the band's size, `CUP_SIZE_CM` / sqrt(pixels), because the model's own distance is wrong with people behind the cup; the model recognizes the cup, the mask measures where it is. Also entered from `ROAD_RECOVERY` | swerve to the inside of the oval in phases (`AVOID_PHASES`); with the cup in a curve (curve model at the end of `brake`: gentle + sharp at least 0.5, abs(`curve_dir`) at least `DIRECTION_MIN_DIR`) always to the inside of that curve; a fixed `--pass-side` wins over both. The turns and the curve each end on a camera mark: `brake` reverse pulse `BRAKE`, then standing still, `AVOID_BRAKE` in all; `turn_out` turns in place toward the pass side (kick, then `TURN_SPEED`) until the cup has left the image sideways (last seen beyond `CUP_EDGE`); without a cup in view until the lane edge is `TURN_EARLY` before horizontal, or leaves the image after being within `TURN_LOST` of horizontal (about 90 degrees); `arc` curves around the cup (`ARC_WHEELS`) and goes straight on (`ARC_STRAIGHT`, action `pass`) while a band within `CUP_NEAR_CM` is in view on the side the curve bends to, and after `ARC_STRAIGHT_AFTER` once the minimum turn is reached or the cup stands in a curve; on a straight the arc ends only after `ARC_TURN_MIN` seconds of curving (about 90 degrees back; straight parts do not count) when the lane's border has been crossed (lowest tape row reached `TAPE_UNDER_ROW` after `ARC_MIN`, then back above `TAPE_PAST_ROW`), or the lane is found within `TURN_IN_CENTERED`, or the edge ahead is `ARC_EARLY` before horizontal or leaves the image (facing the lane), or earlier when the crossing has already brought the far border to the turn in row; with the cup in a curve bending toward the pass side (curve model at the end of `brake`: gentle + sharp at least 0.5, abs(`curve_dir`) at least `DIRECTION_MIN_DIR` toward the pass side) the road comes back early, so there is no `ARC_TURN_MIN`: border crossed, the lane found after `ARC_LANE_MIN`, or the edge ahead `ARC_EARLY` before horizontal after `ARC_MIN` (an edge leaving the image does not count: it is the near border under the nose); after the end mark straight on (action `pass`) so the turn in starts near the lane's middle: on a straight until the far border is as near as from the lane's middle (turn in row 140 to 175 of 224 by the far border's angle between `MIDDLE_ANGLES`, steep crossing early, flat late; `TAPE_MIDDLE_ROW` without an angle) or `ARC_PAST` (0.5 s, about 12 cm) after the border crossing at the latest; in a curve `ARC_PAST_CURVE` (0.2 s) after the crossing, and none when the far line is ahead; no wait when the crossing was longer ago; `turn_in` turns toward the pass side for at least `TURN_IN_MIN` until the lane is aligned and within `TURN_IN_CENTERED` (at once if the lane was out of view for a step and is found again), or the lane model is at `TURN_BACK_SURE` with the lane within `TURN_IN_CENTERED` and the curve model sees it bend the driving way; if the lane was seen in it and has then been out of view for `TURN_PAST` (after `TURN_IN_MIN`), `turn_back` turns the other way until the lane model is at `TURN_BACK_SURE` with the lane within `TURN_IN_CENTERED` (no two-line check). The lane-lost rule is ignored | `turn_in` or `turn_back` done -> `ROAD_RECOVERY`; a phase longer than its limit (`TURN_OUT_MAX`, `ARC_MAX`, `TURN_IN_MAX`, `TURN_BACK_MAX`) means its camera mark was not seen: `lane_gone()`, which enters `LINE_RECOVERY`, or `HALT` when line recovery is off (baseline runs); during `arc` a band within `ARC_STOP_CM` and within `ARC_STOP_X` of the middle -> `HALT` |
| `LINE_RECOVERY` | 2 | `lane_gone()`: the lane is lost while following (`LANE_LOST_TIMEOUT`, 0.5 s), `RECOVER_TIMEOUT` in `ROAD_RECOVERY`, a phase of the swerve at its time limit, or `LEAVE_TURN_MAX` in `LEAVE_PARKING`. Not in baseline runs (those go to `HALT`) | `find_lane.py`, from quick to thorough: (1) undo: the last 1.5 s of wheel commands backwards, only right after following, at most `UNDO_TRIES` in a row; (2) sweep: about 100 degrees to each side, first where the lane should be; (3) search in small steps with the motors off between them: one full turn looking for the lane (aligned, centered, lane model sure, tape close; or `situation.py` reads 'in lane' within `IN_LANE_CENTER` with the lane at most `IN_LANE_HEADING` off and the lane model at `UNDO_SURE`; confirmed over `CONFIRM_FRAMES`, right after following within `HEADING_WINDOW` of the start heading until the last round); not found: turn the shorter way to the nearest tape and drive across it, then the next round (`ROUNDS`); no forward pulse with a cup close ahead | lane found -> `ROAD_FOLLOWING` (the driving direction is kept); not found -> `HALT`; time up or stopped by hand -> run ends |
| `ROAD_RECOVERY` | 2 | swerve done (`turn_in` or `turn_back` found the lane) | lane seen: normal steering, which brings the robot back to the center (the swerve can end off-center); lane seen within `LANE_LOST_TIMEOUT`: held into the curve as in following (`Controller.hold`); lane not seen: slowly forward, turning gently away from the pass side (`RECOVER_SPEED`, `RECOVER_TURN`) | lane seen, aligned (lane mask: two lines about one lane width apart) and abs(lane_x) < `RECOVER_CENTERED` for `RECOVER_FRAMES` steps -> `ROAD_FOLLOWING` (a distant or crosswise lane does not count); a cup close ahead (as for `OBSTACLE_AVOIDANCE`) for `OBSTACLE_FRAMES` steps -> `OBSTACLE_AVOIDANCE` (a new swerve); `RECOVER_TIMEOUT` (4 s) -> `LINE_RECOVERY` (`HALT` in baseline runs) |
| `STOP` | 3 | required stop. Now: `--stop-only` and a close cup in the lane (as above, within `OBSTACLE_CM`) for `OBSTACLE_FRAMES` steps. Planned: STOP sign | `STOP_PHASES`: `brake` reverse pulse `BRAKE` (the motors coast at 0); `wait` motors off; once per stop `back`: slowly backwards (`BACKUP_SPEED`) while the nearest band is within `BACKUP_CM` (20 cm), until further than `BACKUP_TARGET_CM` or `BACKUP_MAX` | no red band within `OBSTACLE_CLEAR_CM` anywhere (the cup can hide the lane) and the lane visible (a hand in front of the camera hides both) for `OBSTACLE_CLEAR_FRAMES` steps -> `ROAD_FOLLOWING` |
| `SLOW_DOWN` | 4 | sharp curve ahead: p_sharp > `SLOW_DOWN_ENTER`; or the cup mask finds a cup in the way within `APPROACH_CM` (65 cm, the model is not asked), so the robot rolls on less after a stop; or armed and the lot seen (any distance), so the pass beside it starts slowly. Planned: intersection ahead | lane following, speed capped at `SPEED_SHARP` | p_sharp < `SLOW_DOWN_EXIT`, no cup within the approach distance and (armed) no lot seen -> `ROAD_FOLLOWING` |
| `ROAD_FOLLOWING` | 5 | start (lane seen), recovery done (`ROAD_RECOVERY`, `LINE_RECOVERY`), stop over, curve over, leaving the lot done, parking disarmed in the pass | lane following: PD steering with curve feedforward, speed from the curve model (Task 1) | see the entry conditions of the other states |
| `TURN_LEFT` / `TURN_RIGHT` | 3 | planned: intersection detected and LEFT / RIGHT sign seen before it | planned: slow down, enter the turn, reacquire the road | planned: lane found -> `ROAD_FOLLOWING` |
| `PARKING` | 3 | armed (cockpit button "Park at next lot", live during the run) and the lot near: the yellow mask (`park_mask.py`) finds tape on the floor, the park model says it is the lot (`PARK_VISIBLE_THRESHOLD`), and its lowest tape row is at `PARK_NEAR_ROW` or lower in the image, for `PARK_FRAMES` steps. Checked after the cup triggers. The lot's side (sign of its x) is the turn side | `PARK_PHASES`: `pass` lane following capped at `SPEED_SHARP` for `PARK_PASS[side]` seconds (beside the lot); `brake` reverse pulse, stand `AVOID_BRAKE`; `turn` one move in place toward the lot at a steady `PARK_TURN_SPEED` (after a kick) until the lane edge ahead is `PARK_TURN_EARLY` before horizontal or has just left the image (`edge_left_view`: last seen within `TURN_LOST` of horizontal, then gone or jumped by more than `TURN_JUMP`); `align` a small adjustment only if the edge is still more than `PARK_ALIGN_DEG` off (nudges, `PARK_NUDGE`, longer while they do not move it, at most `PARK_ALIGN_MAX`); `center` standing still, the offset from the lot's center line: the lot's middle (`park_mask.lot_middle`: halfway between the leftmost and rightmost lot tape in the rows where it spans the lot, median over the rows) minus `PARK_MID_PER_DEG` times the lane edge's angle; within `PARK_CENTERED`, or after `PARK_SLIDES` corrections -> `enter`, else a sideways correction: `slide_turn` nudges until the edge is `PARK_SLIDE_DEG` off horizontal, turned away from the side to go to; `slide` straight backwards for offset times `PARK_SLIDE_PER_X` / sin(angle) seconds (at most `PARK_SLIDE_MAX`), then a forward brake pulse; then `align` and `center` again; `enter` slowly forward (`PARK_SPEED`), steering `PARK_KM` times the lot's middle all the way in (at most `PARK_STEER_MAX`, on the outer wheel only, because the inner one would stall), straight on while the lot is not seen from side to side | `enter`: the top of the lot's tape (the P) at `PARK_STOP_TOP` and the park model sees the lot -> `HALT` 'parked'; lot out of view `PARK_LOST` or `PARK_ENTER_MAX` -> `HALT`; `turn` longer than `PARK_TURN_MAX` or the lot not in view after `align` (never in blind) -> `HALT`; no lane edge to turn by in `slide_turn` -> `center` without further corrections (never back up blind); the lot not in view in `center` -> `HALT`; disarmed in the pass -> `ROAD_FOLLOWING` (after the pass only a stop from the cockpit cancels); a cup within `AVOID_CM` or the lane lost 0.5 s in the pass -> `HALT` |
| `LEAVE_PARKING` | 3 | a drive run started with "Leave lot clockwise / anticlockwise" or "Park again" and the robot in the lot (`in_lot`: park model, lot tape down to `PARK_INSIDE_ROW`, no lane; else the run does not start) | `LEAVE_PHASES`: `back` straight backwards (`LEAVE_SPEED`, with the motor trim), steered on the lane line's angle once it is in view (`LEAVE_KA`, `LEAVE_LINE_ROW`); `align` a forward brake pulse (`BRAKE`), then nudges only if the lane line is more than `PARK_ALIGN_DEG` off; `turn` in place toward the driving direction (clockwise: right) at `TURN_BACK_SPEED`, from the first trace of the lane (`LEAVE_SLOW_HINT`) at `TURN_SPEED`; `square` nudges on `lane_x` (times `LEAVE_X_DEG`) only until lane following can take over (without the lane: onward while the near line is still ahead, else back). The driving direction is set from the button | `back`: the lane's near line came into view at the bottom and is up at `LEAVE_LANE_ROW` -> `align`; `LEAVE_BACK_MAX` -> `HALT`; `align` square -> `turn`, or with "Park again" -> `PARKING` in phase `center`; `turn`: lane model at `LEAVE_LANE_HINT` after `LEAVE_TURN_MIN` -> `square`; `LEAVE_TURN_MAX` -> `LINE_RECOVERY` (`HALT` in baseline runs); `square`: lane found within `LEAVE_ALIGN_X`, or `LEAVE_SQUARE_MAX` -> `ROAD_FOLLOWING` |

Rules that hold in every state:
- The pass side is the inside of the oval: the driving direction is decided once at the first sharp curve (5 steps
  in a row with p_sharp >= `DIRECTION_SHARP` and abs(curve_dir) >= `DIRECTION_MIN_DIR`, right = clockwise) and kept
  for the whole run; left until then; `--pass-side` fixes it. A cup in a curve is always passed on the inside of
  that curve.
- One state per frame: only the handler of the current state runs. States that last many frames (swerve, stop,
  parking, leaving) are sequences of phases; a phase ends on a camera measurement or on its time limit (no encoders).
- In `ROAD_FOLLOWING`, `SLOW_DOWN` and `STOP` the checks run in this order and the first hit returns: a close cup
  (swerve or stop), the lot (parking), the curve (`SLOW_DOWN`), the driving direction, the lane lost.
- A short lane gap (under 0.5 s) while following keeps steering without lane_x (`Controller.hold`).
- Every exit to `LINE_RECOVERY` goes through `lane_gone()`: `LINE_RECOVERY`, or `HALT` when line recovery is off
  (baseline runs).
- Entering `OBSTACLE_AVOIDANCE` or `STOP` resets the controller, so the robot starts slowly afterwards.
- Unarmed, the lot is only shown in the cockpit; the arming is cleared when a drive run ends (one park per press).

## Diagram

```mermaid
stateDiagram-v2
    [*] --> ROAD_FOLLOWING: lane seen at start
    ROAD_FOLLOWING --> SLOW_DOWN: sharp curve (p_sharp > 0.5) or cup in the lane within 65 cm
    SLOW_DOWN --> ROAD_FOLLOWING: curve over (p_sharp < 0.3) and no cup near
    ROAD_FOLLOWING --> OBSTACLE_AVOIDANCE: cup close and in the lane
    SLOW_DOWN --> OBSTACLE_AVOIDANCE: cup close and in the lane
    state OBSTACLE_AVOIDANCE {
        [*] --> brake
        brake --> turn_out: 0.3 s
        turn_out --> arc: cup left the image (without a cup: lane edge nearly horizontal or out of view)
        arc --> pass: cup in view on the curve's side, or after 2.9 s once turned about 90 degrees or with the cup in a curve
        pass --> arc: cup out of view
        arc --> turn_in: border crossed, lane found, or lane edge ahead nearly horizontal or out of view (on a straight only after about 90 degrees), then straight on until the far border is near (straight) or 0.2 s after the crossing (curve, an edge leaving the image does not end it there), on a straight at most 0.5 s after the crossing
        turn_in --> [*]: lane found (at once if it was lost once during the turn, else after TURN_IN_MIN)
        turn_in --> turn_back: lane seen, then out of view 0.5 s (turned past it)
        turn_back --> [*]: lane near the middle
    }
    OBSTACLE_AVOIDANCE --> ROAD_RECOVERY: turn_in or turn_back found the lane
    OBSTACLE_AVOIDANCE --> HALT: a band very close ahead in the curve
    ROAD_RECOVERY --> ROAD_FOLLOWING: lane centered and aligned for 5 steps
    ROAD_RECOVERY --> OBSTACLE_AVOIDANCE: cup still close ahead
    ROAD_RECOVERY --> LINE_RECOVERY: 4 s without the lane (HALT in baseline runs)
    ROAD_FOLLOWING --> LINE_RECOVERY: lane lost 0.5 s
    SLOW_DOWN --> LINE_RECOVERY: lane lost 0.5 s
    OBSTACLE_AVOIDANCE --> LINE_RECOVERY: a phase reaches its time limit (HALT in baseline runs)
    LINE_RECOVERY --> ROAD_FOLLOWING: lane found
    LINE_RECOVERY --> HALT: lane not found
    ROAD_FOLLOWING --> STOP: cup close (--stop-only)
    SLOW_DOWN --> STOP: cup close (--stop-only)
    STOP --> ROAD_FOLLOWING: cup gone
    ROAD_FOLLOWING --> HALT: baseline run, lane lost 0.5 s
    SLOW_DOWN --> HALT: baseline run, lane lost 0.5 s
    ROAD_FOLLOWING --> PARKING: armed and the lot near
    SLOW_DOWN --> PARKING: armed and the lot near
    state PARKING {
        [*] --> park_pass
        park_pass --> park_brake: PARK_PASS seconds of lane following
        park_brake --> park_turn: standing still
        park_turn --> park_align: lane edge ahead PARK_TURN_EARLY before horizontal or just out of view (in place, steady speed)
        park_align --> park_center: within PARK_ALIGN_DEG (nudges only if not)
        park_center --> park_enter: offset within PARK_CENTERED or PARK_SLIDES used
        park_center --> park_slide_turn: off the lot's center line
        park_slide_turn --> park_slide: edge PARK_SLIDE_DEG off, turned away from the side to go to
        park_slide --> park_align: backed up offset * PARK_SLIDE_PER_X / sin(angle) seconds
        park_enter --> [*]: top of the P at PARK_STOP_TOP
    }
    [*] --> LEAVE_PARKING: started in the lot
    state LEAVE_PARKING {
        [*] --> leave_back
        leave_back --> leave_align: lane line up at LEAVE_LANE_ROW (then a brake pulse)
        leave_align --> leave_turn: lane line square
        leave_turn --> leave_square: lane model at LEAVE_LANE_HINT
        leave_square --> [*]: lane found within LEAVE_ALIGN_X or LEAVE_SQUARE_MAX
    }
    LEAVE_PARKING --> ROAD_FOLLOWING: lane found
    LEAVE_PARKING --> PARKING: park again (backed out and squared up)
    LEAVE_PARKING --> LINE_RECOVERY: turn too long (HALT in baseline runs)
    LEAVE_PARKING --> HALT: the lane line did not come into view
    PARKING --> HALT: parked (or a cup close, lane lost in the pass, a mark not found)
    PARKING --> ROAD_FOLLOWING: disarmed in the pass
    HALT --> [*]
```

The phase states inside `PARKING` and `LEAVE_PARKING` carry the prefixes `park_` and `leave_` only to keep the diagram
ids unique; the phases in the code are `PARK_PHASES` (with `SLIDE_PHASES`) and `LEAVE_PHASES`.

Planned states (`TURN_LEFT`, `TURN_RIGHT`, `STOP` for a sign) are added to the diagram when they are
coded.
