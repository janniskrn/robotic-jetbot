# CLAUDE.md

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

## 5. Git Workflow

**Commit, pull, and push on your own. No need to ask.**

- Always work on `master` (the main branch). No feature branches.
- Run `git pull` before starting any work.
- Commit whenever it makes sense for the project: small, logical, self-contained steps.
- Push immediately after every commit. Never leave a commit unpushed.

## 6. Current Assignment: Mini Autonomous Vehicle Challenge

**Never implement anything without explicit permission.**

- The assignment is described in `guide/PROJECT_GUIDE_1.md` (JetBot Project Guide #1, a 6-week project).
- `guide/GOAL.md` analyzes all slides (Guide #1, Guide #2 state machine and pseudo code, state machine example) and
  says what they mean for our code. `PLAN.md` is the working plan toward that goal: update it as work progresses.
- Analysis, explanations, plans, and suggestions are fine. Writing or changing code or notebooks for a task needs the user's approval first.
- Propose the approach, wait for a clear "go", then implement only what was approved.
- Coding policy from the guide: reuse existing notebooks as building blocks only. Steering, speed control, avoidance, recovery, intersection, state machine, cruise control, and parking logic must be team-written.
- **Decisions are recorded in commit messages** (what was decided and why, with the test result), and the reason for a value or a rule stands in the code comment. `DECISIONS.md` was removed on 2026-12-02; its last version is in git history (`git show aec36fd:DECISIONS.md`). The latest session handover is `HANDOVER.md`. Never contradict an earlier decision without asking.

### 6.1 How We Work: Step by Step

We build the robot in small steps. Each step must be tested and approved before the next one starts.

1. **Propose** one small step: what it does, why, and how we will test it.
2. **Wait** for the user's "go".
3. **Implement** only that step, with minimal and easy code.
4. **Test** it on the robot (or explain exactly how the user can test it).
5. **Wait** for the user to approve the result. Never continue to the next step or task without approval.
6. **Commit and push** the approved step.

Code style:
- Minimal, simple code that is easy to read and easy to explain in the presentation.
- Short functions, clear names, a short comment where the "why" is not obvious. No clever tricks.
- Follow best practices (clean structure, no magic numbers hidden in code: put tuning values as named constants at the top).
- Keep perception, decision, and control clearly separated (required for the final program).
- Comments say what and why in one line, without decision IDs; the history of a value (runs, dates, counts) goes into the commit message.
- Remove code that a decision switched off, instead of keeping it behind a zero constant.
- A refactor keeps the behavior: check it with the offline checks and an old-vs-new replay on the logged runs.
- For every change, be ready to explain: problem → design → code change → test → result.

### 6.1b Where What Is

| Path | What |
| :--- | :--- |
| `notebooks/mini_av/` | The driving program: `drive.py` (main loop) -> `perception.py` -> `decision.py` (state machine) -> `control.py`; `config.py` holds every tuning value; `find_lane.py` is LINE_RECOVERY; `lane_mask.py`, `cup_mask.py`, `park_mask.py`, `situation.py` are the color-mask measurements |
| `notebooks/mini_av/tools/` | Labeling, training, TensorRT, replay, run analysis, motion tests, cup survey; run as `python3 tools/<name>.py` from `notebooks/mini_av` |
| `notebooks/mini_av/STATE_MACHINE.md` | State table and diagram; change it together with `decision.py` |
| `notebooks/mini_av/dashboard.py`, `cockpit.py`, `streamer.py`, `overlay_worker.py`, `web/` | Web cockpit on port 8080, the entry point for every run and test (6.1c): HTTP server, robot side, MJPEG video, overlay process, page. Runs always as the systemd service `jetbot-cockpit` (`scripts/jetbot-cockpit.service`, installed with `scripts/install_cockpit_service.sh`; log `journalctl -u jetbot-cockpit`); it owns the camera, so stop it (`sudo systemctl stop jetbot-cockpit`) before a notebook or script uses the camera, and start it again afterwards |
| `PLAN.md`, `HANDOVER.md`, `STORAGE.md` | Plan, latest handover, storage rules |
| `guide/` | Course material: project guides, `GOAL.md`, `WEEKLY.md` |
| `presentation/`, `diagrams/`, `design/`, `results/` | Presentations, diagrams, the look, result tables |
| `scripts/` | `stop_robot.sh` (the cockpit comes back idle after it), cockpit service files, `restart_camera.sh`, `archify.sh`, camera setup |
| `jetbot/`, `docker/`, other `notebooks/` folders | NVIDIA upstream: used as is, not changed |
| `archive/` | Old plans; do not update |
| `/home/jetbot/usb/` (not in git) | Data folder on the SD card (the USB stick is gone since 2026-12-02, the path stayed): `images/datasets/` (camera frames), `logs/` (run logs, session tools), `videos/` |
| `checks/test_avoid.py` | Offline checks of decision, control and recovery (replays logged runs and frames from the data folder); not in the submission ZIP |

How to run and check (inside the container `jetbot_jupyter`, which sees the repository as `/workspace/jetbot`):
- Drive and test: the web cockpit (always running, see 6.1c). Only for debugging, with the service stopped:
  `04_drive.ipynb` or
  `echo 'jetbot' | sudo -S -p '' docker exec -w /workspace/jetbot/notebooks/mini_av jetbot_jupyter python3 drive.py --name <name> --seconds 60`.
- Offline checks (host, no robot needed): `python3 -B checks/test_avoid.py notebooks/mini_av`; all must pass
  before a driving change is proposed for the track.

### 6.1c The Cockpit Is the Entry Point (COCK1)

- Every run, feature test and robot test is started, watched and stopped from the web cockpit, not from a
  terminal or a notebook. Results and stop reasons are read there too.
- A new driving feature or robot test is not finished until it can be started and controlled from the cockpit
  (mode, options, Start, Stop). Plan the cockpit part as part of the step.
- Programs that move the motors take the cockpit's camera, perception and stop event and report each step
  (like `drive.run(..., stop_event, on_step, perception, camera)`): one process owns the camera and the models.
- Stays outside the cockpit: offline tools (replay, labeling, analysis, offline checks) and heavy jobs (training,
  TensorRT), which need the service stopped (9b).
- Connect: `ssh -L 8080:localhost:8080 jetbot@<robot-ip>`, then `http://localhost:8080` (on the lab Wi-Fi also
  `http://<robot-ip>:8080`). Service: `sudo systemctl start|stop|restart jetbot-cockpit`,
  log `journalctl -u jetbot-cockpit -f`.

### 6.2 The Plan (Milestones)

Full details are in `guide/PROJECT_GUIDE_1.md`. The order of work is `PLAN.md` section 6 (decision `ORDER`): do not
start a step that is not next there without the user's go.

| Week | Task | Done when |
| :--- | :--- | :--- |
| 1 | **Task 1:** Adaptive Road Following | Stable steering via our own control layer; faster on straights, slower on sharp curves; tested on straight, gentle, and sharp curves |
| 1 | **Task 2:** Road Following + Collision Avoidance | `ROAD_FOLLOWING → AVOIDANCE → ROAD_RECOVERY → ROAD_FOLLOWING` without manual steering |
| 2 | **Task 3:** Traffic Sign Recognition | `STOP` / `LEFT` / `RIGHT` / `NONE` classifier; output goes to the decision layer, never directly to the motors |
| 2 | **Task 4:** Intersection Navigation | Slow down → enter turn → reacquire road → resume road following, based on the sign |
| 2 | **Task 5:** Parking | Starts in and returns to the parking space; stops fully inside the lines; has a retry behavior |
| 3 | **Task 6:** State Machine / Integration | One program, explicit state machine with the required states; each state has entry condition, action, exit condition, priority |
| 4 | **Task 7:** Adaptive Speed + ACC | `target_speed = min(curve_speed, safe_following_speed)`; smooth following, stopping, and restarting behind a lead JetBot |
| 5–6 | **Task 8:** Final Challenge + Presentation | Full autonomous run on the unknown course from parking to parking; slides, graphs, tables, ZIP submission |

Every week ends with a demonstration of that week's tasks.

### 6.3 Professor's Advice (Not Mandatory, Keep in Mind)

- **Use a lot of machine learning** in the project (e.g. learned perception for road, obstacles, signs, intersections, parking, the lead JetBot) where it makes sense.
- **Use a state machine.** Keep each version of the code together with its matching state machine (a diagram or table of states and transitions), so code and state machine always fit together.

## 7. Storage: Data in the Data Folder, Never in the Repository

- All images, datasets, run logs and videos go to the data folder `/home/jetbot/usb` on the SD card (it was a USB
  stick until 2026-12-02; the path stayed). Never into the repository. See `STORAGE.md`.
- Host path `/home/jetbot/usb/images/`, which Jupyter sees as `/workspace/usb/images/`.
- Any new image folder is a symlink into `usb/images/` (or an absolute `/workspace/usb/images/...` path).
- Model weights (`*.pth`) stay in `notebooks/mini_av/models/` (gitignored).

## 8. Sudo

- Running `sudo` on the robot is pre-approved: do it without asking.
- User `jetbot`, password `jetbot` (the JetBot image default). Use it as `echo 'jetbot' | sudo -S -p '' <command>`.
- Note: this repository is public on GitHub, so the password is public too. Do not reuse it anywhere else, and keep the robot off untrusted networks.

## 9. Battery

- Before any session that drives the motors, check the battery: `python3 ~/jetbot/notebooks/mini_av/battery.py`. Do not start below 11.4 V at rest (about 50 %), and check again between sessions.
- The robot browned out on 2026-09-20 after about 4 minutes of driving from 68 %.

## 9b. Driving Safety

- Never run a training or any other heavy job while the robot drives: low memory froze the camera and the robot drove blind into a chair (2026-09-20).
- The cockpit service keeps the models in memory (about 2 GB): stop it (`sudo systemctl stop jetbot-cockpit`) before a training, a TensorRT conversion or a diagram render, and start it again afterwards.
- Every program that drives the motors needs: battery guard, camera watchdog (stop after 0.5 s without a new frame), stop on Ctrl-C, motors stopped in `finally`.
- Emergency stop: `~/jetbot/scripts/stop_robot.sh`. Stop driving scripts with Ctrl-C (`pkill -INT`), never with a plain kill.

## 9c. Skills

- Project skills are in `.claude/skills/`, listed with their use in `.claude/SKILLS.md`: `slop-prose` or
  `slop-humanizer` for docs and slide text, `slop-diagrams` and `diagrams-archify` (via `scripts/archify.sh`)
  for diagrams, `systematic-debugging` and `verification-before-completion` for driving problems and approvals.

## 10. Never Use Emoji

- Never use emoji anywhere: chat responses, documentation, code, comments, notebooks, commit messages.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.
