# Photos for the report (to do by the team)

`REPORT.md` already links these files. Save each one under exactly this name in `report/images/` and commit it.
JPEG for photos, PNG for screenshots, about 1600 pixels wide is enough.

| File | What to take | Where it appears |
| :--- | :--- | :--- |
| `images/track.jpg` | The whole track from above or from a high corner: the oval of blue tape, two or three cups, the yellow parking lot | 1. Project Objectives |
| `images/jetbot.jpg` | The JetBot from the front at an angle, camera visible, on the track | 2. Hardware and Software |
| `images/cockpit.png` | Screenshot of the cockpit during a drive run with the overlay switched on, ideally while avoiding a cup (state and phase visible) | 3. System Architecture |
| `images/parked.jpg` | The robot parked in the lot, from above, so the lot lines and the "P" are visible | 6. Experimental Results |

Not needed: robot-view images and diagrams. `python3 report/build_figures.py` builds them from the camera frames in
`/home/jetbot/usb/images/`.

## Building the PDF

On a laptop with pandoc and a LaTeX engine, from the `report/` folder:

```bash
pandoc REPORT.md -o REPORT.pdf --pdf-engine=xelatex -V geometry:margin=2cm -V fontsize=11pt
```

A Word file, if needed: `pandoc REPORT.md -o REPORT.docx`.
