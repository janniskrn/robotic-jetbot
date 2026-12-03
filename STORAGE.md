# Robot Storage

Where files go on the robot.

## Rule: data in the data folder, code in the repository

Camera images, datasets, run logs and videos go to the data folder `/home/jetbot/usb` on the SD card, never into the
repository. Code, notebooks and model weights (`*.pth`, gitignored) stay in the repository folder. The data folder is
not in git; its name comes from the USB stick that held this data until 2026-12-02. The programs create it on first
use.

## Layout

| What | Where (host) | Where (inside Jupyter) |
|------|--------------|------------------------|
| Data folder (SD card) | `/home/jetbot/usb` | `/workspace/usb` |
| Run logs | `/home/jetbot/usb/logs/<date>_<time>_<name>/` | `/workspace/usb/logs/...` |
| Recorded sessions | `/home/jetbot/usb/images/datasets/<date>_<name>/` | `/workspace/usb/images/datasets/...` |
| Repository | `/home/jetbot/jetbot` | `/workspace/jetbot` |
| Models | `/home/jetbot/jetbot/notebooks/mini_av/models/` | `/workspace/jetbot/notebooks/mini_av/models/` |

The SD card is the only copy of this data. Copy datasets you want to keep to a laptop.

## SD card

The JetBot image creates a root partition of about 24 GB even on a larger card. Grow it to the whole card with
NVIDIA's script (online, no data moved), then check with `df -h /`:

```bash
sudo /usr/lib/nvidia/resizefs/nvresizefs.sh
```

Keep the 4 GB swapfile (`/swfile`): training needs it with 4 GB of RAM.
