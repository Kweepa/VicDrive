"""Makes video/vicdrive.mp4, the explainer. The game's own code draws the pictures and plays the sound,
in tools/vicsim.py; a Windows voice reads the words. Run build.bat first.

python video/make.py            everything
python video/make.py still N T  scene N at T seconds, to gen/v/still.png"""
import json
import os
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFont

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "tools"))
from vicsim import PALETTE, Sim, synth, title_regs

FFMPEG = r"C:\dev\ffmpeg\bin\ffmpeg.exe"
OUT = os.path.join(R, "gen", "v")
W, H, FPS, RATE = 1920, 1080, 25, 44100
BG, PANEL, INK, DIM = (16, 18, 28), (30, 34, 50), (238, 240, 248), (150, 158, 180)
YEL, RED, GRN, BLU, PUR = (240, 215, 70), (235, 95, 80), (110, 215, 110), (100, 150, 255), (190, 120, 250)
PAL = np.array(PALETTE, np.uint8)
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


# ---------- the game ----------
class Game(Sim):
    def __init__(self, stage=0, start=0, skip=62, calm=False):
        super().__init__(start=start, defines=(f"STAGE={stage}",))
        self.begin()
        self.calm, self.regs = calm, []
        for _ in range(skip):
            self.go()

    def poke(self, name, v, i=0):
        self.m[self.lab[name] + i] = v & 255

    def bend(self, curve, hill):                    # the same all along the track
        for i in range(96):
            self.m[self.lab["SEG_CUR"] + i] = curve & 15
            self.m[self.lab["SEG_HIL"] + i] = hill & 15

    def quiet(self):
        if self.calm:                               # nobody else about, and always mid-road
            for i in range(1, 5):
                self.poke("ozh", 60, i)
            self.poke("pxh", 0)
            self.poke("pxl", 0)

    def go(self, joy=0x80):
        self.quiet()
        self.frame(joy)
        self.regs.append(tuple(self.m[0x900a:0x900e]))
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
    g = Game(0, 0, 60)

    def draw(t, cue, dur):
        im = screen(g.go().picture(), 1600, 720)
        o = Image.new("RGB", (W, H), (0, 0, 0))
        o.paste(im, (160, 150))
        d = ImageDraw.Draw(o)
        text(d, 160, 70, "VicDrive", 64, YEL)
        text(d, 1760, 84, "3.5K, 25 frames a second", 44, DIM, "ra")
        return o
    draw.game = g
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
        v = round(level(t, [(0, 0), (1, 0), (cue[1], 6), (cue[1] + 1, 6), (cue[2], -7), (dur - 1.5, -7), (dur, 0)]))
        g.bend(0, v)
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
    for f in range(330):                            # somewhere with a car close ahead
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
        x0, cw = 64, 28
        text(d, x0, 158, "64 bytes of zero page: one row of the road, wider than the screen", 34, DIM)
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
            if t > cue[3]:
                text(d, 1290, 620, "The routine goes at", 38, DIM)
                text(d, 1290, 664, f"${codes[14, 1]:02X}{codes[14, 0]:02X}", 110, YEL)
        return im
    return draw


def s_memory():
    raw = os.path.getsize(os.path.join(R, "vicdrive.prg"))
    MAP = [(0x0000, 0x0100, "variables, and one row of road", BLU), (0x0100, 0x0200, "copying code, tables, stack", GRN),
           (0x0200, 0x0340, "the screen", PUR), (0x0340, 0x0400, "colour lists, tables", GRN),
           (0x1000, 0x1028, "", GRN), (0x1028, 0x1668, "the road's picture", PUR), (0x1668, 0x1708, "skyline", PUR), (0x1708, 0x2000, "program, cars, signs", BLU)]

    def draw(t, cue, dur):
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
                    name, col = "title screen and start-up", RED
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
            for a, b, name, col in ((0, 384, "the track: 4 bits a byte", YEL), (384, 512, "tune order", RED), (512, 832, "screen's colours", PUR), (832, 1024, "tune's patterns", RED)):
                x0, x1 = 300 + a * 1500 // 1024, 300 + b * 1500 // 1024
                if x1 <= 300 + wid + 1:
                    d.rectangle((x0, 750, x1 - 3, 822), fill=mix(BG, col, .6))
                    text(d, x0 + 10, 786, name, 28, INK, "lm")
            text(d, 300, 836, "Colour memory", 28, mix(BG, DIM, k))
        return im
    return draw


def s_time():
    parts = [("Road: bends, hills, kerbs", 17973, YEL), ("Rows to the screen", 7368 + 3853, BLU), ("Traffic and signs", 1147 + 472, RED),
             ("Driving, scores, sound", 32076 - 17973 - 7368 - 3853 - 1147 - 472, GRN), ("Colour changes", 2200, PUR)]
    g = Game(2, 34, 90)

    def draw(t, cue, dur):
        im, d = page("25 frames a second")
        im.paste(screen(g.go().picture(), 800, 360), (1040, 140))
        text(d, 80, 170, "Two TV frames", 40, DIM)
        text(d, 80, 215, "44,304 cycles", 100, INK)
        x, sc = 80, 1760 / 44304
        d.rectangle((80, 560, 1840, 680), fill=PANEL)
        for i, (name, c, col) in enumerate(parts):
            k = ease((t - cue[1] - i * .5) / .5)
            if k:
                d.rectangle((x, 560, x + c * sc * k, 680), fill=col)
                r, q = divmod(i, 3)
                xx, yy = 80 + q * 600, 730 + r * 60
                d.rectangle((xx, yy + 4, xx + 34, yy + 38), fill=col)
                text(d, xx + 50, yy, f"{name}  {c:,}", 34)
            x += c * sc
        if t > cue[2]:
            text(d, (x + 1840) / 2, 620, f"{44304 - sum(p[1] for p in parts):,} spare", 40, INK, "mm")
        return im
    return draw


def s_editor():
    ims = [Image.open(os.path.join(R, "video", f"editor{i}.jpg")).convert("RGB") for i in (1, 2, 3)]
    ims = [i.resize((round(i.width * 740 / i.height), 740), 1) for i in ims]

    def draw(t, cue, dur):
        im, d = page("Make your own")
        i = min(2, int(t / dur * 3))
        im.paste(ims[i], ((W - ims[i].width) // 2, 140))
        return im
    return draw


def s_end():
    g = Game(3, 49, 90)

    def draw(t, cue, dur):
        o = Image.new("RGB", (W, H), (0, 0, 0))
        o.paste(screen(g.go().picture(), 1600, 720), (160, 150))
        d = ImageDraw.Draw(o)
        text(d, 160, 70, "VicDrive", 64, YEL)
        text(d, 1760, 84, "unexpanded VIC-20, PAL", 44, DIM, "ra")
        k = ease((t - dur + 1) / 1)
        return Image.blend(o, Image.new("RGB", (W, H)), k) if k else o
    draw.game = g
    return draw


SCENES = [
    (s_intro, 3.0, 1.0, ["This is VicDrive, a racing game for the VIC 20 with no memory expansion.", "It has bends, hills, traffic and a tune, and it redraws the road twenty five times a second.",
                       "Here's how all that fits in three and a half K."]),
    (s_chars, .5, 1.0, ["The VIC has no sprites and no bitmap mode, only characters.", "So each of these two hundred characters is given its own place on the screen, and the game draws by changing their shapes.",
                      "That makes a picture eighty fat pixels across, and eighty lines high."]),
    (s_rows, .5, 1.5, ["The road is drawn from the bottom of the screen up.", "Each step is a little further away, and there the road is narrower.", "It's forty pixels either side at the bottom, and five at the horizon.",
                     "The copying goes round the player's own car, which only changes when it leans into a turn."]),
    (s_bends, .5, 1.0, ["Each piece of the track has a number for how hard it bends.", "At every step, that number is added to a sideways amount, and the sideways amount moves the middle of the road.",
                      "Adding twice makes a parabola, and that looks just like a bend."]),
    (s_hills, .5, 2.0, ["Hills are the same trick, but up and down.", "The number changes how far up the screen each step goes, so the road can climb, or drop away.",
                      "Over a crest, many steps land on a row that's already drawn. There's nothing more to see there, so the game skips them."]),
    (s_buffer, .5, 1.0, ["Every row is made off screen first, with its kerbs, white line, signs and cars.", "Then it's copied across in one go, by twenty loads and forty stores.",
                       "The screen only ever gets finished rows, so nothing flickers, and there's no need for a second picture in memory."]),
    (s_colours, .5, 1.5, ["The sky, the mountains and the stripes in the grass are all the one background colour.", "A timer interrupts the processor as the TV beam comes down, and changes it. The times add up to exactly one frame, so it never drifts.",
                        "But the interrupt's address is kept in memory that the screen is using, in the bottom left corner.", "The two characters there are always fourteen and twenty four. So the routine was simply put where they point."]),
    (s_memory, .5, 1.5, ["The file is packed, and unpacks to fill all of the memory there is.", "The title screen sits where the road will be drawn, so once you start racing, it's gone.",
                       "The track and the tune are hidden in spare colour memory, which only holds four bits in each byte."]),
    (s_time, .5, 1.5, ["At twenty five frames a second, there are about forty four thousand cycles for each one.", "An ordinary frame takes about thirty four thousand, and more than half of that is working out the road.",
                     "What's left over is for the busy moments, with traffic all around you."]),
    (s_editor, .5, 1.0, ["The track, the graphics, the sounds and the music can all be changed in the editor.", "It draws the road with the game's own sums, so you can drive along the track while you build it."]),
    (s_end, 1.0, 4.0, ["That's VicDrive. Mind the traffic."]),
]


def speak():
    """Each sentence as a WAV, by a voice that comes with Windows."""
    jobs = [(os.path.join(OUT, f"w{i}_{j}.wav"), s) for i, sc in enumerate(SCENES) for j, s in enumerate(sc[3])]
    with open(os.path.join(OUT, "words.json"), "w", encoding="utf8") as f:
        json.dump([{"f": f_, "s": s} for f_, s in jobs], f)
    ps = r"""
$c = New-Object -ComObject SAPI.SpObjectTokenCategory
$c.SetId('HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices', $false)
$v = New-Object -ComObject SAPI.SpVoice
foreach ($t in $c.EnumerateTokens()) { if ($t.GetDescription() -like '*Mark*') { $v.Voice = $t } }
$jobs = Get-Content -Raw -Encoding UTF8 '%s' | ConvertFrom-Json
foreach ($j in $jobs) {
  $o = New-Object -ComObject SAPI.SpFileStream
  $o.Format.Type = 34
  $o.Open($j.f, 3)
  $v.AudioOutputStream = $o
  [void]$v.Speak($j.s)
  $o.Close()
}""" % os.path.join(OUT, "words.json")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)


def words(i):
    """Scene i's sentences as samples, when each starts, and how many frames the scene has."""
    _, lead, tail, lines = SCENES[i]
    t, cue, snd = lead, [], []
    for j in range(len(lines)):
        with wave.open(os.path.join(OUT, f"w{i}_{j}.wav")) as w:
            assert w.getframerate() == RATE and w.getnchannels() == 1
            a = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
        loud = np.nonzero(abs(a) > .01)[0]          # without the silence round it
        a = a[max(0, loud[0] - 400):loud[-1] + 2000]
        cue.append(t)
        snd.append(a)
        t += len(a) / RATE + .4
    return snd, cue, int((t + tail) * FPS)


def caption(d, s):
    out, f = [""], font(40, "segoeui")
    for w in s.split():
        if f.getlength(out[-1] + " " + w) > 1560:
            out.append("")
        out[-1] = (out[-1] + " " + w).strip()
    for k, l in enumerate(out):
        text(d, W // 2, 975 + (k - (len(out) - 1) / 2) * 50, l, 40, INK, "mm", "segoeui")


def frame(draw, i, f, cue, n, snd):
    t = f / FPS
    im = draw(t, cue, n / FPS)
    j = max([k for k, c in enumerate(cue) if t >= c - .05], default=-1)
    if j >= 0 and t < cue[j] + len(snd[j]) / RATE + .5:
        caption(ImageDraw.Draw(im), SCENES[i][3][j])
    return im


def scene(i):
    snd, cue, n = words(i)
    draw = SCENES[i][0]()
    first = len(draw.game.regs) if hasattr(draw, "game") else 0
    p = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", os.path.join(OUT, f"s{i}.mp4")], stdin=subprocess.PIPE)
    for f in range(n):
        p.stdin.write(frame(draw, i, f, cue, n, snd).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"scene {i}: ffmpeg failed")
    return i, draw.game.regs[first:] if hasattr(draw, "game") else None


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    os.chdir(R)
    if sys.argv[1:2] == ["still"]:
        i, t = int(sys.argv[2]), float(sys.argv[3])
        snd, cue, n = words(i)
        t = min(t, n / FPS - .1)
        frame(SCENES[i][0](), i, int(t * FPS), cue, n, snd).save(sys.argv[4] if len(sys.argv) > 4 else os.path.join(OUT, "still.png"))
        sys.exit()
    speak()
    if sys.argv[1:2] == ["speak"]:
        print([round(words(i)[2] / FPS, 1) for i in range(len(SCENES))], sum(words(i)[2] for i in range(len(SCENES))) / FPS)
        sys.exit()
    with ProcessPoolExecutor(6) as ex:
        tune = ex.submit(title_regs, 82)                 # once round is 32 bars x 16 steps x 3 frames of 50
        regs = dict(ex.map(scene, range(len(SCENES))))
        tune = synth(tune.result())
    total = sum(words(i)[2] for i in range(len(SCENES))) * RATE // FPS
    speech, under = np.zeros(total), np.zeros(total)
    at = 0
    for i in range(len(SCENES)):
        snd, cue, n = words(i)
        for a, c in zip(snd, cue):
            k = at + int(c * RATE)
            speech[k:k + len(a)] += a
        length = n * RATE // FPS
        if regs[i]:
            g = synth(regs[i])[:length]
            under[at:at + len(g)] += g * .5
        else:
            under[at:at + length] += np.resize(tune, total)[at:at + length] * .16
        at += length
    # the game and the tune make way for the voice
    k = RATE // 5
    env = np.convolve((abs(speech) > .01).astype(float), np.ones(k) / k, "same")
    env = np.convolve(np.minimum(1, env * 3), np.ones(k) / k, "same")
    a = speech * .9 + under * (1 - .65 * env)
    fade = RATE
    a[-fade:] *= np.linspace(1, 0, fade)
    a *= .9 / abs(a).max()
    with wave.open(os.path.join(OUT, "sound.wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes((a * 32767).astype("<i2").tobytes())
    with open(os.path.join(OUT, "list.txt"), "w") as f:
        f.writelines(f"file 's{i}.mp4'\n" for i in range(len(SCENES)))
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-i", os.path.join(OUT, "list.txt"), "-i", os.path.join(OUT, "sound.wav"),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", os.path.join(R, "video", "vicdrive.mp4")], check=True)
    print(f"video/vicdrive.mp4: {total / RATE:.0f} s")
