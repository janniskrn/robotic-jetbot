# Building the report

The photos and figures are all in `report/images/`. `python3 report/build_figures.py` rebuilds the figures from the
camera frames in `/home/jetbot/usb/images/` (stop the cockpit service first).

PDF, from the `report/` folder. The robot has pandoc 1.19, which uses `--latex-engine`; pandoc 2 or newer on a laptop
uses `--pdf-engine` instead:

```bash
pandoc REPORT.md -o REPORT.pdf --latex-engine=xelatex -V geometry:margin=2cm -V fontsize=11pt
```
