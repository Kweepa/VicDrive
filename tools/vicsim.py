"""The game run in a simulated 6502 (py65), a frame at a time: pictures, sound and memory to look at.
Not cycle by cycle: the raster NMI isn't run, its lists are read instead. (pip install py65 numpy pillow)

python tools/vicsim.py title|race OUT.wav SECONDS     sound as a WAV, and what's in it"""
import os
import re
import subprocess
import sys
import wave
import numpy as np
from py65.devices.mpu6502 import MPU

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PALETTE = [tuple(int(h, 16) for h in l.split()[:3]) for l in open(r"C:\app\vice3.10\VIC20\mike-pal.vpl") if re.match(r"[0-9A-Fa-f]{2} ", l)]
ROM = open(r"C:\app\vice3.10\VIC20\chargen-901460-03.bin", "rb").read()


class Mem(list):
    line = 0
    keys = 0

    def __getitem__(self, i):
        if i == 0x9004:
            self.line = (self.line + 1) % 312
            return self.line // 2
        return list.__getitem__(self, i)


class Sim:
    """keys: a function of the frame number -> joystick bits (J_* in game.asm)."""

    def __init__(self, start=0, defines=()):
        base = os.path.join(R, "gen", f"sim{os.getpid()}")
        subprocess.run([r"C:\app\acme\acme.exe", "-f", "cbm", "-DDEBUG=1", f"-DSTART={start}", *[f"-D{d}" for d in defines],
                        "-o", base + ".prg", "-l", base + ".txt", "game.asm"], cwd=R, check=True, capture_output=True)
        raw = open(base + ".prg", "rb").read()
        self.lab = {n: int(v, 16) for n, v in re.findall(r"^\s*(\w+)\s*=\s*\$([0-9a-f]+)", open(base + ".txt").read(), re.M)}
        os.remove(base + ".prg"), os.remove(base + ".txt")
        self.m = Mem([0] * 65536)
        org = raw[0] | raw[1] << 8
        self.m[org:org + len(raw) - 2] = raw[2:]
        self.c = MPU(memory=self.m, pc=self.lab["init"])

    def to(self, label, limit=3000000):
        a = self.lab[label]
        for _ in range(limit):
            if self.c.pc == a:
                return
            self.c.step()
        raise RuntimeError(f"never got to {label}: at ${self.c.pc:04x}")

    def begin(self):
        self.to("dbg_time")

    def frame(self, joy=0x80):
        """One game frame. joy 0x80: the auto-driver."""
        m, l = self.m, self.lab
        m[l["dbg_script"]] = 1
        m[l["dbg_script"] + 1] = 0
        m[l["dbg_cnt"]] = 0
        m[l["dbg_i"]] = 0
        m[l["dbg_script"]] = 0
        m[l["dbg_joy"]] = joy
        m[l["fcnt"]] = 2
        m[l["shown"]] = m[l["newtop"]]
        self.c.step()
        self.to("dbg_time")

    def z(self, name):
        return self.m[self.lab[name]]

    def picture(self):
        """160 x 120 (hires pixels) of palette numbers, as the VIC would show it."""
        m = self.m
        bg = np.zeros(120, int)
        x, y = m[self.lab["newtop"]], 0
        spans = [(m[0x340 + x], 32), (m[0x340 + x], 8)]
        x -= 2
        while x & 15:
            spans.append((m[0x340 + x], round((m[0x360 + x] + 256 * m[0x380 + x] + 2) / 71)))
            x -= 1
        for col, h in spans:
            bg[y:y + h] = col >> 4
            y += h
        out = np.zeros((120, 160), int)
        for r in range(15):
            for c in range(20):
                code, col = m[0x200 + r * 20 + c], m[0x9600 + r * 20 + c] & 15
                for ln in range(8):
                    b = ROM[code * 8 + ln] if r < 4 else m[0x1000 + code * 8 + ln]
                    yy = r * 8 + ln
                    if col & 8:
                        pal = (bg[yy], 0, col & 7, 1)
                        px = [pal[b >> s & 3] for s in (6, 6, 4, 4, 2, 2, 0, 0)]
                    else:
                        px = [col if b >> s & 1 else bg[yy] for s in range(7, -1, -1)]
                    out[yy, c * 8:c * 8 + 8] = px
        return out


class Release(Sim):
    """The game as it's shipped, title and all, worked by keys: go("QZ") is a frame with Q and Z down."""
    KEYS = ["13579", "\x1fWRYIP", "\x1eADGJL", "\x1d\x1cXVN,/", " ZCBM.", "\x1bSFHK:", "QETUO@", "24680"]

    class Mem(Mem):
        down, stick = "", 0xFF
        lab = {}

        def __getitem__(self, i):
            g = lambda a: list.__getitem__(self, a)
            if i == 0x9121:                         # rows that are low, through the columns that are
                v = 0xFF
                for c, row in enumerate(Release.KEYS):
                    if not g(0x9120) >> c & 1 and c < 7:
                        for b, k in enumerate(row):
                            if k in self.down:
                                v &= ~(1 << b)
                return v
            if i == 0x9120:
                return g(i) & 0x7F | self.stick & 0x80
            if i == 0x911F:
                return self.stick | 0x80
            if i == self.lab.get("fcnt"):
                return 2
            if i == self.lab.get("shown"):
                return g(self.lab["newtop"])
            return super().__getitem__(i)

    def __init__(self):
        self.lab = {n: int(v, 16) for n, v in re.findall(r"^\s*(\w+)\s*=\s*\$([0-9a-f]+)", open(os.path.join(R, "gen", "labels.txt")).read(), re.M)}
        raw = open(os.path.join(R, "gen", "vicdrive.raw.prg"), "rb").read()
        self.m = Release.Mem([0] * 65536)
        self.m.lab = self.lab
        org = raw[0] | raw[1] << 8
        self.m[org:org + len(raw) - 2] = raw[2:]
        self.c = MPU(memory=self.m, pc=self.lab["init"])

    def go(self, down="", stick=0xFF):
        self.m.down, self.m.stick = down, stick
        self.c.step()
        self.to("read_joy")
        return self


def synth(regs, rate=44100, tick=0.04):
    """[(900a, 900b, 900c, 900d)] a tick -> samples. Square waves, and a shift register's noise."""
    n, out, ph, rng = int(rate * tick), [], [0.0] * 4, np.random.default_rng(1)
    noise = rng.choice([-1.0, 1.0], 1 << 16)
    for r in regs:
        s = np.zeros(n)
        for v in range(4):
            if r[v] & 128:
                f = 1108405 / (256, 128, 64, 32)[v] / (128 - (r[v] & 127) if r[v] & 127 < 127 else 1)
                t = ph[v] + np.arange(n) * f / rate
                ph[v] = (t[-1] + f / rate) % 65536
                s += np.where(t % 1 < .5, 1, -1) * .22 if v < 3 else noise[t.astype(int) & 65535] * .16
        out.append(s)
    a = np.concatenate(out)
    k = np.exp(-np.arange(12) / 3.0)                    # a little of the machine's muffle
    return np.convolve(a, k / k.sum(), "same")


def save(path, a, rate=44100):
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes((np.clip(a, -1, 1) * 30000).astype("<i2").tobytes())


def title_regs(secs):
    s, regs = Sim(), []
    s.begin()
    s.m[s.lab["mlo"]], s.m[s.lab["mhi"]] = 0, 4
    s.to("music")
    for _ in range(int(secs * 25)):
        ret = s.m[0x101 + s.c.sp] + 256 * s.m[0x102 + s.c.sp] + 1
        while s.c.pc != ret:
            s.c.step()
        regs.append(tuple(s.m[0x900a:0x900e]))
        s.c.pc = s.lab["music"]                         # straight round again: only the tune matters
        s.c.sp -= 2
    return regs


if __name__ == "__main__":
    what, path, secs = sys.argv[1], sys.argv[2], float(sys.argv[3])
    if what == "title":
        regs = title_regs(secs)
    else:
        s = Sim()
        s.begin()
        regs = []
        for i in range(int(secs * 25)):
            s.frame()
            regs.append(tuple(s.m[0x900a:0x900e]))
    save(path, synth(regs))
    print("ticks", len(regs), "- voices in use:", [sum(r[v] > 127 for r in regs) for v in range(4)])
    print(" ".join("/".join(map(str, r)) for r in regs[60:400:12]))
