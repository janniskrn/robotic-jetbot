# JetBot Mini Autonomous Vehicle

A Waveshare JetBot (Jetson Nano) that drives itself on a taped course: it follows a lane, slows down for sharp
curves, swerves around cups and finds the lane again, and parks in a lot and leaves it. One explicit state machine
decides what the robot does. Built by our team for the 6-week Mini Autonomous Vehicle Challenge
(`guide/PROJECT_GUIDE_1.md`), on top of [NVIDIA-AI-IOT/jetbot](https://github.com/NVIDIA-AI-IOT/jetbot).

Traffic signs, intersections and following a lead JetBot (Tasks 3, 4 and 7) are not in this version yet.

## How it works

```
camera -> perception.py -> decision.py -> control.py -> motors
          (what is seen)   (state machine) (wheel speeds)
```

- `perception.py` runs four ResNet18 models with TensorRT: lane position (`lane`), curvature ahead (`curve`), cup
  ahead (`obstacle`) and parking lot in view (`park`). Color masks on the blue lane tape, the cups' red band and the
  yellow lot tape measure positions and distances.
- `decision.py` picks one state per camera frame: `ROAD_FOLLOWING`, `SLOW_DOWN`,
  `OBSTACLE_AVOIDANCE`, `ROAD_RECOVERY`, `LINE_RECOVERY`, `STOP`, `PARKING`, `LEAVE_PARKING`, `HALT`. Each state's
  entry condition, action, exit condition and priority are in `notebooks/mini_av/STATE_MACHINE.md`.
- `control.py` turns the state into wheel speeds: PD steering with curve feedforward, a speed set by the
  curvature, and the phase sequences of the swerve and the parking maneuver.

Every tuning value is a named constant in `notebooks/mini_av/config.py`. Code comments cite decision IDs such as
`ARC1`, `DECISIONS.md` explains each one.

## Hardware

| Part                                    | Notes                                                                         |
| :-------------------------------------- | :---------------------------------------------------------------------------- |
| Waveshare JetBot kit, Jetson Nano 4 GB  | Motor driver and INA219 battery monitor on I2C bus 1, no wheel encoders       |
| IMX219-160 wide-angle camera            | On the CSI port, fixed mount                                                  |
| 3S lithium-ion battery pack (3 x 18650) | Do not drive below 11.4 V at rest                                             |
| USB stick (32 GB or more)               | Holds all camera images, datasets and run logs, mounted at `/home/jetbot/usb` |
| Wi-Fi                                   | The laptop and the robot on the same network                                  |
| USB gamepad (optional)                  | Plugged into the laptop, only for recording training data                     |

The course is two parallel lines of blue tape on a light floor, red-banded cups as obstacles, and a parking lot
taped in yellow beside a straight.

## Software

| Component                         | Version                                                    |
| :-------------------------------- | :--------------------------------------------------------- |
| JetBot SD card image              | 0.4.3 for JetPack 4.5 (L4T 32.5.0)                         |
| Docker container `jetbot_jupyter` | `jetbot/jetbot:jupyter-0.4.3-32.5.0`, comes with the image |
| Python                            | 3.6, inside the container                                  |
| PyTorch / torchvision             | 1.7.0 / 0.8.0                                              |
| TensorRT, torch2trt               | 7.1, as in the image                                       |
| OpenCV, NumPy                     | 4.1.1, 1.19.4                                              |
| matplotlib                        | Only for `tools/analyze_runs.py`, on a laptop              |

Everything runs inside the stock container, so there is nothing to `pip install`. The container mounts
`/home/jetbot` as `/workspace`.

## Setup (once per robot)

1. Flash the JetBot 0.4.3 image to the SD card and boot. Log in as `jetbot` (password `jetbot`) and connect Wi-Fi.
2. Clone this repository to `/home/jetbot/jetbot` (the scripts expect that path):

   ```bash
   git clone https://github.com/janniskrn/robotic-jetbot.git ~/jetbot
   ```

3. Fix the camera's pink color cast with the Waveshare ISP calibration:

   ```bash
   sudo bash ~/jetbot/scripts/camera/install_camera_isp.sh
   ```

4. Mount the USB stick at `/home/jetbot/usb` through `/etc/fstab`, so that it is mounted before Docker starts.
   The exact line and the checks are in `STORAGE.md`.
5. Copy the trained models into `notebooks/mini_av/models/` (`lane.pth`, `curve.pth`, `obstacle.pth`,
   `park.pth`). Git ignores `*.pth` files, the submission ZIP contains them. Then build the TensorRT versions on the robot,
   because an engine only runs on the GPU it was built on:

   ```bash
   sudo docker exec -w /workspace/jetbot/notebooks/mini_av jetbot_jupyter python3 tools/convert_trt.py --task lane
   # repeat with --task curve, --task obstacle, --task park
   ```

6. Install the web cockpit as a service. It starts at boot and restarts after a crash:

   ```bash
   bash ~/jetbot/scripts/install_cockpit_service.sh
   ```

## Running

1. Check the battery: `python3 ~/jetbot/notebooks/mini_av/battery.py` (11.4 V or more, charger unplugged).
2. Put the robot on the lane, or parked in the lot.
3. Open the cockpit at `http://<robot-ip>:8080`, or through a tunnel:
   `ssh -L 8080:localhost:8080 jetbot@<robot-ip>`, then `http://localhost:8080`.
4. Pick the mode and options, then press **Start**. The cockpit shows the camera, the current state and the reason
   a run ended.

| Cockpit control                     | What it does                                                                          |
| :---------------------------------- | :------------------------------------------------------------------------------------ |
| `drive` + `adaptive`                | The full program: curve-based speed and steering                                      |
| `baseline`, `no curve`              | Comparison runs: constant speed with plain P steering, our steering at constant speed |
| `cups: avoid` / `cups: stop`        | Swerve around a cup, or stop and wait until it is removed                             |
| `pass: auto / left / right`         | Side to pass cups on, `auto` takes the inside of the oval                             |
| Park at next lot                    | Arms parking (also during a run): the robot parks at the next lot it sees             |
| Leave lot clockwise / anticlockwise | Starts a run from inside the lot                                                      |
| `motion test`, `cup distance`       | Test the swerve moves without a cup, calibrate the cup distance                       |
| **STOP** (Space or Esc)             | Stops the motors at once                                                              |

Every run writes a log to `/home/jetbot/usb/logs/<date>_<name>/`.

**Emergency stop** from any terminal: `~/jetbot/scripts/stop_robot.sh`. The program also stops by itself when the
battery runs low, the camera freezes for 0.5 s, or it cannot find the lane.

## Training the models

The cockpit owns the camera and holds about 2 GB of memory. Stop it before recording, training or converting, and
start it again afterwards (`sudo systemctl stop jetbot-cockpit` / `start`). Never train while the robot drives.

1. Record: `notebooks/mini_av/01_record_dataset.ipynb` in Jupyter (`http://<robot-ip>:8888`). Drive with the
   gamepad, frames go to `/home/jetbot/usb/images/datasets/<date>_<name>/`.
2. Label with the color masks: `python3 tools/auto_label.py /workspace/usb/images/datasets/<session>`, it also
   draws review sheets to check the labels by eye (parking frames: `tools/park_label.py`).
3. Train: `python3 tools/train.py --task lane --val <session>` (whole sessions are held out for validation).
4. Convert: `python3 tools/convert_trt.py --task lane`.

Run the tools inside the container from `notebooks/mini_av`, as in step 5 of the setup.
`notebooks/mini_av/README.md` lists every file and tool.

## Repository layout

| Path                                     | What                                                                    |
| :--------------------------------------- | :---------------------------------------------------------------------- |
| `notebooks/mini_av/`                     | Our driving program, cockpit (`dashboard.py`, `web/`), models and tools |
| `notebooks/mini_av/STATE_MACHINE.md`     | State table and diagram, kept in step with `decision.py`                |
| `DECISIONS.md`, `PLAN.md`                | Every design decision with its reason, the working plan                 |
| `STORAGE.md`                             | USB stick setup: images on the stick, code and models on the SD card    |
| `guide/`                                 | Course material and our reading of it (`GOAL.md`)                       |
| `presentation/`, `results/`, `diagrams/` | Weekly slides, result tables, diagrams                                  |
| `scripts/`                               | Cockpit service, emergency stop, camera repair and setup                |
| `jetbot/`, `docker/`, other `notebooks/` | NVIDIA upstream, used as is                                             |
