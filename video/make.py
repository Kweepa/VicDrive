"""Makes video/vicdrive.mp4, the explainer. The words are in video/SCRIPT.md, shown as subtitles; the game's own
code draws the pictures, in tools/vicsim.py; the music is video/music.py's. Run build.bat first.

python video/make.py            everything, and puts the times in SCRIPT.md
python video/make.py scene N    scene N (from 0) again, in the video there is already
python video/make.py still N T  scene N (from 0) at T seconds, to gen/v/N.png
python video/make.py editor     new pictures of the editor, with Chrome"""
import json
import os
import re
import shutil
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor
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


def page(title):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    text(d, 80, 48, title, 60, YEL)
    return im, d


def note(t, what, value, pitch, quiet=False):
    """A blip whenever a value changes. The pitch is a step of a five-note scale, so it goes with the tune."""
    if WAS.get(what, value) != value and not quiet:
        NOTES.append((t, pitch))
    WAS[what] = value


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

    def rows(self):
        """A frame, stopped as each row is copied: [(cy, depth, buf)], and each depth's [(n, middle, y)]."""
        m, l = self.m, self.lab
        self.quiet()
        for a, v in (("dbg_script", 1), ("dbg_cnt", 0), ("dbg_i", 0)):
            m[l[a]] = v
        m[l["dbg_script"] + 1] = 0
        m[l["dbg_script"]] = 0
        m[l["dbg_joy"]] = 0x80
        m[l["fcnt"]] = 2
        m[l["shown"]] = m[l["newtop"]]
        self.c.step()
        rows, steps, on = [], [], False
        while self.c.pc != l["dbg_time"]:
            if self.c.pc == l["render"]:
                on = True
            if on and self.c.pc == 0x100:
                rows.append((m[l["cy"]], m[l["n"]], list(m[0x80:0xC0]), self.picture() if self.pics else None))
            n = m[l["n"]]
            self.c.step()
            if on and m[l["n"]] == n - 1:
                xh = m[l["xh"]]
                steps.append((n, xh, m[l["sy"]] - (256 if m[l["sy"]] > 127 else 0)))
        return rows, steps

    pics = False


def clear_road(g):                                  # all but the player's car, which COPY goes round
    for c in range(20):
        for y in range(80):
            if not (8 <= c <= 10 and 52 <= y < 76):
                g.m[0x1028 + c * 80 + y] = 0


# ---------- the scenes: words, then a function of (seconds, when each sentence starts, length) ----------
def s_intro():
    g = Game(0, 0, 190)

    def draw(t, cue, dur):
        im = screen(g.go().picture(), 1600, 720)
        REGS[round(t * FPS)] = g.sound()
        o = Image.new("RGB", (W, H), (0, 0, 0))
        o.paste(im, (160, 150))
        d = ImageDraw.Draw(o)
        text(d, 160, 70, "VicDrive", 64, YEL)
        text(d, 1760, 84, "3,356 bytes, 25 frames a second", 44, DIM, "ra")
        return o
    return draw


def s_chars():
    g = Game(1, 20, 140)

    def draw(t, cue, dur):
        im, d = page("No sprites, no bitmap: characters")
        im.paste(screen(g.go().picture(), 1600, 720), (160, 150))
        k = ease((t - cue[1]) / 1.2)
        if k:
            for c in range(21):
                x = 160 + c * 80
                d.line((x, 390, x, 390 + 480 * k), fill=mix(BG, INK, .8), width=2)
            for r in range(11):
                d.line((160, 390 + r * 48, 160 + 1600 * k, 390 + r * 48), fill=mix(BG, INK, .8), width=2)
            count = min(200, int(200 * k))
            note(t, "chars", count // 20, 5 + count // 20)
            for i in range(count):
                c, r = divmod(i, 10)
                text(d, 160 + c * 80 + 40, 390 + r * 48 + 24, str(i + 5), 24, INK, "mm", "consolab")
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
    rows, steps = g.rows()
    rows = [r for r in rows if r[0] < 40]

    def draw(t, cue, dur):
        im, d = page("From the bottom up")
        k = (t - cue[0] - .8) / (dur - 2.6)
        i = min(len(rows) - 1, int(k * len(rows))) if k >= 0 else -1
        note(t, "rows", i, 2 + i // 3)
        pic = first if i < 0 else rows[min(i + 1, len(rows) - 1)][3]
        im.paste(screen(pic, 1200, 720), (80, 150))
        if i >= 0:
            cy, n = rows[i][:2]
            y = 150 + (40 + cy * 2) * 6
            d.rectangle((72, y - 1, 1288, y + 13), outline=YEL, width=3)
            text(d, 1360, 200, "Steps away", 40, DIM)
            text(d, 1360, 245, str(33 - n), 110, INK)
            text(d, 1360, 420, "Half the road's width", 40, DIM)
            text(d, 1360, 465, f"{n + n // 4} pixels", 90, INK)
            d.rectangle((1360, 590, 1360 + (n + n // 4) * 11, 612), fill=YEL)
        return im
    return draw


def level(t, points):                               # straight lines between (time, value)
    for (a, p), (b, q) in zip(points, points[1:]):
        if t < b:
            return p + (q - p) * max(0, (t - a) / (b - a))
    return points[-1][1]


def s_bends():
    g = Game(0, 0, 130, True)

    def draw(t, cue, dur):
        v = round(level(t, [(0, 0), (cue[1], 0), (cue[1] + 2.5, 5), (cue[2] + .5, 5), (cue[2] + 4, -5), (dur - 1.5, -5), (dur, 0)]))
        g.bend(v, 0)
        note(t, "bend", v, 7 + v)
        _, steps = g.rows()
        im, d = page("Bends: add twice")
        im.paste(screen(g.picture(), 1120, 504), (80, 150))
        text(d, 80, 700, "This piece of track:  bend", 44, DIM)
        text(d, 660, 676, f"{v:+d}" if v else "0", 80, YEL)
        d.rectangle((1260, 150, 1840, 790), fill=PANEL)
        text(d, 1550, 170, "Middle of the road, seen from above", 30, DIM, "ma")
        show = len(steps) if t > cue[2] else int(len(steps) * ease((t - cue[1] - .5) / 3))
        for i, (n, x, y) in enumerate(steps[:show]):
            px, py = 1550 + (x - 128) * 6, 760 - i * 18.5
            if 1275 < px < 1825:
                r = 3 + n // 6
                d.ellipse((px - r, py - r, px + r, py + r), fill=YEL)
        text(d, 80, 780, "sideways = sideways + bend", 36, INK, face="consola")
        text(d, 80, 826, "middle   = middle + sideways", 36, INK, face="consola")
        return im
    return draw


def s_hills():
    g = Game(0, 0, 130, True)

    def draw(t, cue, dur):
        v = round(level(t, [(0, 0), (1, 0), (3.5, 6), (cue[1] - .8, 6), (cue[1] + 2, -7), (dur - 1.5, -7), (dur, 0)]))
        g.bend(0, v)
        note(t, "hill", v, 8 + v)
        _, steps = g.rows()
        im, d = page("Hills: the same, up and down")
        im.paste(screen(g.picture(), 1120, 504), (80, 150))
        text(d, 80, 700, "This piece of track:  hill", 44, DIM)
        text(d, 660, 676, f"{v:+d}" if v else "0", 80, YEL)
        d.rectangle((1260, 150, 1840, 790), fill=PANEL)
        text(d, 1550, 170, "Height of each step on the screen", 30, DIM, "ma")
        top = 99
        for i, (n, x, y) in enumerate(steps):
            col = GRN if y < top else RED
            top = min(top, y)
            px, py = 1290 + i * 18, 760 - (39 - y) * 13.5
            d.rectangle((px, py, px + 13, py + 8), fill=col)
        text(d, 1290, 226, "drawn", 34, GRN)
        text(d, 1400, 226, "row already done: skipped", 34, RED)
        text(d, 80, 780, "rise   = rise + hill", 36, INK, face="consola")
        text(d, 80, 826, "height = height + rise", 36, INK, face="consola")
        return im
    return draw


def s_buffer():
    g = Game(0, 4, 0)
    best = None
    for f in range(700):                            # somewhere with a car close ahead
        g.go()
        if f > 100 and any(20 <= g.m[g.lab["on"] + i] <= 27 and g.m[g.lab["ozh"] + i] < 60 for i in (1, 2)):
            break
    g.pics = True
    rows, _ = g.rows()
    rows = [r for r in rows if r[0] < 40]
    pal = (PAL[5], PAL[0], PAL[2], PAL[1])

    def draw(t, cue, dur):
        im, d = page("One row at a time, off screen")
        k = (t - .5) / (dur - 1.5)
        i = min(len(rows) - 1, max(0, int(k * len(rows))))
        cy, n, buf, pic = rows[i]
        note(t, "row", i, 2 + i // 4)
        x0, cw = 64, 28
        text(d, x0, 158, "64 bytes of zero page: one row of the road, with room off each side", 34, DIM)
        for c, b in enumerate(buf):
            for p in range(4):
                x = x0 + (c * 4 + p) * cw // 4
                d.rectangle((x, 210, x + cw // 4 - 1, 262), fill=tuple(map(int, pal[b >> (6 - 2 * p) & 3])))
        a, b = x0 + 22 * cw, x0 + 42 * cw
        d.rectangle((a - 4, 204, b + 3, 268), outline=YEL, width=4)
        text(d, b + 20, 276, "what the screen shows", 30, YEL)
        im.paste(screen(pic, 1200, 540), (360, 330))
        y = 330 + (40 + cy * 2) * 4.5
        d.rectangle((356, y - 2, 1563, y + 10), outline=YEL, width=3)
        d.line((a - 4, 268, 356, y), fill=YEL, width=2)
        d.line((b + 3, 268, 1563, y), fill=YEL, width=2)
        return im
    return draw


def s_colours():
    g = Game(0, 4, 230)
    pic = g.picture()
    m, top = g.m, g.z("newtop")
    names = {0: "black", 5: "green", 13: "light green", 6: "blue", 4: "purple"}
    # what each line's background is, from the picture's own rules
    bands = [(m[0x340 + top] >> 4, 40)]
    x = top - 2
    while x & 15:
        bands.append((m[0x340 + x] >> 4, round((m[0x360 + x] + 256 * m[0x380 + x] + 2) / 71)))
        x -= 1
    edge, yy = [], 0
    for col, h in bands:
        edge.append((yy, col, h))
        yy += h
    codes = np.array(m[0x200:0x200 + 300]).reshape(15, 20)

    def draw(t, cue, dur):
        im, d = page("One background colour, changed on the way down")
        full = screen(pic, 1120, 672)
        if t < cue[2]:
            pos = (t * .28) % 1.12                  # the beam, very much slowed down
            line = min(120, int(pos * 120))
            sh = np.where(np.arange(120)[:, None] < line, 1, .22)[..., None]
            im.paste(Image.fromarray((PAL[pic] * sh).astype(np.uint8)).resize((1120, 672), 0), (80, 150))
            by = 150 + line * 5.6
            d.rectangle((70, by - 3, 1210, by + 3), fill=INK)
            text(d, 1290, 150, "Colour", 34, DIM)
            text(d, 1820, 150, "lines", 34, DIM, "ra")
            y, last = 200, None
            merged = []
            for (a, col, h) in edge:
                if merged and merged[-1][1] == col:
                    merged[-1][2] += h
                else:
                    merged.append([a, col, h])
            now = sum(a <= line for a, _, _ in merged)
            note(t, "band", now, 12 - now, now == 1)
            for a, col, h in merged:
                on = a <= line < a + h
                d.rectangle((1280, y, 1840, y + 50), fill=PANEL if not on else (70, 78, 110))
                d.rectangle((1292, y + 8, 1342, y + 42), fill=tuple(map(int, PAL[col])), outline=DIM)
                text(d, 1364, y + 8, names.get(col, str(col)), 34, INK if a <= line else DIM)
                text(d, 1820, y + 8, str(min(h, 120 - a)), 34, INK if a <= line else DIM, "ra")
                y += 58
        else:
            im.paste(full, (80, 150))
            for c in range(2):
                d.rectangle((80 + c * 56, 150 + 14 * 44.8, 80 + c * 56 + 55, 150 + 672), outline=YEL, width=4)
            d.line((192, 800, 1290, 420), fill=YEL, width=3)
            text(d, 1290, 180, "Interrupt address, at $0318", 38, DIM)
            for c in range(2):
                yb = 250 + c * 170
                k = ease((t - cue[3]) / .6)
                d.rectangle((1290, yb, 1830, yb + 140), fill=PANEL)
                text(d, 1310, yb + 14, f"${0x318 + c:04X}: character", 34, DIM)
                text(d, 1310, yb + 58, f"{codes[14, c]}", 64, INK)
                if k:
                    text(d, 1480, yb + 58, f"= ${codes[14, c]:02X}", 64, mix(PANEL, YEL, k))
            note(t, "vector", (t > cue[3]) + (t > cue[3] + .3) + (t > cue[3] + .6), 7 + 2 * int((t - cue[3]) / .3))
            if t > cue[3]:
                text(d, 1290, 620, "The routine goes at", 38, DIM)
                text(d, 1290, 664, f"${codes[14, 1]:02X}{codes[14, 0]:02X}", 110, YEL)
        return im
    return draw


def s_memory():
    with open(SCRIPT, encoding="utf8") as f:        # the labelled map's words are a table in the script
        table = [(int(a, 16), b.strip()) for a, b in re.findall(r"^\| `\$(\w+)` \|(.+)\|\s*$", f.read(), re.M)]
    ends = [a for a, _ in table[1:-1]] + [0x2000, 0x9800]
    kinds = {0x200: PUR, 0x1028: PUR, 0x1668: PUR, 0x400: DIM, 0x9400: YEL, 0: BLU, 0x16B8: BLU}

    def labelled():
        im, d = page("The memory, while you race")
        h = 860 // len(table)
        for i, ((a, name), b) in enumerate(zip(table, ends)):
            y, n = 150 + i * h, b - a
            text(d, 90, y + h // 2 - 4, f"${a:04X}", 44, INK, "lm", "consola")
            d.rectangle((270, y, 1600, y + h - 9), fill=mix(BG, kinds.get(a, GRN), .25 if a == 0x400 else .65))
            text(d, 296, y + h // 2 - 4, name, 42, DIM if a == 0x400 else INK, "lm")
            text(d, 1840, y + h // 2 - 4, f"{n:,} bytes", 38, DIM, "rm")
        return im
    whole = labelled()

    raw = os.path.getsize(os.path.join(R, "vicdrive.prg"))
    MAP = [(0x0000, 0x0100, "variables, and one row of road", BLU), (0x0100, 0x0200, "copying code, tables, stack", GRN),
           (0x0200, 0x0340, "the screen", PUR), (0x0340, 0x0400, "colour lists, tables", GRN),
           (0x1000, 0x1028, "", GRN), (0x1028, 0x1668, "the road's picture", PUR), (0x1668, 0x16B8, "", PUR), (0x16B8, 0x2000, "program, cars, signs", BLU)]

    def draw(t, cue, dur):
        note(t, "map", t >= dur - HOLD, 5)
        if t >= dur - HOLD:
            return whole.copy()
        shown = sum(t >= .8 + (a / 0x2000) * 1.8 for a, *_ in MAP)
        note(t, "block", shown, 3 + shown)
        note(t, "start", cue[1] <= t < cue[2] - .6, 1)
        note(t, "colour", t > cue[2], 9)
        note(t, "left", sum(t > cue[3] + i * .25 for i in range(3)), 12)        # three bytes, three blips
        im, d = page("Finding the space")
        k = ease(t / 1.2)
        text(d, 80, 150, "File", 36, DIM)
        d.rectangle((300, 146, 300 + 1500 * 3583 / 3583, 196), outline=DIM, width=2)
        d.rectangle((300, 146, 300 + 1500 * raw / 3583 * k, 196), fill=YEL)
        text(d, 316, 152, f"{raw} bytes, packed", 36, BG)
        text(d, 1800, 204, "3583 free", 28, DIM, "ra")
        # memory, 1K a line; what's between $0400 and $0FFF isn't there
        lines = [(0x0000, 260), (0x1000, 380), (0x1400, 464), (0x1800, 548), (0x1C00, 632)]
        for base, y in lines:
            text(d, 80, y + 18, f"${base:04X}", 36, DIM, face="consola")
            for a, b, name, col in MAP:
                lo, hi = max(a, base), min(b, base + 0x400)
                if lo >= hi or t < .8 + (a / 0x2000) * 1.8:
                    continue
                if 0x1028 <= a < 0x1668 and cue[1] <= t < cue[2] - .6:
                    name, col = "start-up code", RED
                x0, x1 = 300 + (lo - base) * 1500 // 1024, 300 + (hi - base) * 1500 // 1024
                d.rectangle((x0, y, x1 - 3, y + 72), fill=mix(BG, col, .75))
                if name and (lo == a or base in (0x1800, 0x1C00)) and x1 - x0 > 130:
                    size = 28
                    while font(size).getlength(name) > x1 - x0 - 16 and size > 15:
                        size -= 1
                    text(d, x0 + 10, y + 36, name, size, INK, "lm")
        if t > cue[2]:
            k = ease((t - cue[2]) / .8)
            text(d, 80, 768, "$9400", 36, mix(BG, DIM, k), face="consola")
            wid = 1500 * k
            for a, b, name, col in ((0, 256, "the track", YEL), (256, 384, "tune: order", RED), (384, 512, "messages", GRN), (512, 832, "the screen's colours", PUR), (832, 1024, "tune: patterns", RED)):
                x0, x1 = 300 + a * 1500 // 1024, 300 + b * 1500 // 1024
                if x1 <= 300 + wid + 1:
                    d.rectangle((x0, 750, x1 - 3, 822), fill=mix(BG, col, .6))
                    text(d, x0 + 10, 786, name, 28, INK, "lm")
            text(d, 300, 836, "Colour memory: 4 bits a byte", 28, mix(BG, DIM, k))
        if t > cue[3]:
            text(d, 1800, 836, "3 bytes left", 44, mix(BG, YEL, ease((t - cue[3]) / .5)), "ra")
        return im
    return draw


def s_traffic():
    g = Game(0, 0, 230)
    l, film = g.lab, []
    m = g.m
    while len(film) < 900 and g.z("stage") == 0:    # drive on, and use the busiest stretch
        g.go()
        film.append(([(m[l["ozh"] + i] + m[l["ozl"] + i] / 256, m[l["on"] + i]) for i in range(1, 5)], g.z("crasht") > 0, g.picture(), g.sound()))
    doc = json.load(open(os.path.join(R, "game.json")))
    near = [f[1] * -9999 + sum(12 <= n <= 31 for _, n in f[0]) for f in film]
    start = [None]

    def drawing(d, x, y, rows, k):
        for j, row in enumerate(rows):
            for i, c in enumerate(row):
                d.rectangle((x + i * k, y + j * k, x + i * k + k - 1, y + j * k + k - 1), fill=tuple(map(int, PAL[(0, 0, 2, 1)[int(c)]])))

    def draw(t, cue, dur):
        n = int(dur * FPS)
        if start[0] is None:
            start[0] = max(range(len(film) - n), key=lambda i: sum(near[i:i + n]))
        objs, _, pic, REGS[round(t * FPS)] = film[start[0] + min(n - 1, int(t * FPS))]
        im, d = page("Traffic and signs")
        im.paste(screen(pic, 1120, 504), (80, 150))
        text(d, 80, 690, "How far ahead they are", 34, DIM)
        d.rectangle((80, 770, 1840, 776), fill=DIM)
        text(d, 80, 800, "you", 34, tuple(map(int, PAL[4])))
        d.rectangle((80, 752, 124, 794), fill=tuple(map(int, PAL[4])))
        for i, (z, _) in enumerate(objs):
            x = 130 + min(1, z / 50) * 1660
            if i < 3:
                d.rectangle((x, 756, x + 40, 790), fill=RED)
            else:
                d.rectangle((x + 8, 770, x + 12, 790), fill=INK)
                d.rectangle((x - 6, 738, x + 26, 770), fill=INK)
        d.rectangle((1240, 150, 1840, 654), fill=mix(BG, tuple(map(int, PAL[5])), .8))
        k, used = 9, ({build_data.CAR_MAP[n >> 2] for _, n in objs[:3] if n < 33}, {build_data.SIGN_MAP[objs[3][1] >> 2]})
        for y, name, pics in ((180, "car", [[r[1:13] for r in doc["car"][0]], *doc["car"][1:]]), (420, "sign", doc["sign"])):
            text(d, 1264, y, "Cars" if name == "car" else "Signs", 34, INK)
            x = 1264
            for i, rows in enumerate(pics):
                w, h = len(rows[0]) * k, len(rows) * k
                drawing(d, x, y + 170 - h, rows, k)
                if i in used[name == "sign"]:
                    d.rectangle((x - 6, y + 164 - h, x + w + 5, y + 175), outline=YEL, width=4)
                x += w + 18
        return im
    return draw


def s_race():
    def film(brake):
        g, out, slid = Game(2, 34, 0), [], False
        for f in range(480):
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
            out.append((g.picture() if f > 130 else None, g.z("spdh"), g.z("skid"), abs(x) > 30, joy, g.sound()))
        return out
    bad, good = film(False), film(True)
    slip = next(f for f in range(255, 480) if bad[f][2])
    slow = [f for f in range(slip, 480) for _ in range(3 if bad[f][5][3] == SKID else 2)]

    def draw(t, cue, dur):
        im, d = page("Making it a race")
        if t < cue[2]:
            f = round((t - cue[1] - .8) * FPS)
            f = max(131, slip + f) if f < 0 else slow[min(f, len(slow) - 1)]
            pic, v, skid, off, joy, snd = bad[f]
        else:
            f = min(479, 215 + int((t - cue[2]) * FPS))
            pic, v, skid, off, joy, snd = good[f]
        REGS[round(t * FPS)] = snd
        im.paste(screen(pic, 1200, 720), (80, 150))
        text(d, 1360, 170, "Flat out" if t < cue[2] else "Braking first", 60, INK)
        text(d, 1360, 290, "km/h", 40, DIM)
        if cue[1] + .8 < t < cue[2]:
            text(d, 1360, 700, "(slow motion)", 34, DIM)
        text(d, 1360, 330, str(v), 150, YEL)
        d.rectangle((1360, 510, 1840, 530), fill=PANEL)
        d.rectangle((1360, 510, 1360 + v * 480 // 200, 530), fill=YEL)
        word, col = ("On the verge", RED) if off else ("Tyres slipping", RED) if skid else ("Brake", BLU) if joy & 0x10 else ("Grip", GRN)
        text(d, 1360, 600, word, 64, col)
        return im
    return draw


def s_editor():
    ims = [Image.open(os.path.join(R, "video", f"editor{i}.png")).convert("RGB") for i in (1, 2, 3)]
    ims = [i.resize((round(i.width * 740 / i.height), 740), 1) for i in ims]

    def draw(t, cue, dur):
        im, d = page("Make your own")
        i = min(2, int(t / dur * 3))
        note(t, "tab", i, 6 + i)
        im.paste(ims[i], ((W - ims[i].width) // 2, 140))
        return im
    return draw


def s_end():
    g = Game(3, 49, 200)

    def draw(t, cue, dur):
        o = Image.new("RGB", (W, H), (0, 0, 0))
        o.paste(screen(g.go().picture(), 1600, 720), (160, 150))
        REGS[round(t * FPS)] = g.sound()
        d = ImageDraw.Draw(o)
        text(d, 160, 70, "VicDrive", 64, YEL)
        text(d, 1760, 84, "github.com/Kweepa/VicDrive", 44, INK, "ra")
        k = ease((t - dur + 1) / 1)
        return Image.blend(o, Image.new("RGB", (W, H)), k) if k else o
    return draw


DRAW = {"What it is": s_intro, "A picture made of letters": s_chars, "From the bottom up": s_rows, "Bends": s_bends, "Hills": s_hills,
        "Traffic and signs": s_traffic, "No flicker": s_buffer, "Colours": s_colours, "Finding the space": s_memory,
        "Making it a race": s_race, "Make your own": s_editor, "The end": s_end}
SCRIPT = os.path.join(R, "video", "SCRIPT.md")
LEAD, GAP, LAST, HOLD = .6, .35, 7.0, 5.0          # seconds: before a scene's words, between them, after the very last, and for the labelled map


def script():
    """[(its drawing function, its subtitles, when each starts, how long each stays, frames)], as long as the music."""
    out = []
    with open(SCRIPT, encoding="utf8") as f:
        parts = re.split(r"^## \d+\. ", f.read(), flags=re.M)[1:]
    for p in parts:
        name = re.match(r"[^(\n]+", p)[0].strip()
        if name not in DRAW:
            sys.exit(f"SCRIPT.md: nothing here draws a scene called {name}")
        out.append((DRAW[name], re.findall(r"^\*\*(.+)\*\*\s*$", p, re.M)))
    from music import BAR, SONG
    global KEY
    KEY = sum(len(s[1]) for s in SONG[:[s[3] > 0 for s in SONG].index(True)]) * BAR
    words = sum(len(s.replace("-", " ").split()) for _, ls in out for s in ls)
    lines = sum(len(ls) for _, ls in out)
    spare = sum(len(s[1]) for s in SONG) * BAR + 3.5 - LAST - HOLD - LEAD * len(out) - (GAP + 1) * lines
    each = spare / words                            # a second for each subtitle, and this for each word
    done = []
    for i, (draw, ls) in enumerate(out):
        t, cue, stay = LEAD, [], []
        for s in ls:
            cue.append(t)
            stay.append(1 + each * len(s.replace("-", " ").split()))
            t += stay[-1] + GAP
        done.append((draw, ls, cue, stay, round((t + (LAST if i == len(out) - 1 else HOLD if draw is s_memory else 0)) * FPS)))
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


def frame(draw, sc, f):
    _, lines, cue, stay, n = sc
    t = f / FPS
    im = draw(t, cue, n / FPS)
    for s, a, b in zip(lines, cue, stay):
        if a <= t < a + b:
            caption(ImageDraw.Draw(im), s)
    return im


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
    return dict(REGS), list(NOTES)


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
    for (draw, *_, length), (rs, ns) in zip(scenes, sounds):
        for f, r in rs.items():
            regs[at + f] = r
        loud[at:at + length] = {s_race: .42, s_traffic: .24, s_intro: .2, s_end: .2}.get(draw, 0)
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
        for t in sys.argv[3:]:
            draw = draw or scenes[i][0]()
            frame(draw, scenes[i], min(int(float(t) * FPS), scenes[i][4] - 1)).save(os.path.join(OUT, f"{i}_{t}.png"))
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
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", os.path.join(R, "video", "vicdrive.mp4")], check=True)
    print(f"video/vicdrive.mp4: {sum(s[4] for s in scenes) / FPS:.1f} s, {60 / each:.0f} words a minute and a second a subtitle")
