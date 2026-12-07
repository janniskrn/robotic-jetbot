# Handover (2026-12-06, submission ready)

For the next Claude session. Read this, then `CLAUDE.md` (6.1b where what is). The older handovers follow below
this section and are unchanged.

**The team wants fast progress and simple solutions. Do not start the next step without the user's go.**

## Start here (2026-12-06): development closed, submission assembled

- **Development is closed** (tag `dev-final` = `bc23b06`). No driving, steering or parking changes any more. After
  the tag only comments, READMEs, the report and the deck changed; offline checks 173 of 173.
- **The submission** (`JetBot_Project_Guide_Final (rev1).docx` in the repository root) is complete in one folder,
  `/home/jetbot/usb/submission/`:

  | Guide item | File | Made from |
  | :- | :- | :- |
  | 1 PowerPoint with the video | `JetBot_final_presentation.pptx` (45 MB, video on slide 14, plays in PowerPoint) | `presentation/build_final.py` with `final_demo.mp4` present |
  | 2 Report with contribution statement | `JetBot_report.pdf` (13 pages; a PDF, the user's choice: the Word file had errors) | `report/REPORT.md` via pandoc and xelatex (`report/Human-todos.md`) |
  | 3 ZIP with code and models | `jetbot_mini_av_2026-12-06.zip` (159 MB, from `1bae347`, 4 `.pth`) | `scripts/build_submission.sh` |
  | 4 Video on its own | `JetBot_demonstration.mp4` (640x360, 2:04, 40 MB) | the team's recording |
  | 5 README | `README.md` (also inside the ZIP) | repository root |

  The old `jetbot_mini_av_2026-12-02.zip` moved to `/home/jetbot/usb/submission_old/`.
- **Video:** `/home/jetbot/usb/videos/final_demo.mp4`, the default of `DEMO_VIDEO` in `build_final.py`. It was
  committed once in `d8e3cfa` and taken out again in `47f1634` (`*.mp4` is gitignored, `STORAGE.md`).
- **The deck in git** (`presentation/final.pptx`, 5 MB) is the build without the video, with a placeholder on
  slide 14: the build with the video is only in the submission folder. `presentation/final.pdf` was removed: the
  team hands in the pptx. Never edit `final.pptx` by hand: a rebuild overwrites it. After a rebuild on the robot
  (the video is found, so it is embedded), copy the deck to the submission folder and restore the git version
  with `git checkout -- presentation/final.pptx`.
- **Rebuild after a change:** code or README -> `scripts/build_submission.sh` (it takes the last commit) and copy
  `README.md` again; `REPORT.md` -> pandoc to PDF, copy as `JetBot_report.pdf`; deck -> as above.
- **Contribution statement:** stays "we did all together" (the user's decision), although the guide asks to
  specify each member's tasks.

**Open:**

1. **Upload** the submission folder. The ZIP (159 MB) is over GitHub's 100 MB file limit and the robot has no
   git-lfs, so the folder cannot go into plain git; the user's fallback is their Google Drive folder, which needs
   an upload from their own account.
2. Not part of the final guide: weekly `results/week2`-`week5/summary.md` and `SPEAKING_week5.md` were never made.

# Handover (2026-12-05, final presentation)

## Start notes of 2026-12-05 (final presentation, superseded above)

The final submission guide is `JetBot_Project_Guide_Final (rev1).docx` in the repository root: PowerPoint slides
with the demo video embedded, a Word report with the contribution statement, a source ZIP, the mp4 and a README.
This session started on item 1, the PowerPoint deck.

**What exists:**

- `presentation/build_final.py` builds `presentation/final.pptx` (15 slides, 1280 x 720 px grid, about 5 MB). The
  look is the locked Tape theme (`design/THEME.md`), the same as the weekly decks `week1`-`week5`. Every slide
  has speaking notes in its notes field.
- Sources: text and numbers from `report/REPORT.md` (the team's own history of changes, written in an interview),
  figures from `report/images/fig_*.png` (white backgrounds are repainted in the slide's grey at build time), and
  photos and cockpit screenshots from `pictures-finals/` (`track.jpg`, `jetbot.jpg`, `parked.jpg`,
  `cockpit-cup.png`, `cockpit straight.png`).
- Slides: 1 cover, 2 objectives, 3 hardware and software, 4 three layers one loop, 5 the cockpit showed us why,
  6 four models, 7 Task 1 road following, 8 Task 2 avoidance, 9 line recovery, 10 parking, 11 state machine,
  12 safety, 13 results, 14 demo, 15 conclusions and contribution.
- Fonts: Arial Narrow (display) and Consolas (mono). Archivo Narrow cannot be embedded in a pptx; both fonts
  come with Office.
- The user's answers: the demo video comes later; photos from `pictures-finals/`; 12-15 slides; use `REPORT.md`
  and anything else in the repository that fits.

**Status:** built and checked by eye in a LibreOffice render (nothing overflows). The user has not reviewed
or approved the slides yet. The next step is their feedback, then changes in `build_final.py`. Never edit
`final.pptx` by hand: a rebuild overwrites it.

**Build on another computer** (Python 3, from the repository root):

```bash
pip install python-pptx pillow
python3 presentation/build_final.py
```

Preview without PowerPoint: `soffice --headless --convert-to pdf presentation/final.pptx`. LibreOffice has no
Arial Narrow, so it uses Liberation Sans Narrow, which has the same widths.

**Open:**

1. **Demo video (slide 14):** a placeholder for now. `DEMO_VIDEO` at the top of `build_final.py` points to
   `/home/jetbot/usb/videos/final_demo.mp4` on the robot (videos stay out of git, `STORAGE.md`). On another computer,
   point that constant at the local mp4 and rebuild; the script embeds it with the track photo as the poster.
   The video is also submitted on its own as an mp4.
2. **The user's review** of the 15 slides: wording, order, and whether the state machine diagram (slide 11, small
   labels) needs its own slide.
3. **The other submission items:** the Word report (`report/REPORT.md` -> `pandoc REPORT.md -o REPORT.docx`;
   its photo links still say `images/*.jpg`, but the photos are in `pictures-finals/`), the source and model ZIP
   (models are gitignored in `notebooks/mini_av/models/`, so the ZIP has to be built on the robot), and the
   README (done in commit `75e3ac9`).
4. **Not ours to touch:** uncommitted changes in `notebooks/mini_av/` (config, drive, lane_mask, logger,
   perception, motion_test, web, `tools/delay.py`) belong to another session's delay-test work. Leave them
   alone.

# Handover (2026-11-30, evening)

For the next Claude session. Read this, then `CLAUDE.md` (6.1b where what is, 6.1c the cockpit is the entry point),
`DECISIONS.md` (newest: PARK1-PARK28, STEER4, ARC15), `PLAN.md` (M5), `notebooks/mini_av/STATE_MACHINE.md`.

**The team wants fast progress and simple solutions. Do not start the next step without the user's go.**

## Start here (2026-11-30, parking; end of the day)

- Everything is on `master` and pushed; no other branches or worktrees.
- Parking (M5), all from the cockpit: "Park at next lot" (arms parking, also while driving), "Leave lot clockwise /
  anticlockwise" (a drive run that starts parked). Perception: `park_mask.py` (yellow tape against the floor around it)
  gates the park model (`PARK1`). States `PARKING` (pass, brake, one turn, small adjustment, enter holding the heading,
  stop at the top of the P) and `LEAVE_PARKING` (back out with a kick, steered on the lane line, brake pulse, square,
  turn onto the lane slowing near it, square along it, lane following). Decisions `PARK1`-`PARK28`.
- Last good full cycles (leave, lap, park) both ways: `park_cycle23_ccw`, `park_cycle24` (user: "parking almost
  perfect" before the last changes). The user's last notes, built but **not driven yet** (`PARK24`-`PARK28`):
  wobble (lot detection slowed the loop), parked twisted left, backs out too far, turn onto the lane about 100
  degrees, parking turn in one move plus a small adjustment, turn point too early.
- Next, with a charged robot and the room lights on: put it parked in the lot, run
  `bash /home/jetbot/usb/logs/session_tools_2026-11-30/cycle.sh <name> lot_cw` and `... lot_ccw`, let the user rate
  each; calibrate `PARK_TURN_EARLY` (14 degrees, steady 0.30 turn), `LEAVE_LANE_ROW` (0.95), `PARK_PASS`.
- Open: the lot in dim evening light (tape value under `VALUE_MIN` 140: lot lost, 'not in the parking lot');
  check the wobble on a plain drive run against `2026-11-30_03-09-52` (loop 0.056 s per step).
- Offline: `python3 -B /home/jetbot/usb/logs/session_tools_2026-11-30/park_check.py notebooks/mini_av` (parking and
  leaving phases on made-up percepts) and `checks/test_avoid.py` (157 checks). Run summaries: `park_summary.py`,
  `watch.py` in the same folder. Calibration photos of the perfect pose: `usb/images/park_calibration/`.

## Open for the next session (2026-11-30, end; improvements and debts only, no new topics)

1. **Drive `PARK24`-`PARK28`** (built, never driven): one cycle each way with the lights on, user rates; calibrate
   `PARK_TURN_EARLY`, `LEAVE_LANE_ROW`, `PARK_PASS`. Then check the wobble on a plain drive run against
   `2026-11-30_03-09-52` (loop 0.056 s per step).
2. **Parking retry is missing.** The guide asks for "failure/retry behavior" (Task 5) and `PLAN.md` row 5 still says
   "retry: reverse and approach again; `PARK_RETRIES`". `PARK26` removed the line-up with its retries, so every
   parking failure ends in `HALT`. Propose a retry (for example: back out as in `LEAVE_PARKING`, pass and try once
   more) and fix `PLAN.md` row 5 to match.
3. **Lot in dim light:** the tape's value drops under `park_mask.VALUE_MIN` 140 and the lot is lost
   (`park_cycle29`). Measure the tape in evening frames, then a lower or relative value threshold; maybe add dim
   frames to the park model's training (it was validated on two bright sessions only).
4. **Parking checks are not in the offline check:** `test_avoid.py` has 0 parking checks; they live in
   `session_tools_2026-11-30/park_check.py` (fixed to pass after `PARK26`). Merge them into `test_avoid.py`.
5. **Dead code from `PARK24`/`PARK26`:** `park_mask.find_lot` still computes the lot's middle (`MID_ROW`,
   `MID_WIDTH`), logged as `lot_middle`, but no decision uses it any more. Remove it (with the log column) or
   keep it on purpose as a measurement and say so in `DECISIONS.md`.
6. **Missed paperwork:** `results/` has only `week1`; the weekly `results/week<N>/summary.md` (`guide/WEEKLY.md`,
   Thursday upload) is missing for weeks 2-5. No speaking notes for the Week 5 deck (`SPEAKING_week5.md`).
7. **Week 5 deck frames** (`presentation/week5.html`, slide 5) come from `park_cycle24`, made before `PARK24`-`PARK28`:
   once item 1 passes, redraw them from a new run (`usb/images/presentation/week5/frames.py`, then
   `build_week5.py`, `print_week5.py`).
8. **Parking at the end of a full course** (`S13`) is still open in `PLAN.md`: so far only lot -> lap -> lot.

## Start notes of 2026-11-29 (swerve and wobble, done)

- Everything is committed and pushed on `master`; no other branches of ours, no worktrees. The skill
  `presentation-html` was removed by the user (`.claude/SKILLS.md`).
- Offline checks: `python3 -B checks/test_avoid.py notebooks/mini_av` -> 155 of 155 (X15-X18
  replay logged runs; they need the `tape_row` column, logged since `ARC9`).
- Every run and test starts in the cockpit (`http://<robot-ip>:8080`, service `jetbot-cockpit`, always on; `COCK3`:
  the port opens at once, the robot side loads behind it). Claude can start runs itself:
  `curl -X POST -H 'Content-Type: application/json' -d '{"job": "drive", "mode": "adaptive", "seconds": 60,
  "stop_only": false, "pass_side": "auto"}' localhost:8080/start` (check the battery and that the lane is seen first).
- Swerve state (user, clockwise, 3 cups: 2 on straights, 1 in the long curve, run `2026-11-30_02-39-43`): good turns
  around the cups, less wobble, all 8 swerves back on the lane. The way there (DECISIONS `ARC9`-`ARC14`, `AVOID5`):
  curve wheels with the motor trim (`ARC9`), crossing counts from 1.5 s (`ARC10`), turns in place equal again
  (`ARC11` undone), long turns speed up and the far border mark looks one step ahead (`ARC12`), turn in at row 160 and
  the turn in ends when the lane is found again (`ARC13`), passing right the turn in row follows the crossing angle
  (`ARC14`), the swerve starts at 28 cm (`AVOID5`).
- Next, with the user:
  1. Swerve done (user 2026-11-29: clockwise good, anticlockwise run `02-51-03` all cups and recoveries perfect).
  2. The wobble at curve exits and after rejoins: `STEER4` caps the D term at 0.04 (it was twice the P term and up to
     0.11 in the swings). Anticlockwise run `03-07-23`: worst swing 0.29 (before 0.57), 7 of 7 swerves ok; clockwise
     run `03-09-52`: worst 0.32, 7 of 7 ok. Done (user 2026-11-29). Measure swings with
     `usb/logs/session_tools_2026-11-29/exit_swing.py <log folder>`.
- Tools (USB `usb/logs/session_tools_2026-11-26/`): `rate.py` (one line per swerve: curve time to the crossing, turn
  in row, lane_x after), `rejoin_pos.py` (position in the lane after the rejoin from the frames), `sharp_exit.py`
  (swing after sharp curves), `yaw.py` (turn from the frames; too noisy, not used).
- Week 4 deck (`presentation/week4.html`, `week4.pdf`, 11 pages): simplified on 2026-11-22 (`DECK4`), quotes the
  current code. After a code change run `python3 /home/jetbot/usb/logs/session_tools_2026-11-22/check_week4_code.py
  presentation/week4.html notebooks/mini_av` (`check.py` does not check this deck's code rows), then
  `python3 presentation/print_week4.py`. Since `ARC7` the deck's `arc_done` code rows are out of date (15 rows);
  not updated yet (not asked).
- Analysis tools of this session (USB stick, `usb/logs/session_tools_2026-11-22/`): `seq.py` (states of a run),
  `detail.py` (steps in a time window), `wiggle.py` (lane swing after rejoins), `swerves.py` (one line per swerve), `swerve_frames.py` (saved
  frames of each swerve with tape row and angle; run from `notebooks/mini_av`), `check_week4_code.py`.
- Open choice for the user: the cockpit allows runs up to 600 s (`cockpit.MAX_SECONDS`); the review suggested 120 s.

## Session log 2026-11-22, evening

- The cockpit is the entry point for every run and test (`COCK1`, CLAUDE.md 6.1c). It starts drive runs (adaptive,
  baseline, no curve; seconds; cups avoid or stop; pass side; name), motion tests (`arc`, `turn`, `swerve`) and the cup
  distance survey, and lists the last 10 jobs with result and folder (`COCK2`). The tools keep their command line.
- Overlay: 30 fps in idle and while driving (was 15 and 5), drawn in its own process (`SPEED2`); `situation()`
  19 -> 7 ms with the same results (`SPEED1`).
- Tested live with the motors off only. Not yet seen: a drive run, a motion test, a cup distance run with pulses, and
  the overlay at 10 fps during a drive (watch the loop Hz in the cockpit: about 20).

- Then `ARC2` and `ARC3` (S1i, offline only, 118 checks): 5 cm on after the swerve curve; with the cup in a curve
  bending toward the pass side the curve ends on the earlier marks (the robot drove across the curved road).
  Next on the track: a cup on a straight and a cup in a curve, one run each way.
- Track run `04-04-01` (S1i), then `ARC4`, `STEER3`, `SIT4` (S1j, offline only, 131 checks): the 5 cm on count
  from the border crossing; calmer `ROAD_RECOVERY` (half P, 1 s handover, timeout only without the lane in view);
  the search accepts the lane near its border. Next: track runs with cups, and the motion test `arc` (is 3.0 s of
  curve about 90 degrees?).
- Track run `04-21-11`, then `PASS3` (a cup in a curve is always passed on its inside) and `RECOV3` (in
  `ROAD_RECOVERY` a short lane gap is held into the curve); `STEER3` undone (it kept the robot in `ROAD_RECOVERY`
  through a sharp curve, steering against it). 137 offline checks, not driven yet. The wiggle after a curve swerve
  is open again: measure it after the next runs (`usb/logs/session_tools_2026-11-22/wiggle.py`).
- Track run `04-44-53` (90 s clockwise, `PASS3` and `RECOV3`): 6 of 6 curve swerves on the inside, all back to
  following in under 0.7 s, no line recovery; swing after a rejoin 0.11-0.32 (once 0.42). Still to drive: a curve
  swerve counterclockwise. The week 4 deck has three new slides on this (5 to 7, 11 pages now).
- Then `ARC5` (on a straight the turn in starts 0.5 s after the border crossing: the robot rejoined at the edge in
  `04-48-35`) and `ARC6` (swerve curve 0.37 / 0.31, `ARC_TURN_MIN` 2.5 s, `ARC_STRAIGHT_AFTER` 2.9 s, `ARC_LANE_MIN`
  2.1 s). 141 offline checks, not driven yet. First on the track: motion test `arc` (about 90 degrees?), then cups on
  a straight and in a curve. The week 4 deck was updated afterwards (`DECK4`).

## Start notes of the morning (2026-11-22, superseded above)

- Everything is committed and pushed on `master`; no open branches or worktrees.
- Offline checks: `python3 -B checks/test_avoid.py notebooks/mini_av` -> 109 of 109.
- The cockpit runs as the service `jetbot-cockpit` at `http://<robot-ip>:8080` (live video 30 fps, state by
  Server-Sent Events). Stop it before notebooks, tools that use the camera, training or TensorRT.
- Not yet driven since 2026-11-19: the swerve fixes `ARC1`/`TURN2` (S1h), the refactor (`REF1`-`REF3`, same behavior
  offline) and the startup fix `FIX1`. Next on the track, with the user:
  1. Cockpit, job "motion test", `arc`: does the curve turn about 90 degrees? If not, scale `ARC_TURN_MIN`
     (config.py).
  2. Cockpit runs with cups, one just before a curve; judge S1h (swerve comes back on its own lane).
- Open choice for the user: the cockpit allows runs up to 600 s (`cockpit.MAX_SECONDS`); the review suggested 120 s.

## Update 2026-11-19, cockpit (WEB3, SVC1)

- The cockpit is a systemd service (`jetbot-cockpit`): always on at `http://<robot-ip>:8080`, restarted after any exit.
  It owns the camera: `sudo systemctl stop jetbot-cockpit` before notebooks 04/05 or a tool that uses the camera.
- Live state by Server-Sent Events (`/events`), video straight from the camera (`/stream.mjpg`, `?overlay=1`).
- Not driven yet with the new cockpit; a start without the lane in view returned 'no lane at start' as it should.

## Update 2026-11-19, later (code review and refactor REF1-3, REPO1, FIX1)

- Same driving behavior after the refactor (checked offline, see `DECISIONS.md` REF1/REF2), except `FIX1`: one
  weak first frame no longer ends the run. Not driven yet after the refactor: drive once with the cockpit before
  new changes.
- New places: tools in `notebooks/mini_av/tools/` (`python3 tools/<name>.py` from `notebooks/mini_av`), the course
  material in `guide/`, old plans in `archive/`, the video in `usb/videos/`. Map: `CLAUDE.md` section 6.1b.
- The ARC1 angle check is now `tools/motion_test.py arc` (was `calibrate_motion.py swerve_arc`).
- Older entries below name the old paths (`03_train.py`, `calibrate_motion.py`, `GOAL.md` at the root ...).
- Open: the class diagram (`diagrams/mini_av_class_diagram.*`) shows the old classes; `presentation/README.md`
  quotes the removed lane smoothing line of `control.py`.

## Update 2026-11-19 (first S1g track runs, fixes S1h, not driven yet)

- New-code runs `2026-11-19_05-18..05-21` (cockpit): 7 of 9 swerves back to following; `turn_back` never fired.
  The team saw the robot take the line on the other side; two runs were stopped during a curve around a cup; one turn back spun 2.2 s on a sure,
  centered but 'unaligned' lane in the sharp curve (`05-21-50`). The runs before 05-12 used the old code.
- Fixes (user: analyse and fix): `ARC1` curve turns about 90 degrees (3.0 s of curving, estimate) before it may end;
  `TURN2` turn back accepts a curved lane bending the driving way; `WEB2` cockpit live during `LINE_RECOVERY`.
  Replays: `TURN2` ends the `05-21-50` turn back after 1.1 s. 108 offline checks.
- First on the track: `calibrate_motion.py swerve_arc` (in the container), the team measures the angle; if not about
  90 degrees, scale `ARC_TURN_MIN`. Then runs with cups. Each new program run needs a direction: a cup before the
  first sharp curve is passed on the left.

## Update 2026-11-18 (swerve analysis and fixes, S1g, not driven yet)

- Analysis of 48 recorded swerves (11-09 to 11-17): the swerve code did not change since 11-09; the failures are the
  same kind as then. (1) The turn back spins past the lane in 14 of 48 (1.4-2.2 s), 11 of them failed: lane taken
  backwards (`05-18-09`: swerved around the passed cup again) or `LINE_RECOVERY` after `TURN_IN_MAX` with a 30 s
  search (the "lost lane during the swerve"). (2) The curve sometimes ends before the cup is passed; `ROAD_RECOVERY`
  ignored cups and the robot hit it (`05-22-28` knocked it over, then followed a far line off the track). (3) The lane
  losses in the sharp curve right after rejoining were 2 of 3 caused by (2).
- Fixes (user go for all three, offline only, 99 checks in `checks/test_avoid.py`): `DIR1` direction from the first
  sharp curve, kept all run; `TURN1` turn the other way after going past the lane; `RECOV2` new swerve when a cup is
  still close in `ROAD_RECOVERY`. Offline tools: `usb/logs/session_tools_2026-11-18/`.
- Next on the track: one run each way with cups, also a cup just before a curve (PLAN S1g). Look at the `phase`
  column for `turn_back`. The direction is not logged per step (drive.py unchanged); the turn-out wheel signs show
  the pass side.
- Seen, not fixed (no go yet): `05-23-54` stopped at once with "lane lost": the start waits for one frame with the
  lane, but `Decision.lane_seen` stays False, so a weak next frame (0.46) halts. Two-line fix, probably the "start
  from 04_drive did not work". The class diagram still shows `curve_sum`.

## Update 2026-11-16 (robot charging, camera-free work)

- The team's `04_drive.ipynb` runs of 2026-11-10 were fine as a program (newest code, all swerves came back); they
  looked broken because the line recovery searched 25-40 s after lane losses in curves, rejecting the lane (two-line
  check fails in curves). Fix `SIT2`: the recovery also accepts `situation.py` reading 'in lane' near the center
  (offline: 13 of 18 recorded recoveries would find the lane instead of 6). The undo worked twice on the track (about 2 s).
- `05_camera_check.ipynb` now shows the found lines and the zone live (`SIT3`). JPEG hides the faint far lines even at
  quality 100, so recovery stops are saved as PNG; drive recordings stay JPEG.
- Next with the robot: the team checks the zone live by moving the robot around the track; then a drive run to see the
  new recovery acceptance. Open: two lines both leaning the same way (robot at a sharp angle to the lane) are not
  paired (spot 2 of the resolution test); step 2, the short memory, and the `REJOIN` state.

## Update 2026-11-11 (SIT1: where the robot is, professor's "broader picture")

- `situation.py` (committed as work in progress, not used by driving yet): traces the tape over the whole floor part
  of the image, near and far, pairs two lines into a lane; zone (in lane, on a line, lane to the left/right, line ahead,
  one line only, no lane), lane center, lane direction. Check: 98 % of 984 recorded frames with a sure, aligned lane read
  "in lane". Team review of 100 JPEG frames: 82 right (pass 90); most misses were faint far lines.
- Resolution test (3 spots, `usb/images/situation_res_test/compare.jpg`): 448 or 616 pixels add little; the JPEG
  compression of our recordings hides the faint far lines. The robot itself works on uncompressed frames, so it
  should do better live than the review showed (only 3 spots, to confirm).
- Proposed, no go yet: (1) keep 224; (2) draw the lines and zone live in `05_camera_check.ipynb` so the team checks it
  on the track; (3) save test recordings as PNG; then step 2, the short memory, and the `REJOIN` state.
- New: `05_camera_check.ipynb` (live camera next to the spot pictures). Tools: `usb/logs/session_tools_2026-11-11/`.
- Still open from before: the team reported the start from `04_drive.ipynb` did not work; not analysed yet.

## Where we are (commit `092b97d`, all pushed; only the widget ID in `04_drive.ipynb` is left uncommitted on purpose)

- **Cup distance:** from the red band's size, cm = 405 / sqrt(pixels) (`OBST9`), learned with `cup_learn.py` in 5 places.
  Approach 65, trigger 40, clear 60 cm. The row depends on place and camera tilt; a band cut off by the lower image
  edge counts as 0 cm.
- **Models on single frames** (`usb/logs/models_on_frames_2026-11-08.csv`): cup found in 96-99 % of the frames up to 50 cm,
  71 % at 60-73 cm, false alarms 0.4 %. The lane model loses the lane close to a cup (45 % at 18-25 cm).
- **Swerve (`AVOID4`):** brake, turn out until the cup leaves the image, curve (`ARC_WHEELS` 0.36 / 0.31) straight on
  while the cup is in view on its side, ends when the lane's border was crossed or the lane is found; straight on after
  3.5 s; turn back. Track, 3 cups: 11 of 12 swerves (runs `avoid4_7..9`, `line1_1`), 14 of 18 (`line2_1`, `_3`, `_4`, `_5`),
  then 2 of 3 with the crossing rule (`line3_1`, too few to judge). Whether cups were touched was not observed.
- **`LINE_RECOVERY` (`LINE1`, `LINE2`, `find_lane.py`):** undo (1.5 s of wheel commands backwards), sweep (about 100
  degrees each way), search (one turn, nearest tape, drive across it). Search stops with the Stop button and the time
  limit; no forward pulse without tape in view.
- **Offline test:** `checks/test_avoid.py`, 82 checks (`python3 -B test_avoid.py ~/jetbot/notebooks/mini_av`), not in the repo.
  Test helpers of this session: `usb/logs/session_tools_2026-11-08/` (`go.sh`, `find.sh` have paths of the old scratchpad).

## Open problems, in the order to work on them

1. **Turn back fails at the border (proposed, no go yet):** when `turn_in` times out the robot often stands right at the
   lane (run `line3_1`: lane 0.49, aligned, tape under the nose), and the search then turns away and loses it. Proposal:
   a small forward nudge and a new look before the long search; test on the failed runs, then full laps with cups.
2. **Search from open floor is unreliable:** 2 of 3 standalone runs found the lane (22 and 113 stops); during `line3_1` it
   found nothing in 100 s and drove to the wall (the no-tape rule came after that; not re-tested). The camera does not
   see walls or chairs.
3. **Undo:** tested on purpose once (back at lane 0.63, then the sweep found it in 2.5 s; a 2.1 s drive-off needed the
   search). Relaxed afterwards (1.5 s, `UNDO_SURE` 0.6), not re-tested. No natural lane loss has reached it yet.
4. **Lane loss in curves** while following: 8 of 8 losses in curves (5 sharp, 3 gentle), about 15 cm after the last good reading.
5. **Cups just past a curve** count as in the lane late: triggers at 21-25 cm instead of about 37.
6. Recovery without following keeps no heading, so the robot can end up driving the lap the other way (the pass side is
   then measured anew; clockwise swerves worked in `line1_1`, `line2_1`).

## Practical notes

- Each new camera program needs `scripts/restart_camera.sh` first or Argus hangs (it restarts Jupyter too); once "camera frozen" at a start, a retry worked.
- Battery: 11.52 V at the end, charging. Check before driving; limit 11.4 V at rest.
- Tighten the camera mount: the tilt moved 2-4 rows since September.
- Do not match the 4 Hz frames to log times to judge the models: that gave a false "model blind beyond 40 cm". Run the models on the single frames.

## Where we are

- Task 1 works; a lane-gap fix for the sharp ccw curve (`GAP2`) is in, not yet confirmed on the track.
- Task 2: the cup's distance comes from the cup mask (`OBST6`). Stop-only mode with slow approach, brake pulse and one
  backup (`OBST7`) stops in front of the cup at about 35-40 cm (3 runs, `stop_s1d2_1..3`). Driving on after the cup is
  lifted (needs the lane in sight) is coded but not yet seen on the track.
- The swerve (`AVOID3`: brake, turn 90 degrees, curve, turn back) works on the straight it was tuned on and fails
  elsewhere: its camera marks need a straight lane edge.
- Offline test (34 checks): `/home/jetbot/usb/logs/test_avoid.py` (USB stick, not in the repo; run with `python3 -B test_avoid.py ~/jetbot/notebooks/mini_av`).

## Next steps (agreed with the user 2026-11-05)

1. Teach the distances: the user places the robot 20, 30, 40, 50, 60 cm before a cup on the straight and 30, 40 cm in
   the gentle curve; `notebooks/mini_av/cup_distance.py <cm> [label]` takes the picture (motors off); build a cm table.
2. Simpler, wider swerve: stop at the fixed distance, turn 90 degrees, a wider curve (about 1.4 times) until
   `lane_found`, then lane following (no turn back on the spot); offline tests, then the track: straight, then curve.
3. Open: the growing swing at the gentle-curve entry (run 2026-11-03_04-51-54); the clockwise lap (pass right).

## Session 3 (2026-10-01) in short

- **Obstacle model done (OBST2, OBST3):** outputs `cup_visible`, `cup_row`, `cup_x`; 7 cup sessions (396 frames
  with a cup); 0 false alarms on laps without cups; near the trigger it reads 3-13 rows too close.
- **Step 5.2 (stop at a cup) built:** mode BLOCKED in `decision.py` (trigger band row 88, clear below row 80,
  debounce 4 steps, obstacle model alternating with the curve model). Only one stop run so far (`stop_cups_1`,
  with the older trigger row 98: stopped at 10-12 cm, released once too early; both fixed, not yet re-tested).
- **Steering swung more than in session 2, with the same code** (A/B test with the old code, AB1). Not the third
  model, not loop timing, not camera lag (measured 115-160 ms, constant). Speed 0.37 and KP 0.12 did not help and
  were reverted. Committed under test (STEER2): motor trim -0.01 and a smoothed D term: calmer steering and less
  offset, but the swing after the sharp curve still grows during a run. Verify in both directions first.
- `auto_record.py` now waits for the lane before moving (a forgotten lens cap gave pure noise, and the cup mask saw
  cups in it). Noise session renamed to `test_lenscap`.
- Diagnostic scripts on the USB stick: `usb/logs/lag_test.py` (camera lag under model load),
  `usb/logs/compare_runs.py <run names>` (direction, offset, jerkiness, swing after the sharp curve).

## Next steps (each needs the team's go)

1. Camera check (above). Then 60 s cw and 60 s ccw without cups with STEER2; compare with
   `python3 /home/jetbot/usb/logs/compare_runs.py v3_cw_1 v5_trim_dsmooth_1 <new runs>`.
   Keep STEER2 if the steering is calmer and no lane is lost; the team's eyes decide.
2. Stop test 5.2: cups in the middle of both straights, 10 approaches, the team lifts each cup away; then 3 laps
   without cups (no false stop). Measure the stop distance (settled cup row).
3. 5.3 AVOID / RECOVER: mode table first (open items in `DECISIONS.md`); the cup must be in the lane
   (compare `cup_x` with the lane), RECOVER must not accept a distant lane (false "lane visible", session 2).
4. Later: obstacle model retrained with a right-shifted cup session in training; Task 1 comparison table.

## State from session 2 (still valid unless noted above)

- **Task 1 works in both directions.** Counterclockwise: 5 sharp curves in a row (run `v3_ccw_4`, 58 s, ended by
  a test cup the team put on the road). Clockwise: 60 s without a lane loss (`v3_cw_1`). Logs in `usb/logs/`.
- **What fixed the sharp ccw curve** (DATA2, CURVE3, FF2):
  1. The curve model has 5 classes (straight, gentle/sharp left/right); `perception.py` gives `curve_dir`
     (-1 left .. 1 right), and the feedforward takes its direction from it instead of from lane_x.
  2. `FEEDFORWARD_SHARP` 0.07 -> 0.04 (with the steady direction 0.07 turned in early and cut over the inner line).
  3. No feedforward once lane_x shows the robot more than 0.10 inside the curve (`FEEDFORWARD_MAX_INSIDE`).
  4. During the 0.5 s lane-lost grace time `Controller.hold` keeps turning into the curve (unless already inside).
- **Lane model unchanged** (2026-09-20). A retrain on all data had a constant offset (+0.025..+0.037) and is not
  used (LANE2, kept in `models/old/`). Old models are backed up in `notebooks/mini_av/models/old/`.
- **`replay.py`** measures models offline per section and direction (hard-case set: the unlabeled runs
  `drive_v2_adaptive_a/_b` plus `lap_ccw4`, `lap_cw3`). Use it before every driving test.

## Lessons from this session

- The single-row lane_x carries no heading: at the sharp curve's exit it reads slightly right both when the robot
  is inside and when it runs wide, and the mask labels say the same. More lane_x data cannot fix that.
- **Frames alone did not tell inside from wide; the person watching did.** Ask the team what they saw before
  tuning. Claude misread two runs from the images.
- Change one thing per driving test; each lane loss costs a human trip.

## Task 2: obstacle recognition (OBST1)

- Obstacles: white paper cups (about 8 cm) with a red tape band all around; all cups, also for the demo.
- `cup_mask.py` finds the band (hue 165-180 and 0-4; 0 false cups in 6298 recorded frames). Band lower edge:
  20 cm row 109, 30 cm row 98, 50 cm row 84 (snapshots in `usb/images/obstacle_survey/`).
- `auto_record.py --cup-stop` follows the lane with the blue mask, stops at a cup, turns around and drives to the
  next one. First session `2026-09-28_06-13-18_cups_a` (60 s): 4 approaches, all stopped, but at about 12 cm
  instead of 20 (camera lag), and only about 3 "blocked" frames per approach.

## Next steps (each needs the team's go)

1. **Proposed, not approved yet:** `CUP_STOP_ROW` 109 -> 104 (stop at about 20 cm) and record at 8 Hz in cup mode.
2. **Record** 6 x 90 s: cups centered on both straights (2 sessions), shifted left/right in the lane (2), one in the
   gentle curve (1), new positions (1). Target 300+ "blocked" frames. Team moves the cups between sessions.
3. **Labels (4c):** blocked from band row 98 (30 cm) with the cup in the lane, free above about row 90 or no cup,
   frames between left out; review sheets. Add an `obstacle` label to `02_auto_label.py`.
4. **Train the obstacle model (4d)**, check false alarms per lap with laps without cups, then Phase 5 (AVOID /
   RECOVER, `WEEK1_PLAN.md`, open items in `DECISIONS.md`).
5. **Known risk for RECOVER:** off the track the lane model reported "lane visible 0.99" on the distant tape and
   the robot drove on for about 4 s (run `v3_ccw_3`). Recovery must require the lane near the center, and the lane
   model needs negative frames (lane far away or sideways).
6. Later: repeat the Task 1 comparison (baseline, nocurve, adaptive, both directions) with `analyze_runs.py`.

## How to run things (on the robot, from `~/jetbot`)

| What | Command |
| :--- | :--- |
| Battery | `python3 notebooks/mini_av/battery.py` (valid with the charger unplugged; 11.90 V at the end of this session) |
| Emergency stop | `scripts/stop_robot.sh` |
| Camera broken ("(Argus) Error") | `scripts/restart_camera.sh` |
| Drive (in the container) | `echo 'jetbot' \| sudo -S -p '' docker exec -w /workspace/jetbot/notebooks/mini_av jetbot_jupyter python3 drive.py --name NAME --seconds 60` |
| Record cup approaches | same prefix, `python3 auto_record.py --name cups_b --seconds 90 --cup-stop` |
| Replay models offline | same prefix, `python3 replay.py v2_adaptive lap_ccw4 lap_cw3` (`--per-frame` for details) |
| Label | host: `cd notebooks/mini_av && python3 02_auto_label.py /home/jetbot/usb/images/datasets/<session>/` |
| Train | container, detached: `docker exec -d ... bash -c "python3 -u 03_train.py --task curve --val lap_ccw4 --val lap_cw3 --epochs 8 > /workspace/usb/logs/<name>.log 2>&1; echo FINISHED >> ..."` (`-u`, or the log stays empty until the end) |
| TensorRT (after every training) | container: `python3 03_convert_trt.py --task curve` |

- The models folder is owned by root: use sudo to copy or move model files.
- Scripts for the container cannot be read from the host's scratchpad: pipe them in with
  `echo 'jetbot' | sudo -S -p '' -v && sudo -n docker exec -i jetbot_jupyter python3 - < script.py`.
- Never train while the robot drives; check the battery before motor sessions (below 11.4 V charge).
