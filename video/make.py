"""Makes video/vicdrive-youtube.mp4, the explainer. The words are in video/SCRIPT.md, shown as subtitles; the game's own
code draws the pictures, in tools/vicsim.py; the music is video/music.py's. Run build.bat first.

python video/make.py            everything, and puts the times in SCRIPT.md
python video/make.py scene N    scene N (from 0) again, in the video there is already
python video/make.py still N T  scene N (from 0) at T seconds, to gen/v/N.png
python video/make.py editor     new pictures of the editor, with Chrome"""
import bisect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace
import numpy as np
from PIL import Image, ImageDraw, ImageFont

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "tools"))
import build_data
from vicsim import PALETTE, Sim, synth

FFMPEG = r"C:\dev\ffmpeg\bin\ffmpeg.exe"
OUT = os.path.join(R, "gen", "v")
W, H, FPS = 1920, 1080, 25
BG, PANEL, INK, DIM = (16, 18, 28), (30, 34, 50), (238, 240, 248), (150, 158, 180)
YEL, RED, GRN, BLU, PUR = (240, 215, 70), (235, 95, 80), (110, 215, 110), (100, 150, 255), (190, 120, 250)
PAL = np.array(PALETTE, np.uint8)
RATE, SKID = 44100, 236                             # the noise the game makes for sliding tyres (game.json)
REGS, NOTES, WAS = {}, [], {}                       # a scene's sounds: the game's, by frame, and small ones of ours
FONTS = {}


def font(size, face="bahnschrift"):
    if (size, face) not in FONTS:
        FONTS[size, face] = ImageFont.truetype(rf"C:\Windows\Fonts\{face}.ttf", size)
    return FONTS[size, face]


def text(d, x, y, s, size=40, col=INK, anchor="la", face="bahnschrift"):
    d.text((x, y), s, font=font(size, face), fill=col, anchor=anchor)


def ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def mix(a, b, k):
    return tuple(round(p + (q - p) * k) for p, q in zip(a, b))


def screen(pic, w, h):
    return Image.fromarray(PAL[pic]).resize((w, h), 0)


def vic(im, pic, x=240, y=110, h=720):
    """The VIC's screen, always with pixels 1.5 times as wide as they're high."""
    im.paste(screen(pic, h * 2, h), (x, y))


def tag(d, x, y, s, size, anchor="lm"):
    """Yellow words on a dark plate, to go over anything."""
    b = d.textbbox((x, y), s, font=font(size), anchor=anchor)
    d.rectangle((b[0] - 12, b[1] - 9, b[2] + 12, b[3] + 9), fill=BG)
    text(d, x, y, s, size, YEL, anchor)


def blank():
    im = Image.new("RGB", (W, H), BG)
    return im, ImageDraw.Draw(im)


def upto(rows, t, a, b, power=2.2):
    """Which of so many rows is being drawn: from a to b seconds, slowly at first and then faster and faster."""
    if t < a:
        return -1
    return min(rows - 1, int(rows * min(1, (t - a) / (b - a)) ** power))


def note(t, what, value, pitch, quiet=False):
    """A blip whenever a value changes. The pitch is a step of a five-note scale, so it goes with the tune."""
    if WAS.get(what, value) != value and not quiet:
        NOTES.append((t, pitch))
    WAS[what] = value


def drawing(d, x, y, rows, w, colour=2):
    """A car or a sign, w wide for each fat pixel. A row is two TV lines, so it's 2/3 of that high."""
    h = w * 2 // 3
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            d.rectangle((x + i * w, y + j * h, x + i * w + w - 1, y + j * h + h - 1), fill=rgb((0, 0, colour, 1)[int(c)]))


def rgb(c):
    return tuple(map(int, PAL[c]))


def game_json():
    with open(os.path.join(R, "game.json"), encoding="utf8") as f:
        return json.load(f)


# ---------- the game ----------
class Game(Sim):
    def __init__(self, stage=0, start=0, skip=62, calm=False):
        super().__init__(start=start, defines=(f"STAGE={stage}",))
        self.begin()
        self.m[self.lab["music"]] = 0x60            # RTS: its engine, tyres and effects, but not its tune
        self.m[0x900b] = self.m[0x900c] = 0
        self.at = 0.0                               # where the driver means to be
        self.calm = calm
        for _ in range(skip):
            self.go()

    def poke(self, name, v, i=0):
        self.m[self.lab[name] + i] = v & 255

    def bend(self, curve, hill):                    # the same all along the track
        for i in range(64):
            self.m[self.lab["SEG_CUR"] + i] = curve + 8 & 15
            self.m[self.lab["SEG_HIL"] + i] = hill + 8 & 15

    def quiet(self):
        if self.calm:                               # nobody else about, and always mid-road
            for i in range(1, 5):
                self.poke("ozh", 60, i)
            self.poke("pxh", 0)
            self.poke("pxl", 0)

    def drive(self):
        """The joystick, held by somebody careful: near the middle, and slow enough for this bend and the next."""
        m, l = self.m, self.lab
        me, v = m[l["pxh"]] - (256 if m[l["pxh"]] > 127 else 0), m[l["spdh"]]
        bend = max(abs((m[l["SEG_CUR"] + (m[l["cur"]] + i) % 64] & 15) - 8) for i in (0, 1))
        for i in (1, 2, 3):                         # the others keep to their side of the road, so there are no crashes
            x = m[l["ol2"] + i] // 2 - 64 - me
            if abs(x) < 15:
                m[l["ol2"] + i] = m[l["otg"] + i] = 2 * (64 + me + (15 if x >= 0 else -15)) & 0xFC
        return (0x10 if v * bend > 460 else 0 if v * bend > 420 else 1) | self.wheel()

    def wheel(self):
        """Left, right or neither: turned for the whole of a bend, with the car eased over to the inside of it.
        The game steers by so much at a time that holding a line means tapping, and the car would twitch."""
        c = self.z("pcv")
        c -= 256 if c > 127 else 0
        to = (c > 0) * 7 - (c < 0) * 7
        self.at += max(-.4, min(.4, (to - self.at) * .06))
        self.poke("pxh", round(self.at))
        self.poke("pxl", 0)
        return 4 if c > 0 else 2 if c < 0 else 0

    def natural(self):
        """The same, but with no help: where the car goes is up to the game."""
        c, me = self.z("pcv"), self.z("pxh")
        me -= 256 if me > 127 else 0
        return (4 if c < 128 else 2) if c and abs(me) < 60 else 0

    def sound(self):
        return tuple(self.m[0x900a:0x900e])

    def go(self, joy=None):
        if joy is None:
            joy = self.drive()
        self.quiet()
        self.frame(joy)
        return self

    def poised(self):
        """Ready to run a frame an instruction at a time, with the game's own driver."""
        m, l = self.m, self.lab
        for a, v in (("dbg_script", 1), ("dbg_cnt", 0), ("dbg_i", 0)):
            m[l[a]] = v
        m[l["dbg_script"] + 1] = 0
        m[l["dbg_script"]] = 0
        m[l["dbg_joy"]] = 0x80
        m[l["fcnt"]] = 2
        m[l["shown"]] = m[l["newtop"]]

    def rows(self, joy=0x80):
        """A frame, stopped as each row is copied, and each depth's [(n, middle, y)]. A row has: cy, n (how near),
        buf, pre (buf before the traffic goes on), pic, mid (of the road), bit (light or dark)."""
        m, l = self.m, self.lab
        self.quiet()
        self.poised()
        m[l["dbg_joy"]] = joy
        self.c.step()
        rows, steps, on, pre, self.placed = [], [], False, None, []
        while self.c.pc != l["dbg_time"]:
            pc = self.c.pc
            if pc == l["render"]:
                on = True
            if on and pc == l["putline"]:
                pre = list(m[0x80:0xC0])
            if on and pc == l["place"]:
                self.placed.append((self.c.y, m[l["n"]], m[l["cy"]]))
            if on and pc == 0x100:
                n = m[l["n"]]
                rows.append(SimpleNamespace(cy=m[l["cy"]], n=n, buf=list(m[0x80:0xC0]), pre=pre, pic=self.picture() if self.pics else None,
                                            mid=m[l["xh"]] - 88, bit=int(n >= 9 and m[l["par"]] > 127)))
            n = m[l["n"]]
            self.c.step()
            if on and m[l["n"]] == n - 1:
                steps.append((n, m[l["xh"]], m[l["sy"]] - (256 if m[l["sy"]] > 127 else 0)))
        return rows, steps

    def timed(self, joy):
        """A frame, and the cycles it took: the road, copying it, everything else, traffic."""
        m, l, c = self.m, self.lab, self.c
        self.quiet()
        self.poised()
        m[l["dbg_joy"]] = joy
        code = sorted((v, k) for k, v in l.items() if k in ("hud", "endgame", "start", "drive", "traffic", "read_joy", "sound", "render", "putline", "place", "side"))
        at = [v for v, _ in code]
        t, puts = dict.fromkeys(("render", "copy", "rest", "traffic", "dbg"), 0), 0
        c.step()
        while c.pc != l["dbg_time"]:
            pc, was = c.pc, c.processorCycles
            puts += pc == l["putline"]
            i = bisect.bisect_right(at, pc) - 1
            k = "copy" if pc < 0x200 else code[i][1] if 0 <= i < len(code) - 1 else "dbg"
            c.step()
            t[{"putline": "traffic", "place": "traffic"}.get(k, k if k in t else "rest")] += c.processorCycles - was
        if self.calm:                               # (what a row costs with nothing on it is part of copying it)
            self.bare = t["traffic"] / puts
        extra = max(0, t["traffic"] - puts * self.bare)
        return t["render"], t["copy"] + t["traffic"] - extra, t["rest"] + NMI, extra

    def pos(self):                                  # in stripes along the whole track
        m, l = self.m, self.lab
        return sum((m[l["SEG_LEN"] + i] & 15) * 4 for i in range(self.z("cur"))) + self.z("posh") + self.z("posl") / 256

    pics = False


NMI = 2200                                          # cycles: the timer's in a frame (measured in VICE)


def clear_road(g):                                  # all but the player's car, which COPY goes round
    for c in range(20):
        for y in range(80):
            if not (8 <= c <= 10 and 52 <= y < 76):
                g.m[0x1028 + c * 80 + y] = 0


def level(t, points):                               # straight lines between (time, value)
    for (a, p), (b, q) in zip(points, points[1:]):
        if t < b:
            return p + (q - p) * max(0, (t - a) / (b - a))
    return points[-1][1]


# ---------- the scenes: words, then a function of (seconds, when each sentence starts, length) ----------
def s_intro():
    g = Game(0, 0, 190)

    def draw(t, cue, dur):
        im = Image.new("RGB", (W, H))
        vic(im, g.go().picture())
        REGS[round(t * FPS)] = g.sound()
        return im
    return draw


def s_chars():
    g = Game(1, 20, 140)

    def draw(t, cue, dur):
        im, d = blank()
        vic(im, g.go().picture())
        k = ease((t - cue[1]) / 1.2)
        if k:
            for c in range(21):
                x = 240 + c * 72
                d.line((x, 350, x, 350 + 480 * k), fill=mix(BG, INK, .8), width=2)
            for r in range(11):
                d.line((240, 350 + r * 48, 240 + 1440 * k, 350 + r * 48), fill=mix(BG, INK, .8), width=2)
            count = min(200, int(200 * k))
            note(t, "chars", count // 20, 5 + count // 20)
            for i in range(count):
                c, r = divmod(i, 10)
                text(d, 240 + c * 72 + 36, 350 + r * 48 + 24, str(i + 5), 24, INK, "mm", "consolab")
        return im
    return draw


def s_rows():
    g = Game(0, 0, 130, True)
    g.bend(2, 0)
    for _ in range(12):
        g.go()
    clear_road(g)
    g.pics = True
    first = g.picture()
    rows = [r for r in g.rows()[0] if r.cy < 40]
    doc = game_json()
    car, colour = doc["car"][0], doc["gameplay"]["playerColour"]

    def draw(t, cue, dur):
        im, d = blank()
        if t < cue[2] - .2:
            i = upto(len(rows), t, cue[0] + .6, cue[2] - 1.8)
            note(t, "rows", i, 2 + i // 3)
            vic(im, first if i < 0 else rows[min(i + 1, len(rows) - 1)].pic)
            if i >= 0:                              # how wide, from the middle to the kerb
                r = rows[i]
                w = r.n + r.n // 4
                y, x0, x1 = 110 + (40 + r.cy * 2) * 6 + 6, 240 + r.mid * 18, 240 + (r.mid + w) * 18
                d.line((x0, y, x1, y), fill=YEL, width=6)
                for x in (x0, x1):
                    d.line((x, y - 16, x, y + 16), fill=YEL, width=6)
                tag(d, x1 + 32 if x1 < 1400 else 1704, y, f"{w} pixels", 48)
            return im
        turn = 0 if t < cue[3] + .8 else (0, 1, 0, -1)[1 + int((t - cue[3] - .8) / 1.4) & 3]     # left, straight on, right
        note(t, "turn", turn, 9 + turn)
        WAS.setdefault("slide", 0.0)
        WAS["slide"] += (turn - WAS["slide"]) * .5
        w, x0, y0 = 72, 960 - 6 * 72, 170
        x = round(x0 - w + WAS["slide"] * w)
        drawing(d, x, y0, car, w, colour)
        shade = Image.new("L", (W, H), 0)           # what's outside the frame is there, but doesn't show
        s = ImageDraw.Draw(shade)
        s.rectangle((0, 0, x0 - 1, H), fill=175)
        s.rectangle((x0 + 12 * w, 0, W, H), fill=175)
        im.paste(BG, (0, 0), shade)
        ImageDraw.Draw(im).rectangle((x0 - 7, y0 - 7, x0 + 12 * w + 6, y0 + 12 * 48 + 6), outline=YEL, width=6)
        return im
    return draw


def s_fast():
    g = Game(0, 0, 100, True)
    g.bend(0, 0)
    for _ in range(12):
        g.go()
    state = {}

    def step(speed):
        g.poke("spdh", speed)
        g.poke("spdl", 0)
        rows = [r for r in g.rows(1)[0] if r.cy < 40]
        state["rows"], state["pic"] = rows, g.picture()
    step(0)
    step(0)

    def draw(t, cue, dur):
        im, d = blank()
        if t >= cue[4] - .2:                        # flat out
            for _ in range(1):
                g.poke("spdh", 200)
                g.go(1)
            REGS[round(t * FPS)] = g.sound()
            vic(im, g.picture())
            return im
        k = t - cue[3]
        if k > .8:
            step(round(min(16, 4 + (k - .8) * 5)))
        rows, pic = state["rows"], state["pic"]
        i = upto(len(rows), t, cue[1] + .8, cue[3] - 1.2, 1.7)
        # close up: half the road's width, and all its height, so a row is 24 high. Same shape of pixel
        rows = [r for r in rows if r.cy >= 10]
        big = Image.fromarray(PAL[pic[60:, 8:88]]).resize((1440, 720), 0)
        x0, y0 = 160, 110
        if i < len(rows) - 1:
            dark = Image.new("L", big.size, 0)
            top = (rows[i].cy - 10) * 24 if i >= 0 else 720
            ImageDraw.Draw(dark).rectangle((0, 0, big.width, top - 1), fill=205)
            if t > cue[1] - .5:
                big.paste(BG, (0, 0), dark.point(lambda v: round(v * ease((t - cue[1] + .5) / .8))))
        im.paste(big, (x0, y0))
        note(t, "bits", i, 3 + i // 4)
        for r in rows[:i + 1]:
            y = y0 + (r.cy - 10) * 24
            text(d, x0 + 1500, y + 12, str(r.bit), 32, (255, 255, 255) if r.bit else mix(BG, GRN, .75), "mm", "consolab")
        if 0 <= i < len(rows) - 1:
            y = y0 + (rows[i].cy - 10) * 24
            d.rectangle((x0 - 5, y - 4, x0 + 1524, y + 27), outline=YEL, width=4)
        return im
    return draw


def track():
    """The editor's two diagrams, worked out as it does: the height and the way the road goes, each quarter stripe."""
    segs = game_json()["stages"][0]["segs"]
    h, xy, of, sl, y, a, X, Y = [], [], [], 0, 0, -math.pi / 2, 0, 0
    for i, s in enumerate(segs):
        for _ in range(s[0] * 4):
            sl, a = sl + s[2], a + s[1] * .0034
            y, X, Y = y + sl, X + math.cos(a), Y + math.sin(a)
            h.append(y), xy.append((X, Y)), of.append(i)
    return segs, h, xy, of


PX, PY, PW, PH = 1310, 180, 550, 600                # the panel beside the game


def panel(d):
    d.rectangle((PX, PY, PX + PW, PY + PH), fill=PANEL)


def chart(d, pts, of, now, value):
    """One of those diagrams: the piece the car is on lit up, and its number next to the dot."""
    here = [i for i, k in enumerate(of) if k == of[now]]
    d.line(pts, fill=(109, 115, 128), width=7, joint="curve")
    d.line(pts[here[0]:here[-1] + 2], fill=(143, 183, 255), width=11, joint="curve")
    x, y = pts[now]
    d.ellipse((x - 13, y - 13, x + 13, y + 13), fill=YEL)
    left = x > PX + PW - 120
    text(d, x - 26 if left else x + 26, y - 50, f"{value:+d}" if value else "0", 64, YEL, "rm" if left else "lm")


def s_bends():
    trip = Game(0, 0, 230, True)
    g = Game(0, 0, 130, True)
    segs, _, xy, of = track()
    x0, x1, y0, y1 = (f(p[i] for p in xy) for i in (0, 1) for f in (min, max))
    k = min((PW - 150) / (x1 - x0), (PH - 80) / (y1 - y0))
    pts = [(PX + PW / 2 + (x - (x0 + x1) / 2) * k, PY + PH / 2 + (y - (y0 + y1) / 2) * k) for x, y in xy]

    def draw(t, cue, dur):
        im, d = blank()
        panel(d)
        if t < cue[1] - .4:
            now = min(len(of) - 1, int(trip.go().pos() * 4))
            vic(im, trip.picture(), 60, PY, 600)
            v = segs[of[now]][1]
            note(t, "piece", of[now], 8 + v // 2)
            chart(d, pts, of, now, v)
            return im
        v = round(level(t, [(cue[1] + .5, 0), (cue[1] + 3, 5), (cue[2] + .3, 5), (cue[2] + 3.5, -5), (dur - 1.2, -5), (dur, 0)]))
        g.bend(v, 0)
        note(t, "bend", v, 7 + v)
        _, steps = g.rows()
        vic(im, g.picture(), 60, PY, 600)
        last = PX + PW / 2
        for i, (n, x, y) in enumerate(steps):
            px, py = PX + PW / 2 + (x - 128) * 6, PY + PH - 24 - i * 19
            if PX + 12 < px < PX + PW - 12:
                d.line((last, py, px, py), fill=BLU, width=5)
                r = 3 + n // 6
                d.ellipse((px - r, py - r, px + r, py + r), fill=YEL)
                last = px
        return im
    return draw


def s_hills():
    trip = Game(0, 0, 230, True)
    g = Game(0, 0, 130, True)
    segs, h, _, of = track()
    lo, hi = min(h), max(h)
    pts = [(PX + 25 + i * (PW - 50) / len(h), PY + 480 - (v - lo) / (hi - lo) * 330) for i, v in enumerate(h)]

    def draw(t, cue, dur):
        im, d = blank()
        panel(d)
        if t < cue[1] - .4:
            now = min(len(of) - 1, int(trip.go().pos() * 4))
            vic(im, trip.picture(), 60, PY, 600)
            v = segs[of[now]][2]
            note(t, "piece", of[now], 8 + v // 2)
            chart(d, pts, of, now, v)
            return im
        v = round(level(t, [(cue[1] - .4, 0), (cue[1] + .8, 6), (cue[1] + 1.3, 6), (cue[1] + 2.8, -7), (dur - 1.2, -7), (dur, 0)]))
        g.bend(0, v)
        note(t, "hill", v, 8 + v)
        _, steps = g.rows()
        vic(im, g.picture(), 60, PY, 600)
        top = 99
        for i, (n, x, y) in enumerate(steps):
            col = GRN if y < top else RED
            top = min(top, y)
            px, py = PX + 16 + i * 18, PY + PH - 50 - (39 - y) * 13
            d.rectangle((px, py, px + 13, py + 9), fill=col)
        return im
    return draw


def strip_car(d, x, y, col):
    d.rectangle((x - 20, y - 16, x + 20, y + 16), fill=col)


def strip_sign(d, x, y, col):
    d.rectangle((x - 2, y - 20, x + 2, y + 16), fill=col)
    d.rectangle((x - 16, y - 52, x + 16, y - 20), fill=col)


def s_traffic():
    g = Game(0, 0, 0)
    m, l, film, went, stage = g.m, g.lab, [], 0, 0
    while len(film) < 1100:                         # the first stage and a bit of the next
        g.go()
        went += g.z("hs") / 256
        if g.z("stage") != stage:
            stage, went, change = g.z("stage"), g.z("posl") / 256, len(film)
        objs = [m[l["ozh"] + i] + m[l["ozl"] + i] / 256 for i in range(1, 5)]
        near = sum(12 <= m[l["on"] + i] <= 31 for i in range(1, 5)) - 9999 * (g.z("crasht") > 0)
        film.append((objs, near, g.picture() if len(film) > 60 else None, g.sound(), went, stage))
        if stage and len(film) > change + 150:
            break
    stages = game_json()["stages"]
    length = [sum(p[0] for p in s["segs"]) for s in stages]
    start = []

    def draw(t, cue, dur):
        im, d = blank()
        y = 780
        if t < cue[1] - .4:
            n = int((cue[1] - .4) * FPS) + 1
            if not start:                           # drive on, and use the busiest stretch
                start.append(max(range(62, change - n - 40), key=lambda i: sum(f[1] for f in film[i:i + n])))
            objs, _, pic, REGS[round(t * FPS)], *_ = film[start[0] + int(t * FPS)]
            vic(im, pic, 360, 60, 600)
            d.rectangle((60, y + 16, 1860, y + 20), fill=DIM)
            for i, z in enumerate(objs):
                x = 130 + min(1, max(0, z) / 50) * 1660
                strip_car(d, x, y, RED) if i < 3 else strip_sign(d, x, y, INK)
            strip_car(d, 84, y, rgb(4))
            return im
        f = min(len(film) - 1, change + round((t - cue[2] - 3) * FPS))
        _, _, pic, REGS[round(t * FPS)], went, st = film[f]
        vic(im, pic, 360, 60, 600)
        if f < change + 30:                         # (the last one stays lit a moment)
            st, went = 0, length[0] if f >= change else went
        first, count = build_data.signs(length[st])
        x = lambda q: 84 + q / length[st] * 1740
        d.rectangle((60, y + 16, 1860, y + 20), fill=DIM)
        done = 0
        for j in range(count):
            q = first + j * build_data.SIGN_GAP
            done += went >= q
            strip_sign(d, x(q), y, YEL if went >= q else mix(BG, INK, .45))
        note(t, "sign", done, 5 + done, done == 0)
        strip_car(d, x(went), y + 40, rgb(4))
        return im
    return draw


def busy_road(g):
    """A car close ahead on the left, a sign on the right, and nobody else."""
    m, l = g.m, g.lab
    for z in range(100, 500, 6):
        for i, at in ((1, z), (2, 60 * 256), (3, 60 * 256), (4, z * 2 + 200)):
            g.poke("ozl", at & 255, i), g.poke("ozh", at >> 8, i)
        g.poke("ol2", 74, 1), g.poke("otg", 74, 1), g.poke("ol2", 224, 4)
        g.go()
        if 24 <= m[l["on"] + 1] <= 26:
            return
    raise SystemExit("no car to draw")


def s_drawing():
    doc = game_json()
    g = Game(0, 0, 100)
    m, l = g.m, g.lab
    sx = lambda y: m[l["scol"] + y] * 4 + m[l["sph"] + y] - 88
    busy_road(g)
    clear_road(g)
    g.pics = True
    first = g.picture()
    rows = [r for r in g.rows()[0] if r.cy < 40]
    n0, cy0 = next((n, cy) for y, n, cy in g.placed if y == 1)
    size = build_data.CAR_MAP[n0 >> 2]
    images = [[r[1:13] for r in doc["car"][0]], *doc["car"][1:]]
    wide, high, x0 = len(images[size][0]), len(images[size]), sx(1)
    at = next(i for i, r in enumerate(rows) if r.cy <= cy0)
    last = lambda i: rows[min(i + 1, len(rows) - 1)].pic

    def lineup(d, pics, w, gap, chosen):
        x, base = 960 - (sum(len(p[0]) for p in pics) * w + gap * (len(pics) - 1)) // 2, 620
        for i, p in enumerate(pics):
            pw, ph = len(p[0]) * w, len(p) * (w * 2 // 3)
            drawing(d, x, base - ph, p, w)
            if i == chosen:
                d.rectangle((x - 14, base - ph - 14, x + pw + 13, base + 13), outline=YEL, width=6)
            x += pw + gap

    def draw(t, cue, dur):
        im, d = blank()
        if t < cue[1] - .3:
            i = upto(at + 1, t, cue[0] + .4, cue[1] - 2, 1.5)
            note(t, "rows", i, 2 + i // 3)
            vic(im, first if i < 0 else rows[i].pic)
            if i >= 0:
                y, found = 110 + (40 + rows[i].cy * 2) * 6, i == at
                d.rectangle((234, y - 4, 1685, y + 15), outline=RED if found else YEL, width=4)
                if found:                           # here: where it's going to go
                    d.rectangle((240 + x0 * 18, y + 12 - high * 12, 240 + (x0 + wide) * 18, y + 12), outline=RED, width=6)
        elif t < cue[2] - .3:
            lineup(d, images, 27, 44, size if t > cue[1] + 3 else None)
            note(t, "pick", t > cue[1] + 3, 10)
            text(d, 162, 680, "near", 40, DIM)
            text(d, 1758, 680, "far", 40, DIM, "ra")
        elif t < cue[3] - .3:                       # close up: 48 fat pixels by 72 lines
            p = high * min(.999, max(0, (t - cue[2] - .4) / (cue[3] - cue[2] - 2.4))) ** .7     # (slowest first)
            j, part = int(p), p % 1
            i = min(len(rows) - 1, at + j)
            r, fx, fy = rows[i], min(32, max(0, x0 + wide // 2 - 24)), min(48, max(0, 40 + cy0 * 2 - 52))
            pic, y = r.pic.copy(), 40 + r.cy * 2
            grass = r.pic[y, 0] if r.pre[22] == 0 else last(i)[y, 0]
            look = lambda b, x: (grass, 0, 2, 1)[b[(x + 88) // 4] >> 6 - 2 * ((x + 88) % 4) & 3]
            for x in range(80):
                pic[y:y + 2, x * 2:x * 2 + 2] = look(r.pre, x)
            big = Image.fromarray(PAL[pic[fy:fy + 72, fx * 2:fx * 2 + 96]]).resize((1440, 720), 0)
            b = ImageDraw.Draw(big)
            by, slide = (y - fy) * 10, round((1 - ease(part / .55)) * (1440 - (x0 - fx) * 30))
            for x in range(wide):
                X = (x0 + x - fx) * 30 + slide
                b.rectangle((X, by, X + 29, by + 19), fill=rgb(look(r.buf, x0 + x)))
            im.paste(big, (240, 110))
            note(t, "line", j, 4 + j)
            d.rectangle((234, 110 + by - 5, 1685, 110 + by + 24), outline=YEL, width=4)
        else:
            lineup(d, doc["sign"], 42, 70, None)
        return im
    return draw


def s_buffer():
    g = Game(0, 4, 0)
    for _ in range(100):
        g.go()
    busy_road(g)
    clear_road(g)
    g.pics = True
    rows = [r for r in g.rows()[0] if r.cy < 40]
    done = g.picture()

    def draw(t, cue, dur):
        im, d = blank()
        i = upto(len(rows), t, .8, cue[1] + 2.5, 1.5)
        k = max(i, 0)
        r, after = rows[k], rows[min(k + 1, len(rows) - 1)].pic
        note(t, "row", i, 2 + i // 4)
        vic(im, done if t > cue[1] + 2.5 else r.pic if i >= 0 else rows[0].pic, 360, 230, 600)
        if t > cue[1] + 3:
            return im
        y = 230 + (40 + r.cy * 2) * 5
        pal = (after[40 + r.cy * 2, 0] if r.buf[22] == 0 else 5, 0, 2, 1)
        for p in range(60):                         # its middle 60 fat pixels
            q = p + 98
            d.rectangle((60 + p * 30, 110, 89 + p * 30, 129), fill=rgb(pal[r.buf[q // 4] >> 6 - 2 * (q % 4) & 3]))
        d.rectangle((54, 104, 1865, 135), outline=YEL, width=4)
        a, b = 360 + 10 * 15, 360 + 70 * 15
        d.rectangle((a - 5, y - 4, b + 4, y + 13), outline=YEL, width=3)
        d.line((56, 135, a - 5, y), fill=YEL, width=2)
        d.line((1863, 135, b + 4, y), fill=YEL, width=2)
        return im
    return draw


NAMES = ("Black", "White", "Red", "Cyan", "Purple", "Green", "Blue", "Yellow", "Orange", "Light orange", "Pink", "Light cyan", "Light purple", "Light green", "Light blue", "Light yellow")


def s_colours():
    g = Game(0, 4, 230)
    pic = g.picture()
    m, top = g.m, g.z("newtop")
    bands, x = [[m[0x340 + top] >> 4, 40]], top - 2 # what each line's background is, from the picture's own rules
    while x & 15:
        col, h = m[0x340 + x] >> 4, round((m[0x360 + x] + 256 * m[0x380 + x] + 2) / 71)
        if bands[-1][0] == col:
            bands[-1][1] += h
        elif h > 0:
            bands.append([col, h])
        x -= 1
    starts = [sum(h for _, h in bands[:i]) for i in range(len(bands))]
    bands = [(a, col) for a, (col, _) in zip(starts, bands) if a < 120]

    def draw(t, cue, dur):
        im, d = blank()
        wait = .55
        a, b = cue[0] + .8, dur - 1.6               # once down the screen, with a wait at each change
        pace = 120 / (b - a - wait * (len(bands) - 1))
        left, line, now = (t - a) * pace, 0, 0
        for i, (y, _) in enumerate(bands[1:] + [(120, 0)]):
            go = min(left, y - line)
            line, left = line + max(0, go), left - max(0, go)
            if left <= 0 or y == 120:
                break
            now, left = i + 1, left - wait * pace
            if left <= 0:
                break
        line = min(120, line)
        note(t, "band", now, 12 - now % 8)
        sh = np.where(np.arange(120)[:, None] < line + (now > 0 and line < 120), 1, .2)[..., None]
        im.paste(Image.fromarray((PAL[pic] * sh).astype(np.uint8)).resize((1200, 600), 0), (60, PY))
        if line < 120:
            y = PY + int(line * 5)
            d.rectangle((48, y - 2, 1272, y + 3), fill=INK)
        col = bands[now][1]
        d.rectangle((PX, PY + 90, PX + PW, PY + 390), fill=rgb(col))
        text(d, PX + PW // 2, PY + 450, NAMES[col], 64, INK, "ma")
        return im
    return draw


def s_memory():
    with open(SCRIPT, encoding="utf8") as f:        # the labelled map's words are a table in the script
        table = [(int(a, 16), b.strip()) for a, b in re.findall(r"^\| `\$(\w+)` \|(.+)\|\s*$", f.read(), re.M)]
    ends = [a for a, _ in table[1:-1]] + [0x2000, 0x9800]
    kinds = {0x200: PUR, 0x1028: PUR, 0x1668: PUR, 0x400: DIM, 0x9400: YEL, 0: BLU, 0x16B8: PUR, 0x175E: GRN, 0x1926: RED, 0x1B89: GRN, 0x1C44: BLU, 0x1EC7: BLU}

    def labelled():
        im, d = blank()
        h = 960 // len(table)
        for i, ((a, name), b) in enumerate(zip(table, ends)):
            y = 60 + i * h
            n = b - a + {0x16B8: 24, 0x1EC7: -24}.get(a, 0)     # (24 bytes of the big car are at the very end)
            text(d, 90, y + h // 2 - 4, f"${a:04X}", 42, INK, "lm", "consola")
            d.rectangle((270, y, 1600, y + h - 9), fill=mix(BG, kinds.get(a, GRN), .25 if a == 0x400 else .6))
            text(d, 296, y + h // 2 - 4, name, 38, DIM if a == 0x400 else INK, "lm")
            text(d, 1840, y + h // 2 - 4, f"{n:,} bytes", 36, DIM, "rm")
        return im
    whole = labelled()
    raw = os.path.getsize(os.path.join(R, "vicdrive.prg"))
    short = {0: "variables, a row of road", 0x100: "copying, tables, stack", 0x200: "the screen", 0x340: "lists, tables", 0x1028: "the road's picture", 0x16B8: "graphics", 0x175E: "start, timer, clock",
             0x1926: "update", 0x1B89: "keys, sound, music", 0x1C44: "render: the road", 0x1EC7: "render: rows"}
    MAP = [(a, b, short.get(a, ""), kinds.get(a, GRN)) for (a, _), b in zip(table, ends) if a not in (0x400, 0x9400)]

    def draw(t, cue, dur):
        note(t, "map", t >= dur - HOLD, 5)
        if t >= dur - HOLD:
            return whole.copy()
        im, d = blank()
        grow = cue[0] + 2.6                         # the file on its own, then what it unpacks to
        if t < grow:
            k = ease((t - .3) / 1.6)
            d.rectangle((300, 400, 300 + 1320 * k, 500), fill=YEL)
            if k > .5:
                text(d, 330, 450, f"{raw} bytes", 64, BG, "lm")
            return im
        shown = sum(t >= grow + a / 0x2000 * 2 for a, *_ in MAP)
        note(t, "block", shown, 3 + shown)
        begin, colour = cue[1] <= t < cue[2] - .4, cue[2] <= t < cue[3] - .4
        note(t, "start", begin, 1)
        note(t, "colour", colour, 9)
        for base, y in ((0x0000, 110), (0x1000, 230), (0x1400, 330), (0x1800, 430), (0x1C00, 530)):
            text(d, 80, y + 40, f"${base:04X}", 36, DIM, "lm", "consola")
            for a, b, name, col in MAP:
                lo, hi = max(a, base), min(b, base + 0x400)
                if lo >= hi or t < grow + a / 0x2000 * 2:
                    continue
                lit = not (begin or colour)
                if a == 0x1028 and begin:
                    lit, name, col = True, "start-up code", RED
                x0, x1 = 300 + (lo - base) * 1500 // 1024, 300 + (hi - base) * 1500 // 1024
                d.rectangle((x0, y, x1 - 3, y + 80), fill=mix(BG, col, .65 if lit else .16))
                if name and lo == max(a, base) and (lo == a or hi - lo > b - a - (hi - lo)) and x1 - x0 > 110:
                    size = 32
                    while font(size).getlength(name) > x1 - x0 - 16 and size > 20:
                        size -= 1
                    if font(size).getlength(name) <= x1 - x0 - 10:
                        text(d, x0 + 10, y + 40, name, size, INK if lit else mix(BG, INK, .25), "lm")
        if t > cue[2]:
            k = ease((t - cue[2]) / .8)
            text(d, 80, 720, "$9400", 36, mix(BG, DIM, k), "lm", "consola")
            for a, b, name, col in ((0, 256, "the track", YEL), (256, 384, "tune: order", RED), (384, 512, "messages", GRN), (512, 832, "the screen's colours", PUR), (832, 1024, "tune: patterns", RED)):
                x0, x1 = 300 + a * 1500 // 1024, 300 + b * 1500 // 1024
                if x1 <= 301 + 1500 * k:
                    d.rectangle((x0, 680, x1 - 3, 760), fill=mix(BG, col, .6))
                    text(d, x0 + 10, 720, name, 28, INK, "lm")
        return im
    return draw


ARRIVE = 170                                        # in the next, how many frames before the traffic is all close
FULL = 312 * 71 * 2


def line_up(g, gap, sign):
    for i, side in enumerate((72, 190, 76), 1):
        z = 26 + gap * (i - 1)
        g.poke("ozh", int(z), i), g.poke("ozl", int(z % 1 * 256), i)
        g.poke("ol2", side, i), g.poke("otg", side, i)
    g.poke("ozh", sign, 4)


def busy_drive(g, f):                               # frame f since the traffic set off
    g.bend(round(level(f / FPS, [(0, 0), (1.5, 3)])), 0)
    g.poke("spdh", 170)
    g.poke("timer", 0x30)
    return g.drive()


def bunch(g):
    """Where to start the traffic, for a frame with three cars and a sign that just fits, and none before it that
    doesn't. It depends on everything else, so try some, and put the game back as it was."""
    regs = "a", "x", "y", "sp", "pc", "p"
    mem, cpu, at = list(g.m), [getattr(g.c, r) for r in regs], g.at
    found = None
    for gap, sign in ((.3, 8), (.4, 10), (.5, 10), (.6, 9), (.3, 10), (.4, 8), (.5, 8), (.2, 9), (.7, 10), (.3, 12), (.5, 14), (.5, 16), (.3, 16), (.4, 12)):
        line_up(g, gap, sign)
        for f in range(ARRIVE + 15):
            joy = busy_drive(g, f)
            if f < 120:
                g.go(joy)
                continue
            total = sum(g.timed(joy))
            if total > FULL - 700:
                if total <= FULL:
                    found = gap, sign
                break
        g.m[:] = mem
        for r, v in zip(regs, cpu):
            setattr(g.c, r, v)
        g.at = at
        if found:
            return found
    raise SystemExit("no traffic just fills the time")


def s_time():
    g = Game(0, 0, 150, True)
    g.bend(0, 0)
    for i in range(64):                             # the first stage goes on for ever
        g.poke("SEG_FLG", 0, i)
    busy, seen = [], {}
    full = FULL
    names = (("the road", BLU), ("copying", GRN), ("the rest", PUR), ("traffic", RED))

    def draw(t, cue, dur):
        im, d = blank()
        if "cars" not in seen and t >= cue[5] - ARRIVE / FPS:       # here they come
            g.calm, seen["cars"] = False, len(busy)
            line_up(g, *bunch(g))
        if "worst" not in seen:
            cost = g.timed(busy_drive(g, len(busy) - seen.get("cars", len(busy))))
            busy.append((sum(cost), cost, g.picture(), g.sound()))
            if FULL - 700 < sum(cost) <= FULL:      # as full as it gets: hold it there
                seen["worst"] = busy[-1]
        total, cost, pic, REGS[round(t * FPS)] = seen.get("worst") or busy[-1]
        if "worst" in seen:
            REGS[round(t * FPS)] = (0, 0, 0, 0)
        vic(im, pic, 360, 60, 600)
        x0, x1, y0, y1 = 60, 1860, 725, 825
        d.rectangle((x0, y0, x1, y1), fill=PANEL)
        x = x0
        for i, ((name, col), c) in enumerate(zip(names, cost)):
            k = ease((t - cue[i + 1] - .2) / 1.2)
            note(t, name, k > 0, 4 + 2 * i)
            w = c / full * (x1 - x0) * k
            if w < 5:
                continue
            d.rectangle((x, y0, x + w - 3, y1), fill=mix(BG, col, .75))
            if font(34).getlength(name) < w - 20:
                text(d, x + w / 2, (y0 + y1) // 2, name, 34, INK, "mm")
            x += w
        if t < cue[1]:
            text(d, 960, (y0 + y1) // 2, "44,304 cycles", 50, INK, "mm")
        d.rectangle((x0 - 5, y0 - 5, x1 + 4, y1 + 4), outline=INK, width=4)
        if "worst" in seen and not seen.get("said"):
            seen["said"] = True
            print("busiest frame shown:", total, cost, "left", full - total, flush=True)
        return im
    return draw


def s_race():
    def film(brake):
        g, out, slid = Game(2, 34, 0), [], False
        for f in range(620):
            for i in (1, 2, 3):
                g.poke("ozh", 60, i)
            v = g.z("spdh")
            joy = 1 | (g.wheel() if brake or f < 258 or slid == "over" else g.natural())
            if brake and f > 232 and v > 66:
                joy = joy & 6 | 0x10
            g.frame(joy)
            x = g.z("pxh")
            x -= 256 if x > 127 else 0
            slid = slid or abs(x) > 30
            if slid is True and abs(x) < 10:        # back on the road: straighten up
                slid, g.at = "over", x
            out.append((g.picture() if f > 60 else None, g.z("spdh"), g.z("skid"), abs(x) > 30, joy, g.sound()))
        return out
    bad, good = film(False), film(True)
    slip = next(f for f in range(255, 480) if bad[f][2])
    slow = [f for f in range(slip, 620) for _ in range(3 if bad[f][5][3] == SKID else 2)]

    def draw(t, cue, dur):
        im, d = blank()
        slowly = False
        if t < cue[2] - .2:
            f = round((t - cue[1] - .8) * FPS)
            slowly = f >= 0
            f = max(61, slip + f) if f < 0 else slow[min(f, len(slow) - 1)]
            pic, v, skid, off, joy, snd = bad[f]
        else:
            f = min(619, 215 + int((t - cue[2]) * FPS))
            pic, v, skid, off, joy, snd = good[f]
        REGS[round(t * FPS)] = snd
        vic(im, pic, 60, PY, 600)
        word, col = ("On the verge", RED) if off else ("Tyres slipping", RED) if skid else ("Braking", BLU) if joy & 0x10 else ("", INK)
        text(d, PX + PW // 2, PY + 260, word, 72, col, "mm")
        if slowly:
            text(d, PX + PW // 2, PY + 350, "(slow motion)", 34, DIM, "mm")
        return im
    return draw


def s_editor():
    ims = [Image.open(os.path.join(R, "video", f"editor{i}.png")).convert("RGB") for i in (1, 2, 3)]
    ims = [i.resize((round(i.width * 800 / i.height), 800), 1) for i in ims]

    def draw(t, cue, dur):
        im, d = blank()
        i = min(2, int(t / dur * 3))
        note(t, "tab", i, 6 + i)
        im.paste(ims[i], ((W - ims[i].width) // 2, 70))
        return im
    return draw


def s_end():
    g = Game(3, 49, 200)

    def draw(t, cue, dur):
        o = Image.new("RGB", (W, H))
        vic(o, g.go().picture())
        REGS[round(t * FPS)] = g.sound()
        k = ease((t - cue[0] - 4.2) / .8)           # (the words have gone by then)
        if k:
            text(ImageDraw.Draw(o), 960, 968, "github.com/Kweepa/VicDrive", 64, mix((0, 0, 0), YEL, k), "mm")
        k = ease(t - dur + 1)
        return Image.blend(o, Image.new("RGB", (W, H)), k) if k else o
    return draw


DRAW = {"What it is": s_intro, "A picture made of letters": s_chars, "From the bottom up": s_rows, "Going fast": s_fast, "Bends": s_bends, "Hills": s_hills,
        "Traffic and signs": s_traffic, "Drawing the traffic": s_drawing, "No flicker": s_buffer, "Colours": s_colours, "Finding the space": s_memory,
        "Where the time goes": s_time, "Making it a race": s_race, "Make your own": s_editor, "The end": s_end}
SCRIPT, VIDEO = os.path.join(R, "video", "SCRIPT.md"), "vicdrive-youtube.mp4"
CARD, LEAD, GAP, LAST, HOLD = 2.2, .6, .5, 7.0, 6.0 # seconds: a title, before a scene's words, between them, after the very last, and for the labelled map
READ = 1.2                                          # and for each subtitle, on top of so much a word
MORE = {s_bends: {0: 5}, s_hills: {0: 5}, s_memory: {3: HOLD}, s_editor: {0: 2}, s_end: {0: LAST}}  # extra, after a scene's nth sentence


def script():
    """[(its drawing function, its subtitles, when each starts, how long each stays, frames, title)], as long as the
    music. The times are from when the title has gone; the frames count it too."""
    out = []
    with open(SCRIPT, encoding="utf8") as f:
        parts = re.split(r"^## \d+\. ", f.read(), flags=re.M)[1:]
    for p in parts:
        name = re.match(r"[^(\n]+", p)[0].strip()
        if name not in DRAW:
            sys.exit(f"SCRIPT.md: nothing here draws a scene called {name}")
        out.append((DRAW[name], re.findall(r"^\*\*(.+)\*\*\s*$", p, re.M), "" if DRAW[name] in (s_intro, s_end) else name))
    from music import BAR, SONG
    global KEY
    KEY = sum(len(s[1]) for s in SONG[:[s[3] > 0 for s in SONG].index(True)]) * BAR
    words = sum(len(s.replace("-", " ").split()) for _, ls, _ in out for s in ls)
    lines = sum(len(ls) for _, ls, _ in out)
    spare = (sum(len(s[1]) for s in SONG) * BAR + 3.5 - sum(sum(v.values()) for v in MORE.values()) - LEAD * len(out)
             - CARD * sum(n > "" for *_, n in out) - (GAP + READ) * lines)
    each = spare / words                            # a bit over a second for each subtitle, and this for each word
    done = []
    for draw, ls, name in out:
        t, cue, stay = LEAD, [], []
        for j, s in enumerate(ls):
            cue.append(t)
            stay.append(READ + each * len(s.replace("-", " ").split()))
            t += stay[-1] + GAP + MORE.get(draw, {}).get(j, 0)
        done.append((draw, ls, cue, stay, round((t + (CARD if name else 0)) * FPS), name))
    return done, each


def times(scenes):
    """Puts the times in the headings of SCRIPT.md."""
    at, it = 0, iter(scenes)
    mmss = lambda x: f"{int(x) // 60}:{int(x) % 60:02}"

    def head(m):
        nonlocal at
        n = next(it)[4] / FPS
        at += n
        return f"{m[1]} ({mmss(at - n)}, {n:.0f} s)"
    with open(SCRIPT, encoding="utf8", newline="") as f:
        s = f.read()
    s = re.sub(r"^(## \d+\. [^(\r\n]*?) *(?:\(.*\))?(?=\r?$)", head, s, flags=re.M)
    s = re.sub(r"^Running time: .*?(?=\r?$)", f"Running time: {mmss(at)}, the same as the music (`music.py`).", s, flags=re.M)
    with open(SCRIPT, "w", encoding="utf8", newline="") as f:
        f.write(s)


def caption(d, s):
    size, out = 46, []
    while not out or len(out) > 2:
        f, out = font(size, "segoeui"), [""]
        for w in s.split():
            if f.getlength(out[-1] + " " + w) > 1700:
                out.append("")
            out[-1] = (out[-1] + " " + w).strip()
        size -= 2
    if len(out) == 2:                               # two lines of about the same length
        ws = s.split()
        k = min(range(1, len(ws)), key=lambda k: max(f.getlength(" ".join(ws[:k])), f.getlength(" ".join(ws[k:]))))
        out = [" ".join(ws[:k]), " ".join(ws[k:])]
    for k, l in enumerate(out):
        text(d, W // 2, 968 + (k - (len(out) - 1) / 2) * 60, l, size + 2, INK, "mm", "segoeui")


def card(name):
    im, d = blank()
    text(d, W // 2, H // 2 - 20, name, 110, YEL, "mm")
    return im


def frame(draw, sc, f):
    _, lines, cue, stay, n, name = sc
    t, dur, nothing = f / FPS, n / FPS, Image.new("RGB", (W, H), BG)
    if name:
        if t < CARD:                                # the title, on its own
            return Image.blend(nothing, card(name), ease(t / .3) * ease((CARD - t) / .3))
        t, dur = t - CARD, dur - CARD
    im = draw(t, cue, dur)
    for s, a, b in zip(lines, cue, stay):
        if a <= t < a + b:
            caption(ImageDraw.Draw(im), s)
    k = ease((t + .04) / .3) if name else 1
    return Image.blend(nothing, im, k) if k < 1 else im


def scene(i):
    sc = script()[0][i]
    for x in (REGS, NOTES, WAS):
        x.clear()
    draw = sc[0]()
    p = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", os.path.join(OUT, f"s{i}.mp4")], stdin=subprocess.PIPE)
    for f in range(sc[4]):
        p.stdin.write(frame(draw, sc, f).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"scene {i}: ffmpeg failed")
    late = CARD if sc[5] else 0                     # (they're timed from when the title has gone)
    return {f + round(late * FPS): r for f, r in REGS.items()}, [(t + late, p) for t, p in NOTES]


def tune():
    import music
    path = os.path.join(OUT, "music.wav")
    if not os.path.exists(path) or os.path.getmtime(path) < os.path.getmtime(music.__file__):
        music.save(path, music.make()[0])
    return path


def squeal(on):
    """Tyres, to go over the game's hiss: two rough notes that waver. on: whether they slide, by frame."""
    n = RATE // FPS
    gain = np.interp(np.arange(len(on) * n) / n - .5, np.arange(len(on)), np.array(on, float))
    t = np.arange(len(gain)) / RATE
    out = np.zeros(len(gain))
    for f, w, d in ((930, 7.3, 26), (1165, 9.1, 34)):
        ph = 2 * np.pi * f * t + d / w * np.sin(2 * np.pi * w * t) + .5 * np.sin(2 * np.pi * 61 * t)
        out += sum(np.sin(k * ph) / k ** 1.4 for k in range(1, 7))
    return out * gain * .16


def soundtrack(path, scenes, sounds):
    """The tune, with the game and the blips on top. It makes way for the tyres."""
    with wave.open(tune()) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2) / 32768
    n, total = RATE // FPS, sum(s[4] for s in scenes)
    regs, loud, blips, at = [(0, 0, 0, 0)] * total, np.zeros(total), np.zeros(total * n + RATE), 0
    for (draw, _, _, _, length, _), (rs, ns) in zip(scenes, sounds):
        for f, r in rs.items():
            regs[at + f] = r
        loud[at:at + length] = {s_race: .42, s_traffic: .24, s_intro: .2, s_end: .2, s_time: .16, s_fast: .2}.get(draw, 0)
        for t, p in ns:
            up = 2 if at / FPS + t > KEY else 0     # (the tune goes up a tone near the end)
            f = 440 * 2 ** ((51 + 12 * (p // 5) + (0, 3, 5, 7, 10)[p % 5] + up - 69) / 12)
            i, x = int((at / FPS + t) * RATE), np.arange(int(.16 * RATE)) / RATE
            blips[i:i + len(x)] += sum(np.sin(2 * np.pi * f * k * x) / k for k in (1, 3, 5)) * np.exp(-x * 26) * np.minimum(1, x * 500) * .085
        at += length
    slide = [r[3] == SKID for r in regs]

    def smooth(v, s):                               # a running average of s seconds, by frame, then up to samples
        k = int(s * FPS) | 1
        v = np.convolve(np.pad(np.array(v, float), k // 2, "edge"), np.ones(k) / k, "valid")
        return np.interp(np.arange(total * n) / n - .5, np.arange(total), v)
    game = synth(regs)[:total * n] * smooth(loud, .3) + squeal(slide)
    duck = 1 - .5 * smooth(np.array([l > .4 and r[3] > 0 for l, r in zip(loud, regs)], float), .3) - .15 * smooth((loud > 0).astype(float), .3)
    game[-RATE:] *= np.linspace(1, 0, RATE)
    size = min(len(a), total * n)
    out = a[:size] * duck[:size, None] + (game[:size] + blips[:size])[:, None]
    out *= .89 / max(.89, abs(out).max())
    with wave.open(path, "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes((out * 32767).astype("<i2").tobytes())


def editor():
    """Pictures of the editor's pages: a copy that clicks its own buttons, in a Chrome with no window."""
    chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    with open(os.path.join(R, "editor.html"), encoding="utf8") as f:
        page_ = f.read()
    with open(os.path.join(R, "game.json"), encoding="utf8") as f:
        game = json.dumps(json.load(f)).replace("</", "<\\/")
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8124", "--bind", "127.0.0.1"], cwd=R, stderr=subprocess.DEVNULL)
    prof = os.path.join(OUT, "chrome")
    try:
        for i, (tab, wide) in enumerate((("track", 960), ("gfx", 960), ("sound", 960)), 1):
            click = f"<script>setTimeout(() => {{ load(check({game})); document.querySelector('[data-tab={tab}]').click(); }}, 700)</script>"
            with open(os.path.join(OUT, f"editor{i}.html"), "w", encoding="utf8") as f:
                f.write(page_.replace("<head>", '<head><base href="/">', 1) + click)
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}", f"--window-size={wide},800", "--force-device-scale-factor=1.5", "--virtual-time-budget=3000",
                            f"--screenshot={os.path.join(R, 'video', f'editor{i}.png')}", f"http://127.0.0.1:8124/gen/v/editor{i}.html"], check=True, capture_output=True, timeout=60)
    finally:
        srv.kill()
        shutil.rmtree(prof, ignore_errors=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    os.chdir(R)
    if sys.argv[1:2] == ["editor"]:
        sys.exit(editor())
    scenes, each = script()
    if sys.argv[1:2] == ["still"]:
        i, draw = int(sys.argv[2]), None
        if i >= len(scenes):
            sys.exit(f"there are {len(scenes)} scenes")
        want = {min(int(float(t) * FPS), scenes[i][4] - 1): t for t in sys.argv[3:]}
        draw = scenes[i][0]()
        for f in range(max(want) + 1):              # all of them on the way, as the game's played as it goes
            im = frame(draw, scenes[i], f)
            if f in want:
                im.save(os.path.join(OUT, f"{i}_{want[f]}.png"))
        sys.exit()
    times(scenes)
    if sys.argv[1:2] == ["scene"]:
        with open(os.path.join(OUT, "sounds.json")) as f:
            sounds = [(dict(rs), ns) for rs, ns in json.load(f)]
        sounds[int(sys.argv[2])] = scene(int(sys.argv[2]))
    else:
        with ProcessPoolExecutor(6) as ex:
            snd = ex.submit(tune)
            sounds = list(ex.map(scene, range(len(scenes))))
            snd.result()
    with open(os.path.join(OUT, "sounds.json"), "w") as f:
        json.dump([[sorted(rs.items()), ns] for rs, ns in sounds], f)
    snd = os.path.join(OUT, "sound.wav")
    soundtrack(snd, scenes, sounds)
    with open(os.path.join(OUT, "list.txt"), "w") as f:
        f.writelines(f"file 's{i}.mp4'\n" for i in range(len(scenes)))
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-i", os.path.join(OUT, "list.txt"), "-i", snd,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", os.path.join(R, "video", VIDEO)], check=True)
    print(f"video/{VIDEO}: {sum(s[4] for s in scenes) / FPS:.1f} s, {60 / each:.0f} words a minute and {READ} s a subtitle")
