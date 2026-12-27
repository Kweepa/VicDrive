#!/bin/sh
# three test runs side by side, and a sheet of their pictures: gen/t/m.png
cd "$(dirname "$0")/.."; mkdir -p gen/t
python tools/build_data.py || exit 1
(python tools/test_run.py gen/t/a.png --frames 30,150,250,400 --script "61:- 900:F" "$@" &
python tools/test_run.py gen/t/b.png --frames 120,160,200,250 --script "61:- 60:F 20:FR 20:F 20:FL 900:F" --start 20 "$@" &
python tools/test_run.py gen/t/c.png --frames 200,300,400,500 --script "61:- 900:F" --start 48 "$@" & wait) 2>&1 | grep -v oversized | cut -c1-140
python tools/sheet.py gen/t/m.png $(ls gen/t/[abc]-*.png)
