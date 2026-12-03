#!/bin/bash
# Builds the submission ZIP: our project files from the last commit plus the four trained models.
# Only the paths in INCLUDE go in; work notes, course material and the NVIDIA upstream code stay out.
# Usage: scripts/build_submission.sh  ->  /home/jetbot/usb/submission/jetbot_mini_av_<date>.zip
# The ZIP holds one folder jetbot/: unpack it in /home/jetbot, the scripts expect /home/jetbot/jetbot.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR=/home/jetbot/usb/submission   # large files live in the data folder (STORAGE.md)
OUT="$OUT_DIR/jetbot_mini_av_$(date +%Y-%m-%d).zip"
INCLUDE=(README.md LICENSE.md STORAGE.md notebooks/mini_av
         scripts/camera scripts/dashboard.sh scripts/install_cockpit_service.sh
         scripts/jetbot-cockpit.service scripts/restart_camera.sh scripts/stop_robot.sh
         scripts/build_submission.sh)
MODELS=(lane curve obstacle park)     # git ignores *.pth, so they are copied from disk

cd "$REPO"
# git archive takes the last commit, so uncommitted edits are not in the ZIP
if [ -n "$(git status --porcelain -- "${INCLUDE[@]}")" ]; then
    echo "Warning: these changes are not committed and not in the ZIP:"
    git status --short -- "${INCLUDE[@]}"
fi

mkdir -p "$OUT_DIR"
STAGE="$(mktemp -d "$OUT_DIR/.stage.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT
git archive --prefix=jetbot/ HEAD "${INCLUDE[@]}" | tar -x -C "$STAGE"
for m in "${MODELS[@]}"; do
    cp -p "notebooks/mini_av/models/$m.pth" "$STAGE/jetbot/notebooks/mini_av/models/"
done

rm -f "$OUT"
(cd "$STAGE" && zip -qr -X "$OUT" jetbot)
echo "$OUT ($(du -h "$OUT" | cut -f1)), from commit $(git rev-parse --short HEAD)"
