"""Bytes taken by each routine and table, from the last build's labels."""
import os
import re
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
t = open(os.path.join(R, "gen", "labels.txt")).read()
L = sorted({(int(b, 16), a) for a, b in re.findall(r"^\s*(\w+)\s*=\s*\$([0-9a-f]+)", t, re.M) if 0x1700 <= int(b, 16) < 0x2800 and not re.match(r"SEG|COL|ORD|PAT|SYNC|BM", a)})
for (a, n), (b, _) in zip(L, L[1:]):
    print(f"${a:04x} {b - a:5d} {n}")
