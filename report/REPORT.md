---
title: "JetBot Mini Autonomous Vehicle"
subtitle: "Project Report"
author:
  - Niklas Jannis Korn
  - Aleksandr Avdeev
date: "Robotics, JCFS, Prof. Ryu KiL Hyen, 2026-12-07"
---

# 1. Project Objectives

The goal of the project was a small autonomous vehicle on a taped course: a Waveshare JetBot that follows a lane,
reacts to obstacles and parks, with all decisions made by our own program.

We set the scope of our version to four of the course tasks:

- **Adaptive road following (Task 1):** stable steering through our own control layer, faster on straights and
  slower in sharp curves.
- **Collision avoidance with recovery (Task 2):** drive around a cup in the lane and return to the lane without
  manual help (`ROAD_FOLLOWING -> OBSTACLE_AVOIDANCE -> ROAD_RECOVERY -> ROAD_FOLLOWING`).
- **Parking (Task 5):** park in a marked lot and drive out of it again, in both driving directions.
- **State machine (Task 6):** one program with explicit states, each with entry condition, action, exit condition
  and priority.

Traffic signs, intersections and adaptive cruise control (Tasks 3, 4 and 7) are not part of this version.

The course is an oval of two parallel blue tape lines on a light floor: a straight, a long gentle curve, a second
straight and a sharp curve. Obstacles are white paper cups with a red tape band. The parking lot is taped in yellow
beside one straight, with a "P" at its far end.

![The track from above](images/track.jpg)

# 2. Hardware and Software Configuration

| Part | Details |
| :--- | :--- |
| Robot | Waveshare JetBot kit with Jetson Nano 4 GB; motor driver and INA219 battery monitor on I2C; no wheel encoders |
| Camera | IMX219-160 wide angle on the CSI port, fixed mount, frames used at 224 x 224 pixels |
| Battery | 3S lithium-ion pack (3 x 18650); driving only from 11.4 V at rest |
| Network | Laptop and robot on the same Wi-Fi |

![The JetBot](images/jetbot.jpg)

| Software | Version |
| :--- | :--- |
| JetBot SD card image | 0.4.3 for JetPack 4.5 (L4T 32.5.0) |
| Container | `jetbot/jetbot:jupyter-0.4.3-32.5.0`, Python 3.6 |
| PyTorch / torchvision | 1.7.0 / 0.8.0 |
| TensorRT, torch2trt | 7.1 |
| OpenCV, NumPy | 4.1.1, 1.19.4 |

Everything runs in the stock container on the robot. We added no packages. The NVIDIA example notebooks served as
building blocks for camera access and model training. The driving logic is our own.

# 3. System Architecture

The program has three layers. Each layer has one job, and only the control loop writes to the motors.

![System architecture](images/fig_architecture.png)

- **Perception** (`perception.py`) turns a camera frame into a set of numbers: where the lane is, how sharp the
  curve ahead is, whether a cup or the parking lot is in view, and where exactly.
- **Decision** (`decision.py`) is the state machine. It reads these numbers and picks one state per frame.
- **Control** (`control.py`) turns the state into two wheel speeds.
- **The loop** (`drive.py`) runs these three steps once per camera frame, at about 20 Hz, and stops the motors when
  the battery is low or the camera freezes.

A key design rule of our project: **the models recognize, the color masks measure.** A neural network tells us
*what* is in the image (a lane, a cup, the lot). A simple color mask on the tape or the cup band tells us *where*
it is, with exact pixel geometry. The decision layer works with both. We arrived at this rule through a failure,
described in section 5.3.

The **web cockpit** runs on the robot as a service and is the entry point for every run and test. In the browser it
shows the live camera image with an overlay of what the robot detects (lane lines, cup band, lot tape), the current
state and phase, the model outputs, the wheel speeds and the reason a run ended. Runs and motion tests are started
and stopped there.

![The web cockpit during a run](images/cockpit.png)

# 4. Our Approach

We had no fixed design at the start. We built the robot in small steps and let the track tell us what to change
next. Almost every change in the project went through the same cycle:

![Our working cycle](images/fig_approach.png)

1. **Observe:** We watched the robot on the track and noted what went wrong, for example "after avoiding the cup
   it drives along the edge of the lane" or "it turns about 100 degrees instead of 90".
2. **Explain:** In the cockpit, the run logs and the saved camera frames we looked for the reason: what the robot
   saw at that moment, which state and phase it was in, and which value triggered the decision.
3. **Change:** One small change at a time. Before it went to the track, an offline check replayed logged runs and
   frames through the decision and control code (157 checks at the end).
4. **Test:** A new run on the track.
5. **Rate:** We kept the change if the robot drove better. Otherwise we reverted it.

The cockpit was the turning point in this cycle. Watching the robot from the outside tells you *that* something goes
wrong, but rarely *why*. Only when we could see the robot's view, its detections and its state side by side did we
understand how the code runs and when it draws which conclusion.

One example: during the obstacle maneuver the robot sometimes drove off uncontrolled across the floor. In the
cockpit we saw that for a short moment it detected the tape line on the *other* side of the floor as its lane and
turned toward it. While the robot is still curving away from its own lane, any line ahead belongs to some other
part of the track. The fix was a rule: the curve around the cup must first turn back about 90 degrees before a line
in view may end it.

When two solutions were possible, we usually took the simpler one, and we preferred a measurement over a guess.
Several of our better results came from removing logic (sections 5.2 and 5.4).

# 5. Implementation

## 5.1 Perception and Learned Models

Four ResNet18 networks run on every frame (the park model only when yellow tape is in view):

| Model | Output | Result on held-out recordings |
| :--- | :--- | :--- |
| lane | lane visible, lane center `lane_x` (-1 left to 1 right) | lane visible correct in 99.6 % of frames; mean `lane_x` error 0.022 (about 2.5 pixels) |
| curve | 5 classes: straight, gentle left/right, sharp left/right | 88.8 % accuracy; 1 of 188 curve frames called the wrong direction |
| obstacle | cup visible, row and x of the cup | cup found in 96-99 % of frames up to 50 cm; 0.4 % false alarms |
| park | lot visible, row and x of the lot | 0 false lots; 83 of 86 lot frames found |

**Data and labels.** We recorded our own driving sessions on the track. The labels came from the color masks: the
blue tape mask gives the lane center and the curvature, the red mask gives the cup band, the yellow mask the lot.
We checked the masks on review sheets by eye. This gave us thousands of labeled frames without hand labeling.

**Validation.** Whole recording sessions were held out for validation, never random single frames. Neighboring
frames look almost the same, so a random split would make a model look better than it is.

**Speed on the robot.** Every model is converted to TensorRT. The lane model went from 66 ms per frame (PyTorch) to
10.6 ms with the same outputs.

![Robot view: (a) the lane, (b) a cup with its red band, (c) the parking lot, (d) the yellow mask of (c)](images/fig_robot_view.png)

## 5.2 Adaptive Road Following (Task 1)

The robot steers toward the lane center at a fixed lookahead row. The steering is a PD controller with two
additions:

```
steering = schedule * (KP * lane_x + clamp(KD * d(lane_x)/dt, -0.04, 0.04)) + feedforward
schedule = 0.32 / speed        (for speeds above 0.32)
speed    = min(curve speed, steering speed)
```

- **PD control** (KP 0.15, KD 0.06): P steers toward the center, D damps the swing.
- **Gain scheduling:** at higher speed the same correction moves the robot further before the next frame, so the
  gains shrink with speed.
- **Curve feedforward:** in a curve the robot needs a constant turn. The curve model supplies it: a base turn into
  the curve, weighted by the probability of "gentle" and "sharp", in the direction the model reports.
- **Speed by curvature:** the curve model's probabilities blend the speeds 0.40 (straight), 0.35 (gentle) and 0.31
  (sharp). The robot also stays slow while it still steers hard.

What we tried and dropped:

- **PID with smoothing.** We added an integral term and a filter on the lane position. The robot swung with
  growing amplitude. The color mask on the same frames showed that the model measured correctly. The cause was the
  delay that smoothing and the integral added to the loop. We went back to plain PD.
- **Curve direction from `lane_x`.** In the sharp curve `lane_x` was sometimes close to zero and flipped its
  sign, so the feedforward steered the wrong way. We retrained the curve model with five classes, so the direction
  now comes from perception.
- **Late wobble.** The robot wobbled out of curves. The logs showed that the D term made short peaks of up to
  0.11, about twice the P term, exactly in those moments. A cap of 0.04 on the D term reduced the worst swing after
  a maneuver from 0.57 to 0.29. Three further steering changes (a longer D window, a fading feedforward, a minimum
  wheel speed) were tested on the track and reverted.

## 5.3 Obstacle Avoidance and Recovery (Task 2)

**Detecting the cup.** The obstacle model decides whether a cup is there. The distance comes from the red band:

```
distance_cm = 405 / sqrt(band_area_in_pixels)
```

At first we took the distance from the model. When people stood behind the cup at the end of the straight, the
model was wrong by up to 28 image rows, and the robot started the maneuver half a meter too early. Four
maneuvers failed that way. The model had been trained on mask labels and had partly learned the background.
Since then the model recognizes and the mask measures.

The constant 405 was measured by the robot itself, without a ruler: it started touching a cup, backed away in
short pulses and saved a frame at every stop. 139 stops at 5 places gave the scale.

**The maneuver.** Without wheel encoders, the robot cannot know how far it turned or drove. We first used timed
moves. They failed: at the slow wheel speeds of a turn in place the turn rate varied by about 25 %, and in one run the
turns came out at about 130 degrees instead of the planned angle. Our first camera-based version ended the phases on the angle of the
lane tape, which only worked on the straight where we had tuned it. Now every phase ends on a mark that refers to
the cup or the lane border:

![The swerve around a cup](images/fig_avoidance.png)

1. **brake** when the cup in the lane is 28 cm away,
2. **turn out** in place until the cup has left the image sideways,
3. **arc** around the cup until the lane border has been crossed and the far border comes near,
4. **turn in** until the lane is found again,
5. **ROAD_RECOVERY** steers back to the lane center, then lane following takes over.

In a curve the robot always passes on the inside of that curve. The point where it turns back in depends on the
angle at which it crosses the lane border: a steep crossing turns in earlier, a flat one later. We found this
from the logs after the robot ended up too far on some straights and too short on others.

**Losing the lane.** If the lane is lost anyway, `LINE_RECOVERY` searches in three stages, from quick to thorough:
undo the last 1.5 s of wheel commands, sweep about 100 degrees to each side, then a full turn in small steps.
To accept a lane, the robot reads the whole floor area of the image (`situation.py`) and checks that it is really
inside a lane, not looking at a distant line.

## 5.4 Parking (Task 5)

**Finding the lot.** A yellow mask finds the tape by its contrast to the floor around it. A fixed color threshold
took sunlit floor and wooden chair legs for tape. The park model then decides whether the yellow shape really is
the lot, and the mask gives its exact position. Parking is armed with a cockpit button ("Park at next lot"). The
robot then parks at the next lot it sees.

**The sequence.** Each phase again ends on a camera mark:

- **Parking:** pass beside the lot with lane following, brake, turn toward the lot in one move, a small
  adjustment if the lane line behind it is more than 5 degrees off square, drive in while holding the heading,
  stop when the top of the "P" reaches a fixed image row.
- **Leaving:** back out straight, steered on the angle of the lane line, square up to it, turn onto the lane
  (slower once the lane comes into view), small corrections until lane following takes over.

![Parking (P1-P4) and leaving (L1-L4) in the robot's own camera frames](images/fig_parking.png)

The stop row came from a simple idea: we placed the robot by hand in the ideal parked position and took the image
row of the "P" in that frame as the target.

Our first version had a long correction routine after the turn (turn back, shift, turn again). It made parking
slow and unpredictable. We replaced it with one steady turn plus a small adjustment, and parking became more precise
and more reliable.

## 5.5 State Machine (Task 6)

![State machine with the main transitions](images/fig_state_machine.png)

| State | Priority | Entry | Action | Exit |
| :--- | :--- | :--- | :--- | :--- |
| HALT | 1 | battery low, camera frozen, STOP, lane not found, parked | motors off, reason shown in the cockpit | end of run |
| OBSTACLE_AVOIDANCE | 2 | cup in the lane within 28 cm | brake, turn out, arc, turn in | lane found -> ROAD_RECOVERY |
| ROAD_RECOVERY | 2 | maneuver done | steer back to the lane center | lane centered -> ROAD_FOLLOWING; new cup -> OBSTACLE_AVOIDANCE |
| LINE_RECOVERY | 2 | lane lost for 0.5 s, or a phase at its time limit | undo, sweep, search | lane found -> ROAD_FOLLOWING; not found -> HALT |
| STOP | 3 | stop mode: cup in the lane within 40 cm | brake, wait, back up if too close | cup gone -> ROAD_FOLLOWING |
| PARKING | 3 | parking armed and the lot near | pass, brake, turn, align, enter | P reached -> HALT (parked) |
| LEAVE_PARKING | 3 | run started inside the lot | back, align, turn, square | lane found -> ROAD_FOLLOWING |
| SLOW_DOWN | 4 | sharp curve, cup ahead within 65 cm, or lot seen while armed | lane following at the low speed | condition gone -> ROAD_FOLLOWING |
| ROAD_FOLLOWING | 5 | start, or a maneuver finished | PD steering, speed by curvature | entry of another state |

- One handler per frame: only the code of the current state runs.
- Long states are sequences of phases. Each phase ends on a camera mark and has a time limit. If the mark never
  comes, the robot searches for the lane or stops. It never keeps driving on a guess.
- The full table and diagram are in `STATE_MACHINE.md`, kept in step with `decision.py`.

## 5.6 Safety

Two early incidents shaped our safety rules:

- The robot drove 47 s on a frozen camera image into a chair, while a training job used up the memory. Since then
  a camera watchdog stops the motors after 0.5 s without a new frame, and nothing heavy runs while the robot
  drives.
- The Jetson lost power after about four minutes of driving and turning in place: the battery voltage sagged
  under motor load. Since then a battery guard refuses to start below 11.4 V and stops below 10.8 V under
  load.

Every program that moves the motors stops them on Ctrl-C and on any error. The STOP button (also Space or Esc)
stops the robot at once.

# 6. Experimental Results

**Task 1: road following.** 60-second runs in both directions. The baseline is the stock JetBot approach: plain P
steering at a constant speed.

| Run | Steering | Direction | Driven | Wobble (std of `lane_x`) | Mean speed |
| :--- | :--- | :--- | :--- | :--- | :--- |
| baseline | P only, constant speed | cw | 20.5 s, lane lost | 0.150 | 0.32 |
| baseline | P only, constant speed | cw | 20.4 s, lane lost | 0.126 | 0.32 |
| ours, no curve model | PD, constant speed | ccw | 10.9 s, lane lost in the sharp curve | 0.086 | 0.32 |
| ours, adaptive | PD + feedforward + speed by curvature | ccw | 60 s, time up | 0.088 | 0.37 |
| ours, adaptive | PD + feedforward + speed by curvature | cw | 60 s, time up | 0.099 | 0.37 |

With the curve model the robot drove the full minute in both directions. It drove at about 0.38 on the straights
and 0.33-0.34 in the sharp curve. Without it, the robot lost the lane in the sharp counterclockwise curve. In
later runs the cap on the D term reduced the wobble after curves and maneuvers further (section 5.2).

**Task 2: obstacle avoidance.**

| Stage | Result |
| :--- | :--- |
| distance from the model, phases ended on the lane tape | 5 of 9 maneuvers back on the lane |
| distance from the band size, phases ended on the cup | 14 of 18 |
| final version (turn-in by crossing angle), three runs with 3 cups each, both directions | 21 of 21 |

**Task 5: parking.** In our final tests the robot parks precisely and reliably inside the lot and drives out of it
again, in both driving directions, without help.

![The robot parked in the lot](images/parked.jpg)

**Task 6: state machine.** All tested behaviors run in one program with nine states. A full cycle works from the
cockpit: leave the lot, drive laps, park at the next lot.

# 7. Conclusions

What we take away from the project:

- Seeing what the robot sees was the key. Most of our real progress came after we built the cockpit. Showing
  the camera view, the detections and the state together let us see why the robot acted as it did.
- Models recognize, measurements decide. A network is good at "is there a cup". A color mask is better at
  "how far and where exactly". Splitting the two made the robot predictable.
- Without encoders, the camera is the sensor for motion. Timed moves were never reliable. Every maneuver now
  ends on something visible: a cup leaving the image, a tape line becoming horizontal, the "P" reaching a row.
- Simple solutions held up better. Plain PD beat PID with smoothing. One turn plus a small adjustment beat a
  long correction routine for parking.
- Measure before changing. Replaying logged runs offline caught mistakes before they reached the track, for
  example a retrained lane model with a constant offset that would have pulled the robot to one side.

Limits of this version: the color masks depend on the light, and the lot tape was hardest to see in dim evening
light. The wobble after curves is smaller but not gone. Traffic signs, intersections and cruise control were not
in our scope.

# 8. Individual Contribution Statement

Niklas Jannis Korn and Aleksandr Avdeev worked on the whole project together. We did not split it into separate
parts: we planned, drove, tested and evaluated in joint sessions at the track. This covers all areas:

- planning, the architecture and the state machine
- recording data, labeling with the color masks and training the four models
- road following, obstacle avoidance and recovery, parking and leaving the lot
- the web cockpit, the safety functions and the offline checks
- the track tests and their analysis, the weekly presentations and this report

Both of us know the whole system and can explain every part of it. We used an AI coding assistant to help write
the code. The ideas, the observations on the track, the design decisions, the tests and their evaluation are ours.
