# Robot Storage

How storage on the JetBot is set up, and the rules for where files go.

## Rule: data in the data folder, code in the repository

Camera images, datasets, run logs, videos and backups go to the data folder `/home/jetbot/usb` on the SD card, never
into the repository. Code, notebooks and model weights (`*.pth`) stay in the repository folder. The data folder is not
in git; the folder name comes from the USB stick that held this data until 2026-12-02 (see below).

## Layout

| What | Where (host) | Where (inside Jupyter) |
|------|--------------|------------------------|
| Data folder (SD card) | `/home/jetbot/usb` | `/workspace/usb` |
| Run logs | `/home/jetbot/usb/logs/<date>_<time>_<name>/` | `/workspace/usb/logs/...` |
| Images and datasets | `/home/jetbot/usb/images/<notebook folder>/` | `/workspace/usb/images/<notebook folder>/` |
| Backups | `/home/jetbot/usb/backup/<date>/` | `/workspace/usb/backup/<date>/` |
| Repository | `/home/jetbot/jetbot` | `/workspace/jetbot` |

The existing notebooks save to relative folders such as `dataset`. Those folders are **symlinks** into the data folder, so the notebooks work unchanged:

| Notebook folder | Symlink target |
|-----------------|----------------|
| `notebooks/collision_avoidance/dataset` | `../../../usb/images/collision_avoidance/dataset` |
| `notebooks/collision_avoidance/dataset.zip` | `../../../usb/images/collision_avoidance/dataset.zip` |
| `notebooks/road_following/dataset_xy` | `../../../usb/images/road_following/dataset_xy` |
| `notebooks/teleoperation/snapshots` | `../../../usb/images/teleoperation/snapshots` |

The symlinks are relative, so they resolve both on the host (`/home/jetbot/...`) and inside the Jupyter container (`/workspace/...`). They are gitignored and exist only on the robot.

### Adding a new image folder

For a notebook in `notebooks/<folder>/` that saves images to `<name>`:

```bash
mkdir -p ~/usb/images/<folder>/<name>
cd ~/jetbot/notebooks/<folder> && ln -s ../../../usb/images/<folder>/<name> <name>
```

Or use an absolute path in code: `/workspace/usb/images/<folder>/<name>`.

### Known caveat

`zip -r dataset.zip dataset` replaces the `dataset.zip` symlink with a regular file on the SD card, because `zip` writes a temp file and renames it. Delete the zip after downloading it, or create it in the data folder directly:
`zip -r -q ../../../usb/images/collision_avoidance/dataset.zip dataset`.

## Former USB stick

Until 2026-12-02 the data folder was a USB stick (SanDisk Ultra 32 GB, exFAT, UUID `6A78-691B`) mounted at
`/home/jetbot/usb`. Its whole content (1.8 GB) was copied to the SD card at the same path and checked by checksum, so
every path in the code stayed the same. The fstab line is commented out (backup: `/etc/fstab.bak-2026-12-02`) and the
stick was removed; it still holds its own copy of the data up to that day.

### Checks

```bash
sudo docker exec jetbot_jupyter ls /workspace/usb/images     # visible in Jupyter?
df -h /                                                      # free space on the SD card
```

## SD card

- 64 GB card (59.5 GB). The JetBot image created only a 24.4 GB root partition (`mmcblk0p1`, the last partition), leaving ~35 GB unused.
- Grow the root partition to the whole card with NVIDIA's script (online, no data moved):

  ```bash
  sudo /usr/lib/nvidia/resizefs/nvresizefs.sh -c   # prints "true" if supported
  sudo /usr/lib/nvidia/resizefs/nvresizefs.sh -m   # max size in MB (60891)
  sudo /usr/lib/nvidia/resizefs/nvresizefs.sh      # grow partition + filesystem
  df -h /                                          # should show ~59G
  ```

- Done on 2026-09-16: root is now 59 GB (23 GB used, 34 GB free).

- Keep the 4 GB swapfile (`/swfile`); training needs it with 4 GB RAM.
- Docker images (~4.6 GB) are both in use by the running containers (`jetbot_jupyter`, `jetbot_display`). Do not prune them.

## Backup

Before the SD card was resized on 2026-09-16, the collision-avoidance dataset, `dataset.zip`, `best_model.pth`, and `best_model_resnet18.pth` were copied to `/home/jetbot/usb/backup/2026-09-16/collision_avoidance/` and checked with sha256.

The SD card is the only copy of the data recorded after 2026-12-02. Copy important datasets and logs to a laptop
regularly.
