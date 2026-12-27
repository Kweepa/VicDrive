"""Where a frame's cycles go, by simulating the 6502 (py65) without the raster NMI.
python tools/profile.py [--start N] [--speed S] [--frames F] [--cars]    (needs: pip install py65)
Prints the average and worst frame, then cycles a frame by label. The NMI adds about 2200."""
import argparse
import bisect
import os
import re
import subprocess
import time
from py65.devices.mpu6502 import MPU

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--start", type=int, default=0)
ap.add_argument("--speed", type=int, default=180)
ap.add_argument("--frames", type=int, default=12)
ap.add_argument("--top", type=int, default=40)
ap.add_argument("--cars", action="store_true", help="all three cars close ahead")
a = ap.parse_args()
base = os.path.join(R, "gen", f"prof{os.getpid()}")
subprocess.run([r"C:\app\acme\acme.exe", "-f", "cbm", "-DDEBUG=1", f"-DSTART={a.start}", "-o", base + ".prg", "-l", base + ".txt",
                "game.asm"], cwd=R, check=True, capture_output=True)
raw, txt = open(base + ".prg", "rb").read(), open(base + ".txt").read()
os.remove(base + ".prg"), os.remove(base + ".txt")
lab = {n: int(v, 16) for n, v in re.findall(r"^\s*(\w+)\s*=\s*\$([0-9a-f]+)", txt, re.M)}


class Mem(list):
    n = 0

    def __getitem__(self, i):
        if i == 0x9004:                 # the raster just runs
            self.n = (self.n + 1) % 312
            return self.n // 2
        return list.__getitem__(self, i)


m = Mem([0] * 65536)
org = raw[0] | raw[1] << 8
m[org:org + len(raw) - 2] = raw[2:]
c = MPU(memory=m, pc=lab["init"])
steps = 0
while c.pc != lab["dbg_time"]:
    last = c.pc
    c.step()
    steps += 1
    if c.pc == 0 or steps > 1500000:
        raise SystemExit(f"stuck in start-up at ${last:04x}, after {steps} steps")
code = sorted((v, k) for k, v in lab.items() if 0x1600 < v < 0x3000 and not re.match("dbg_[bcfjlms]|MT|game_end", k))
adr = [v for v, _ in code]
m[lab["over"]] = 0
m[lab["msgt"]] = 0
tot, by, worst = [], {}, 0
seen, fr, end = 0, None, time.time() + 40
while seen <= a.frames and time.time() < end:
    if c.pc == lab["dbg_count"]:
        t0 = c.processorCycles
        m[lab["spdh"]] = a.speed
        m[lab["crasht"]] = 0
        if a.cars:
            for i, z in enumerate((300, 420, 700)):
                m[lab["ozl"] + 1 + i], m[lab["ozh"] + 1 + i] = z & 255, z >> 8
                m[lab["ol2"] + 1 + i] = (72, 190, 128)[i]
                m[lab["on"] + 1 + i] = 28
        fr = {}
    if c.pc == lab["dbg_time"] and fr is not None:
        t = c.processorCycles - t0
        tot.append(t)
        for k, v in fr.items():
            by[k] = by.get(k, 0) + v
        seen += 1
        m[lab["fcnt"]] = 2
        m[lab["shown"]] = m[lab["newtop"]]
    elif c.pc == lab["dbg_time"]:
        m[lab["fcnt"]] = 2
        m[lab["shown"]] = m[lab["newtop"]]
    pc, before = c.pc, c.processorCycles
    c.step()
    if fr is not None:
        k = "COPY" if pc < 0x200 else code[bisect.bisect_right(adr, pc) - 1][1]
        fr[k] = fr.get(k, 0) + c.processorCycles - before
print(f"start {a.start}: average {sum(tot) // len(tot)}, worst {max(tot)}; + 2200 for the NMI; 44304 to spend")
for k, v in sorted(by.items(), key=lambda x: -x[1])[:a.top]:
    print(f"{v // len(tot):7d} {k}")
