---
title: "JetBot Mini Autonomous Vehicle"
subtitle: "Project Report"
author:
  - Niklas Jannis Korn
  - Aleksandr Avdeev
date: "Robotics, JCFS, Prof. Ryu KiL Hyen, 2026-12-07"
header-includes:
  - \usepackage{float}
  - \floatplacement{figure}{!htbp}
  - \renewcommand{\topfraction}{0.9}
  - \renewcommand{\bottomfraction}{0.8}
  - \renewcommand{\textfraction}{0.07}
  - \renewcommand{\floatpagefraction}{0.8}
---

# 1. Project Objectives

In this project we turned a Waveshare JetBot into a small autonomous vehicle. The robot drives on a taped course,
follows the lane, goes around obstacles and parks, and every decision on the way is made by our own program.

Our course is an oval of two parallel blue tape lines on a light floor, with a straight, a long gentle curve, a
second straight and a sharp curve. The obstacles are white paper cups with a red tape band, and beside one straight
there is a parking lot taped in yellow, with a "P" at its far end.

From the tasks in the project guide we worked on four:

- Task 1, adaptive road following: stable steering with our own control layer, faster on the straights and slower
  in the sharp curve.
- Task 2, collision avoidance: drive around a cup in the lane and get back into the lane without manual help
  (`ROAD_FOLLOWING -> OBSTACLE_AVOIDANCE -> ROAD_RECOVERY -> ROAD_FOLLOWING`).
- Task 5, parking: park in the lot and drive out of it again, in both driving directions, with a retry.
- Task 6, state machine: one program with explicit states, each with an entry condition, an action, an exit
  condition and a priority.

Traffic signs, intersections and adaptive cruise control (Tasks 3, 4 and 7) are not part of this version.

![Our track: the blue lane, three cups as obstacles and the yellow parking lot with its "P"](images/track.jpg){width=75%}

# 2. Hardware and Software Configuration

| Part | Details |
| :--------- | :----------------------------------------------------------- |
| Robot | Waveshare JetBot kit with Jetson Nano 4 GB; motor driver and INA219 battery monitor on I2C; no wheel encoders |
| Camera | IMX219-160 wide angle on the CSI port, fixed mount, frames used at 224 x 224 pixels |
| Battery | 3S lithium-ion pack (3 x 18650); driving only from 11.4 V at rest |
| Network | Laptop and robot on the same Wi-Fi |

![The JetBot](images/jetbot.jpg){width=45%}

| Software | Version |
| :--- | :--- |
| JetBot SD card image | 0.4.3 for JetPack 4.5 (L4T 32.5.0) |
| Container | `jetbot/jetbot:jupyter-0.4.3-32.5.0`, Python 3.6 |
| PyTorch / torchvision | 1.7.0 / 0.8.0 |
| TensorRT, torch2trt | 7.1 |
| OpenCV, NumPy | 4.1.1, 1.19.4 |

Everything runs in the stock container on the robot, and we did not install any extra packages. From the NVIDIA
example notebooks we reused the camera access and the training code as building blocks. The driving logic itself
(steering, speed, avoidance, recovery, parking and the state machine) we wrote ourselves.

# 3. System Architecture

The program has three layers. Each layer has one job, and only the control loop writes to the motors.

![System architecture](images/fig_architecture.png){width=100%}

- Perception (`perception.py`) turns a camera frame into numbers: where the lane is, how sharp the curve ahead is,
  whether a cup or the parking lot is in view, and where exactly.
- Decision (`decision.py`) is the state machine. It reads these numbers and picks one state per frame.
- Control (`control.py`) turns the state into two wheel speeds.
- The loop (`drive.py`) runs these three steps once per camera frame, at about 20 Hz, and stops the motors when the
  battery is low or the camera freezes.

Inside perception we follow one rule, which we only found after a failure with the cup distance (section 5.3):
the models recognize, the color masks measure. A neural network tells us *what* is in the image (a lane, a cup,
the lot), and a simple color mask on the tape or on the cup band tells us *where* it is, with exact pixel geometry.
The decision layer uses both.

The web cockpit runs on the robot as a service, and we start and stop every run and every test from it. In the
browser it shows the live camera image with an overlay of what the robot detects (lane lines, cup band, lot tape),
the current state and phase, the model outputs, the wheel speeds and the reason why a run ended.

![The web cockpit during a run: the robot has just seen a cup 18 cm ahead and brakes (state OBSTACLE_AVOIDANCE, phase brake)](images/cockpit.png){width=100%}

# 4. Our Approach

At the start we had no fixed design. We built the robot in small steps, and most of the time the track showed us
what to change next. Almost every change went through the same cycle:

![Our working cycle](images/fig_approach.png){width=80%}

1. Observe. We watched the robot on the track and wrote down what went wrong, for example "after the cup it drives
   along the edge of the lane" or "it turns about 100 degrees instead of 90".
2. Explain. In the cockpit, the run logs and the saved camera frames we looked for the reason: what did the robot
   see at that moment, which state and phase was it in, and which value triggered the decision?
3. Change. Only one small change at a time. Before it went to the track, an offline check replayed logged runs and
   frames through the decision and control code (173 checks at the end of the project).
4. Test, with a new run on the track.
5. Rate. If the robot drove better we kept the change, otherwise we reverted it.

For a long time the second step was the hard one. From outside you can see *that* the robot does something wrong,
but almost never *why*. This changed when we built the cockpit. Once we had the robot's view, its detections and its
state next to each other on one screen, we started to really understand how our own code runs and at which moment
it draws which conclusion, and from then on most of our improvements came out of the cockpit.

A good example is a bug we had for a while in the obstacle maneuver. Sometimes the robot did not come back to its
lane after the cup and drove off diagonally across the floor instead. On the track this looked random. In the
cockpit we saw that for a short moment it had detected the tape line on the other side of the floor as its own lane
and turned toward it. While the robot is still curving away from its lane, any line in front of it belongs to some
other part of the track, so we added a rule: the arc around the cup must first turn back by about 90 degrees before
a line in view may end it.

When two solutions were possible we usually took the simpler one, and we trusted a measurement more than a guess.
Some of our best results actually came from removing logic again (sections 5.2 and 5.4).

# 5. Implementation

## 5.1 Perception and Learned Models

Four ResNet18 networks run on every frame (the park model only when yellow tape is in view):

| Model | Output | Result on held-out recordings |
| :------- | :----------------------------- | :----------------------------------- |
| lane | lane visible, lane center `lane_x` (-1 left to 1 right) | lane visible correct in 99.6 % of frames; mean `lane_x` error 0.022 (about 2.5 pixels) |
| curve | 5 classes: straight, gentle left/right, sharp left/right | 88.8 % accuracy; 1 of 188 curve frames called the wrong direction |
| obstacle | cup visible, row and x of the cup | cup found in 96-99 % of frames up to 50 cm; 0.4 % false alarms |
| park | lot visible, row and x of the lot | 0 false lots; 83 of 86 lot frames found |

We recorded our own driving sessions on the track and did not label a single frame by hand. The labels come from
the color masks: the blue tape mask gives the lane center and the curvature, the red mask gives the cup band and
the yellow mask gives the lot. We checked the masks by eye on review sheets, and in this way we got thousands of
labeled frames.

For validation we held out whole recording sessions and never random single frames. Neighboring frames look almost
the same, so with a random split the model would partly be tested on frames it has already seen (data leakage),
and it would look better than it is.

On the robot every model runs as a TensorRT engine. For the lane model this brought the time per frame from 66 ms
in PyTorch down to 10.6 ms, with the same outputs.

![Robot view: (a) the lane, (b) a cup with its red band, (c) the parking lot, (d) the yellow mask of (c)](images/fig_robot_view.png){width=100%}

## 5.2 Adaptive Road Following (Task 1)

The robot steers toward the lane center at a fixed lookahead row. The steering is a PD controller with gain
scheduling and a curve feedforward, and it acts on a prediction of the lane position:

```
ahead    = lane_x - 9.0 * (sum of steering * dt over the last 6 commands)
steering = schedule * (KP * ahead + clamp(KD * d(ahead)/dt, -0.04, 0.04)) + feedforward
schedule = 0.32 / speed        (for speeds above 0.32)
speed    = min(curve speed, steering speed)
```

- The P term (KP 0.15) steers toward the center, the D term (KD 0.03) damps the swing.
- Prediction: the camera shows the effect of a steering command only about 0.3 s (6 frames) later, so P and D act
  on `ahead`, the lane position the robot will see once the commands it has already sent have acted.
- Gain scheduling: at a higher speed the same correction moves the robot further before the next frame arrives, so
  the gains get smaller with speed.
- Curve feedforward: in a curve the robot needs a constant turn. The curve model supplies it as a base turn into
  the curve, weighted by the probability of "gentle" and "sharp", in the direction the model reports.
- Speed by curvature: the probabilities of the curve model blend the speeds 0.40 (straight), 0.35 (gentle) and 0.31
  (sharp), and the robot also stays slow while it still steers hard.

This version is the result of several attempts. Our first idea was a full PID controller with a filter on the lane
position to smooth the steering. With it the robot swung with a growing amplitude. We checked the lane model first,
but the color mask on the same frames showed that the model measured correctly. The real cause was the delay that the smoothing and the integral term added to the loop, so we
went back to plain PD.

The direction of the feedforward caused the next problem. At first we took it from the sign of `lane_x`, but in the
sharp curve `lane_x` was sometimes close to zero and flipped its sign, and then the feedforward steered the wrong
way. We retrained the curve model with five classes, so the direction now comes from perception.

Then we worked on a wobble when the robot came out of a curve or a maneuver. In the logs we saw that exactly in
these moments the D term made short peaks of up to 0.11, about twice as large as the P term. A cap of 0.04 on the
D term brought the worst swing after a maneuver down from 0.57 to 0.29. We also tested three other steering changes
on the track (a longer D window, a feedforward that fades out, a minimum wheel speed), but none of them helped, and
we reverted all three.

The last change came from a swing on the straight between the two sharp curves. There `lane_x` moved mostly because
of the robot's own steering, and the camera shows that steering late. We measured the delay with a motion test: the
robot drives straight while the turn command jumps in steps, and the saved frames show when the image starts to
turn. It started to turn 147 ms after the command and had made half of the change after 252 ms (median of three
steps). Only 40-60 ms of this is our software, the rest is the motors and the camera. With KD 0.06 the D term fed
this old steering back into the new command. We halved KD to 0.03 and let P and D act on the predicted lane
position. On the logged runs the prediction was 25 % closer to the `lane_x` six steps later than the current value
(mean error 0.103 against 0.138). In a clockwise test run the largest swing from the lane center dropped from about
0.43 to 0.33. The overall wobble (standard deviation of `lane_x`, 0.11) stayed about the same, and at two curve
exits the robot now swung a little outward.

## 5.3 Obstacle Avoidance and Recovery (Task 2)

The obstacle model decides whether a cup is there. The distance comes from the size of the red band:

```
distance_cm = 405 / sqrt(band_area_in_pixels)
```

This was not our first solution. At first the model also gave the distance, and this worked until people stood
behind the cup at the end of the straight. Then the model was wrong by up to 28 image rows, the robot started the
maneuver about half a meter too early, and four maneuvers failed. The model had been trained on mask labels and had
partly learned the background as well. Since then the model only recognizes the cup and the mask measures it.

We did not measure the constant 405 with a ruler, the robot calibrated it itself. It started touching a cup, backed
away in short pulses and saved a frame at every stop. From 139 stops at 5 places on the track we got the scale
(an empirical calibration of the inverse-square-root relation between band area and distance).

The maneuver itself was harder, because without wheel encoders the robot cannot measure how far it turned or drove. Our first version used timed moves, and they did
not work: at the slow wheel speeds of a turn in place the turn rate varied by about 25 %, and in one run the turns
came out at about 130 degrees instead of the planned angle. The second version ended the phases on the angle of
the lane tape, which only worked on the straight where we had tuned it. In the final version every phase ends on a
mark that refers to the cup or to the lane border:

![The swerve around a cup](images/fig_avoidance.png){width=100%}

1. brake when the cup in the lane is 28 cm away,
2. turn out in place until the cup has left the image sideways,
3. arc around the cup until the lane border has been crossed and the far border comes near,
4. turn in until the lane is found again,
5. ROAD_RECOVERY steers back to the lane center, and then lane following takes over.

In a curve the robot always passes on the inside of that curve. The point where it turns back in depends on the
angle at which it crossed the lane border: after a steep crossing it turns in earlier, after a flat one later. We
found this in the logs, after the robot had ended up too far out on some straights and too short on others.

If the lane is lost anyway, `LINE_RECOVERY` searches in three stages, from quick to thorough. It first undoes the
last 1.5 s of wheel commands, then sweeps about 100 degrees to each side, and at last makes a full turn in small
steps. Before it accepts a lane, the robot reads the whole floor area of the image (`situation.py`) and checks that
it is really inside a lane and not just looking at a line far away.

## 5.4 Parking (Task 5)

To find the lot, a yellow mask looks for tape that is brighter and more yellow than the floor around it. We first
used a fixed color threshold, but it took sunlit floor and wooden chair legs for tape. The park model now decides
whether the yellow shape really is the lot, and the mask gives its exact position. Parking is armed with a button in
the cockpit ("Park at next lot"), and the robot then parks at the next lot it sees.

Like in the obstacle maneuver, each phase ends on a camera mark:

- Parking: pass beside the lot with lane following, brake, turn toward the lot in one move, make a small adjustment
  if the lane line behind it is more than 5 degrees off square, measure how far the robot is off the lot's center
  line and correct it sideways if needed, drive in while steering on the lot's middle, and stop when the top of the
  "P" reaches a fixed image row.
- Leaving: back out straight, steered on the angle of the lane line, square up to it, turn onto the lane (slower
  once the lane comes into view), and make small corrections until lane following takes over.
- Park again, the retry: a run that starts parked backs out, squares up and parks again from the centering step.
  The cockpit has a button for it, and we also used it to test parking without driving a lap first.

![Parking (P1-P4) and leaving (L1-L4) in the robot's own camera frames](images/fig_parking.png){width=85%}

For the stop row we placed the robot by hand in the perfect parked position and took the image row of the "P" in
that frame as the target.

Our first version had a long correction routine after the turn into the lot (turn back, shift, turn again). It made
parking slow and hard to predict. We replaced it with one steady turn plus the small adjustment, and after that the
robot parked more precisely and more reliably than before.

It now stood inside the lot every time, but often too far to the left or to the right. We measure this with the
lot's middle: in every image row where the tape spans the lot, the point halfway between its leftmost and its
rightmost tape pixel lies on the lot's center line, and the median over these rows is the lot's middle (image x,
-1 at the left edge to 1 at the right edge). Parked perfectly, the robot reads -0.03 to +0.03. In eight parks
before the fix it read between 0.08 and 0.5 off. The logs showed three causes, and we fixed each of them:

- On the left side the pass beside the lot was too long, so the robot turned in past the lot. The pass there now
  takes 1.3 s instead of 1.55 s.
- The turn did not always end at the same place sideways, and nothing corrected that. After squaring up, the robot
  now stands still and reads its offset from the lot's center line. If it is more than 0.06 off, it turns 30
  degrees away from the side it has to go to, backs up for a time that grows with the offset, squares up again and
  measures again, at most twice. Unlike the old correction routine, this only runs when the measurement says the
  robot is off.
- While driving in, the robot held its heading only as long as the lane line behind it was in view, then drove
  straight on and drifted up to 0.3 sideways. It now steers on the lot's middle all the way in. At this low speed
  the inner wheel would stall, so the steering only speeds up the outer wheel.

One test in the evening failed. In the dim light the camera's white balance turned the floor bluish and the tape a
pale yellow-green, the mask found no tape at all, and the robot lost the lot while backing out. While parking is
armed or under way, the mask now also accepts a pixel that is clearly more yellow than the floor around it. On the
recorded evening frames this finds the lot, and on 642 frames without a lot it found no extra tape. Lane following
does not use this test, so it is not affected.

## 5.5 State Machine (Task 6)

\small

| State | Priority | Entry | Action | Exit |
| :------------------------------ | :------ | :---------------------- | :------------------- | :------------------------- |
| HALT | 1 | battery low, camera frozen, STOP, lane not found, parked | motors off, reason shown in the cockpit | end of run |
| OBSTACLE_AVOIDANCE | 2 | cup in the lane within 28 cm | brake, turn out, arc, turn in | lane found -> ROAD_RECOVERY |
| ROAD_RECOVERY | 2 | maneuver done | steer back to the lane center | lane centered -> ROAD_FOLLOWING; new cup -> OBSTACLE_AVOIDANCE |
| LINE_RECOVERY | 2 | lane lost for 0.5 s, or a phase at its time limit | undo, sweep, search | lane found -> ROAD_FOLLOWING; not found -> HALT |
| STOP | 3 | stop mode: cup in the lane within 40 cm | brake, wait, back up if too close | cup gone -> ROAD_FOLLOWING |
| PARKING | 3 | parking armed and the lot near, or park again | pass, brake, turn, align, center (sideways correction if off), enter | P reached -> HALT (parked) |
| LEAVE_PARKING | 3 | run started inside the lot | back, align, turn, square | lane found -> ROAD_FOLLOWING; park again: squared up -> PARKING |
| SLOW_DOWN | 4 | sharp curve, cup ahead within 65 cm, or lot seen while armed | lane following at the low speed | condition gone -> ROAD_FOLLOWING |
| ROAD_FOLLOWING | 5 | start, or a maneuver finished | PD steering, speed by curvature | entry of another state |

\normalsize

![State machine with the main transitions](images/fig_state_machine.png){width=100%}

In every frame only the handler of the current state runs. The longer states are sequences of phases, and each
phase ends on a camera mark and has a time limit. If the mark never comes, the robot searches for the lane or stops,
so it never keeps driving on a guess. The full table and the diagram are also in `STATE_MACHINE.md`, which we kept
in step with `decision.py`.

## 5.6 Safety

Two incidents early in the project shaped our safety rules. In the first one the robot drove 47 s on a frozen camera
image into a chair, because a training job was using up the memory at the same time. Since then a camera watchdog
stops the motors after 0.5 s without a new frame, and nothing heavy runs while the robot drives. In the second one
the Jetson lost power after about four minutes of driving and turning in place, because the battery voltage sagged
under the motor load. Since then a battery guard refuses to start below 11.4 V and stops the robot below 10.8 V
under load.

Every program that moves the motors also stops them on Ctrl-C and on any error, and the STOP button in the cockpit
(or Space or Esc) stops the robot at once.

# 6. Experimental Results

## Task 1: Road following

We compared 60-second runs in both directions. The baseline is the stock JetBot approach, plain P steering at a
constant speed.

| Run | Steering | Direction | Driven | Wobble (std of `lane_x`) | Mean speed |
| :------------- | :------------------- | :--------- | :--------------- | :----------- | :------- |
| baseline | P only, constant speed | cw | 20.5 s, lane lost | 0.150 | 0.32 |
| baseline | P only, constant speed | cw | 20.4 s, lane lost | 0.126 | 0.32 |
| ours, no curve model | PD, constant speed | ccw | 10.9 s, lane lost in the sharp curve | 0.086 | 0.32 |
| ours, adaptive | PD + feedforward + speed by curvature | ccw | 60 s, time up | 0.088 | 0.37 |
| ours, adaptive | PD + feedforward + speed by curvature | cw | 60 s, time up | 0.099 | 0.37 |

With the curve model our robot drove the full minute in
both directions, at about 0.38 on the straights and 0.33-0.34 in the sharp curve, while the version without the
curve model lost the lane in the sharp counterclockwise curve after 10.9 s. These runs were made with an earlier
version of the controller: the cap on the D term, the lower KD and the prediction came later (section 5.2), and we
did not repeat this comparison with the final version.

## Task 2: Obstacle avoidance

| Version | Maneuvers back on the lane |
| :----------------------------------------------------------- | :------------- |
| distance from the model, phases ended on the lane tape | 5 of 9 |
| distance from the band size, phases ended on the cup | 14 of 18 |
| final version (turn-in by crossing angle), three runs with three cups on the track, both directions | 21 of 21 |

In the final runs the robot swerved 7 times per run and came back onto the lane every time without help.

## Task 5: Parking

Before the centering (section 5.4), eight parks stopped with the lot's middle between 0.08 and 0.5 off; parked
perfectly, the robot reads -0.03 to +0.03. We tested the final version with three runs:

| Test | Offset after squaring up | Sideways correction | End |
| :------------------------------------------- | :--------- | :------------------------ | :-------------------------- |
| clockwise: leave the lot, one lap, park | 0.02 | none | parked, lot middle -0.06 |
| counterclockwise: leave the lot, one lap, park | 0.27 | once, then 0.03 | parked, lot middle -0.03 |
| park again, starting from the perfect position | 0.02 | none | parked where it had started |

All three parked inside the lines without help, about 1 cm short of the perfect position. Leaving the lot works in
both directions.

![The robot parked in the lot](images/parked.jpg){width=50%}

## Task 6: State machine

All the behaviors above run in one program with nine states. From the cockpit a full cycle works: leave the lot,
drive laps, and park at the next lot.

# 7. Conclusions

The most important step in our project was the cockpit. Before it, we mostly guessed why the robot did something.
After it, we could see what the robot saw and which state it was in, and most of our real progress came from there.

The second lesson is the split between models and measurements. A network is good at answering "is there a cup?",
but a color mask is better at "how far away, and where exactly?". The cup distance error in section 5.3 is what
taught us this.

Because the robot has no encoders, the camera also had to be our motion sensor. Timed moves were never reliable, so
in the end every maneuver ends on something visible: a cup leaving the image, a tape line becoming horizontal, the
"P" reaching a row.

Several times the simpler solution won. Plain PD worked better than PID with smoothing, and one
turn plus a small adjustment worked better than a long correction routine for parking. The offline replay of logged
runs saved us from several mistakes before they reached the track, for example from a retrained lane model with a
constant offset that would have pulled the robot to one side.

This version still has limits. The color masks depend on the light: in dim evening light the lot tape needed a
second test, which we checked on recorded frames but have not driven in the dark yet. The wobble after curves is
smaller, but it is not gone, and the robot parks about 1 cm short of the perfect position.

# 8. Individual Contribution Statement

Niklas Jannis Korn and Aleksandr Avdeev worked on the whole project together. We did not divide it into separate
parts, so there were no tasks that only one of us was responsible for: we planned, drove, tested and evaluated in
joint sessions at the track. Both of us were responsible for all of these areas:

- planning, the architecture and the state machine
- recording data, labeling with the color masks and training the four models
- road following, obstacle avoidance and recovery, parking and leaving the lot
- the web cockpit, the safety functions and the offline checks
- the track tests and their analysis, the weekly presentations and this report

Because we did everything together, both of us know the whole system and can explain every part of it. We used an
AI coding assistant to help write the code. The ideas, the observations on the track, the design decisions, the
tests and their evaluation are ours.
