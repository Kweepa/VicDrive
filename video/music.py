"""The explainer's music: the game's tune, arranged for more than a VIC. Needs only numpy (and ffmpeg for .m4a).

python video/music.py OUT.wav|OUT.m4a

The game's own bass line, arpeggios, melody and beat are the "theme" sections; the others are new.
It's written in A minor, 16 steps to a bar, and moved to the game's key (D sharp minor) by SHIFT."""
import os
import subprocess
import sys
import wave
import numpy as np

RATE = 44100
STEP = .12                                          # the game's: 3 frames of 1/25 s, so 125 beats a minute
BAR = 16 * STEP
SHIFT = -6
FFMPEG = r"C:\dev\ffmpeg\bin\ffmpeg.exe"
NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
CHORD = {"Am": "A C E", "F": "F A C", "G": "G B D", "Em": "E G B", "E": "E G# B", "C": "C E G", "Dm": "D F A"}
RNG = np.random.default_rng(5)


def midi(name):                                     # "G#5"
    return NOTE[name[0]] + ("#" in name) + 12 * (int(name[-1]) + 1)


def tones(chord, low):
    """The chord's three notes, going up from the first at or above low."""
    out = []
    for n in CHORD[chord].split():
        m = midi(n + "0")
        while m < (out[-1] if out else low):
            m += 12
        out.append(m)
    return out


# ---------- sounds ----------
CACHE = {}


def tone(m, secs, shape, cut, cut2, decay, vib=0.0, det=0.0):
    """A note with its harmonics added one by one, so nothing aliases. The filter falls from cut to cut2 Hz."""
    key = (m, round(secs, 4), shape, cut, cut2, decay, vib, det)
    if key not in CACHE:
        n = int(secs * RATE)
        t = np.arange(n, dtype=np.float32) / RATE
        f = 440 * 2 ** ((m + SHIFT - 69 + det) / 12)
        ph = 2 * np.pi * f * t
        if vib:
            ph = ph + f * vib / 5.5 * np.minimum(1, np.maximum(0, t - .18) * 5) * (1 - np.cos(2 * np.pi * 5.5 * t))
        fc = cut2 + (cut - cut2) * np.exp(-t / decay)
        out = np.zeros(n, np.float32)
        for k in range(1, int(min(60, 15000 / f)) + 1):
            a = {"saw": 1 / k, "square": (k % 2) / k, "pulse": np.sin(np.pi * k * .3) / k}[shape]
            if abs(a) > 1e-4:
                out += a * np.sin(k * ph + k * .7) / (1 + (k * f / fc) ** 4)
        CACHE[key] = out
    return CACHE[key]


def shape(a, attack, release, hold=1.0):
    n = len(a)
    e = np.ones(n, np.float32)
    i, r = min(n, max(1, int(attack * RATE))), min(n, max(1, int(release * RATE)))
    e[:i] = np.linspace(0, 1, i)
    e[-r:] *= np.linspace(1, 0, r) ** 1.5
    return a * e * hold ** (np.arange(n) / RATE)


def band(a, lo, hi):
    f = np.fft.rfftfreq(len(a), 1 / RATE)
    return np.fft.irfft(np.fft.rfft(a) / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4), len(a))


def drums():
    def t(s):
        return np.arange(int(s * RATE)) / RATE

    def noise(s):
        return RNG.standard_normal(int(s * RATE))

    k = t(.32)
    kick = np.sin(2 * np.pi * (47 * k + 5.2 * (1 - np.exp(-k * 32)))) * np.exp(-k * 9) + band(noise(.32), 1800, 7000) * np.exp(-k * 260) * .5
    s = t(.26)
    snare = band(noise(.26), 900, 9000) * np.exp(-s * 17) * .75 + np.sin(2 * np.pi * (185 * s + 1.2 * (1 - np.exp(-s * 60)))) * np.exp(-s * 24) * .8
    c = t(.3)
    clap = band(noise(.3), 1000, 5000) * (np.exp(-c * 18) * .5 + sum(np.exp(-np.maximum(0, c - d) * 260) * (c >= d) for d in (0, .011, .023)))
    h = t(.05)
    o = t(.24)
    y = t(2.4)
    out = dict(kick=kick, snare=snare, clap=clap * .6, hat=band(noise(.05), 7500, 16000) * np.exp(-h * 90), open=band(noise(.24), 6500, 15000) * np.exp(-o * 14),
               crash=band(noise(2.4), 3500, 14000) * np.exp(-y * 2.1))
    for i, f in enumerate((150, 112, 82)):
        v = t(.34)
        out[f"tom{i}"] = np.sin(2 * np.pi * (f * v + 1.6 * (1 - np.exp(-v * 24)))) * np.exp(-v * 9)
    for a in out.values():
        a[-200:] *= np.linspace(1, 0, 200)
    return out


# ---------- the parts, 16 steps a bar: (step, how many, note) ----------
def tune(s):                                        # "0:2 E5, 2:2 E5"
    out = []
    for w in s.split(","):
        at, n = w.split()
        a, b = at.split(":")
        out.append((int(a), int(b), midi(n)))
    return out


HOOK1 = tune("0:2 E5,2:2 E5,4:2 D5,6:2 C5,8:3 D5,11:1 C5,12:4 A4")      # the game's
HOOK2 = tune("0:2 D5,2:2 D5,4:2 C5,6:2 B4,8:3 C5,11:1 B4,12:4 G4")
THEME = [HOOK1, HOOK1, HOOK2, HOOK2, HOOK1, HOOK1, HOOK2, tune("0:3 E5,3:3 D5,6:2 B4,8:4 E5,12:4 G5")]
THEME2 = [HOOK1, tune("0:2 E5,2:2 E5,4:2 G5,6:2 E5,8:3 D5,11:1 C5,12:4 A4"), HOOK2, tune("0:3 B4,3:3 D5,6:6 G5,12:2 F5,14:2 D5"),
          HOOK1, tune("0:2 A5,2:2 A5,4:2 G5,6:2 E5,8:3 G5,11:1 E5,12:4 C5"), HOOK2, tune("0:6 E5,6:6 B5,12:4 G5")]
CHORUS = [tune("0:3 A4,3:3 C5,6:6 F5,12:4 E5"), tune("0:6 D5,6:4 B4,10:2 G4,12:4 B4"), tune("0:3 C5,3:3 E5,6:6 A5,12:4 G5"), tune("0:12 E5,12:2 D5,14:2 C5"),
          tune("0:3 A4,3:3 C5,6:6 F5,12:4 G5"), tune("0:3 B5,3:3 A5,6:6 G5,12:4 D5"), tune("0:6 E5,6:6 G5,12:4 C6"), tune("0:8 B5,8:4 G#5,12:4 E5")]
SOLO = [tune("0:1 D5,1:1 E5,2:1 F5,3:1 A5,4:2 F5,6:2 D5,8:1 E5,9:1 F5,10:2 G5,12:2 F5,14:2 E5"),
        tune("0:3 C5,3:1 D5,4:2 E5,6:4 A5,10:2 G5,12:2 E5,14:2 C5"),
        tune("0:1 B4,1:1 C5,2:1 D5,3:1 E5,4:2 G#5,6:2 E5,8:2 B5,10:2 A5,12:2 G#5,14:2 E5"),
        tune("0:6 A5,6:1 G5,7:1 E5,8:2 C5,10:2 E5,12:4 A4"),
        tune("0:2 F5,2:1 E5,3:1 D5,4:2 A5,6:2 F5,8:2 D6,10:2 C6,12:2 A5,14:2 F5"),
        tune("0:2 E5,2:1 D5,3:1 C5,4:2 A5,6:2 E5,8:2 C6,10:2 B5,12:2 A5,14:2 E5"),
        tune("0:3 F5,3:3 A5,6:2 C6,8:3 A5,11:3 F5,14:2 D5"), tune("0:4 E5,4:4 G#5,8:4 B5,12:2 D6,14:2 B5")]
BRIDGE = [tune("0:4 G5,4:4 E5,8:6 C5,14:2 D5"), tune("0:8 D5,8:4 B4,12:4 G4"), tune("0:4 C5,4:4 E5,8:6 A5,14:2 B5"), tune("0:8 B5,8:4 G5,12:4 E5"),
          tune("0:4 A5,4:4 F5,8:6 C5,14:2 F5"), tune("0:8 E5,8:4 G5,12:4 C6"), tune("0:6 A5,6:6 F5,12:4 D5"), tune("0:8 E5,8:4 G#5,12:4 B5")]
NIGHT = [tune("0:10 E5,10:2 D5,12:4 C5"), tune("0:12 D5,12:4 B4"), tune("0:6 C5,6:6 A4,12:4 E5"), tune("0:14 E5,14:2 G5"),
         tune("0:10 A5,10:2 G5,12:4 F5"), tune("0:12 E5,12:4 G5"), tune("0:6 F5,6:6 D5,12:4 A4"), tune("0:16 B4")]
ROAD = [tune("0:1 A4,2:1 A4,3:1 C5,5:1 D5,6:2 E5,10:2 D5,12:2 C5,14:2 D5"), tune("0:3 E5,3:3 G5,6:4 E5,12:2 D5,14:2 E5"),
        tune("0:1 F5,2:1 F5,3:1 E5,5:1 D5,6:2 C5,10:2 D5,12:2 E5,14:2 F5"), tune("0:3 G5,3:3 F5,6:4 D5,12:4 B4"),
        tune("0:1 A4,2:1 A4,3:1 C5,5:1 D5,6:2 E5,10:2 G5,12:2 A5,14:2 G5"), tune("0:3 E5,3:3 A5,6:4 G5,12:2 E5,14:2 D5"),
        tune("0:1 C5,2:1 C5,3:1 D5,5:1 E5,6:2 F5,10:2 A5,12:2 G5,14:2 F5"), tune("0:6 E5,6:4 G5,10:2 F#5,12:4 E5")]
SOLO2 = [tune("0:3 E5,3:3 G5,6:2 C6,8:3 B5,11:3 G5,14:2 E5"), tune("0:2 D5,2:2 G5,4:2 B5,6:2 D6,8:4 B5,12:2 A5,14:2 G5"),
         tune("0:1 A5,1:1 B5,2:2 C6,4:2 A5,6:2 E5,8:1 A5,9:1 B5,10:2 C6,12:4 E6"), tune("0:4 B5,4:2 G5,6:6 E5,12:2 G5,14:2 B5"),
         tune("0:3 A5,3:3 F5,6:2 C5,8:3 F5,11:3 A5,14:2 C6"), tune("0:2 G5,2:2 E5,4:2 C5,6:2 E5,8:4 G5,12:4 C6"),
         tune("0:1 D5,1:1 E5,2:1 F5,3:1 A5,4:4 D6,8:2 C6,10:2 A5,12:2 F5,14:2 D5"), tune("0:4 E5,4:4 G#5,8:4 B5,12:4 E6")]
GAME = ["Am", "Am", "F", "G", "Am", "Am", "F", "Em"]
LIFT = ["F", "G", "Am", "Am", "F", "G", "C", "E"]
OPEN = ["C", "G", "Am", "Em", "F", "C", "Dm", "E"]
DARK = ["Dm", "Am", "E", "Am", "Dm", "Am", "F", "E"]
# name, chords, melody, up how many semitones, what plays
SONG = [("intro", GAME, None, 0, "arp rise"),
        ("theme, no tune", GAME, None, 0, "bass drums arp"),
        ("theme", GAME, THEME, 0, "bass drums arp lead"),
        ("chorus", LIFT, CHORUS, 0, "octaves drums ride pad lead echo"),
        ("quiet", DARK + ["F", "G", "Am", "E"], None, 0, "pad pluck low half"),
        ("theme again", GAME, THEME2, 0, "bass drums arp lead third"),
        ("solo", DARK, SOLO, 0, "octaves drums ride pad solo"),
        ("bridge", OPEN, BRIDGE, 0, "bass drums pad pluck lead echo"),
        ("night", OPEN, NIGHT, 0, "pad soft pluck half"),
        ("road, no tune", GAME, None, 0, "octaves drums pluck"),
        ("road", GAME, ROAD, 0, "bass drums arp lead"),
        ("chorus again", LIFT, CHORUS, 0, "octaves drums ride pad lead third"),
        ("breath", DARK + ["F", "G", "Am", "E"], None, 0, "arp low half"),
        ("road again", GAME, ROAD, 0, "octaves drums ride pad lead echo"),
        ("second solo", OPEN, SOLO2, 0, "bass drums ride pad solo"),
        ("bridge again", OPEN, BRIDGE, 0, "octaves drums arp lead third"),
        ("night again", OPEN, NIGHT, 0, "pad pulse soft half"),
        ("theme once more", GAME, THEME, 0, "bass drums pluck lead echo"),
        ("hush", LIFT, CHORUS, 0, "pad soft pluck low"),
        ("build", ["F", "G", "Am", "E"], None, 0, "pad pulse roll rise"),
        ("chorus, up", LIFT, CHORUS, 2, "octaves drums ride pad lead third echo arp"),
        ("theme, up", GAME, THEME2, 2, "bass drums ride arp pad lead third"),
        ("last chorus", LIFT, CHORUS, 2, "octaves drums ride pad lead third echo arp"),
        ("end", ["Am", "F", "G", "Am"], [HOOK1, None, tune("0:4 D5,4:4 G5,8:8 B5"), None], 2, "bass drums arp lead end")]


def scale_below(m, chord):                          # a harmony: a third or so below, in the chord
    under = [t + o for t in tones(chord, 48) for o in range(-12, 48, 12)]
    return max(x for x in under if x <= m - 3)


def make():
    bars = sum(len(s[1]) for s in SONG)
    size = int((bars * BAR + 5) * RATE)
    dry, wet, duck, beat = (np.zeros((2, size), np.float32) for _ in range(4))      # beat isn't ducked by the kick
    kicks, kit, marks = [], drums(), []

    def put(bus, a, at, gain, pan=0.0, send=0.0):
        i = int(at * RATE)
        a = a[:size - i]
        for ch, g in ((0, np.cos((pan + 1) * np.pi / 4)), (1, np.sin((pan + 1) * np.pi / 4))):
            bus[ch, i:i + len(a)] += a * g * gain * 1.414
            if send:
                wet[ch, i:i + len(a)] += a * g * gain * send

    bar = 0
    for name, chords, melody, up, plays in SONG:
        on = set(plays.split())
        marks.append((bar * BAR, name))
        for b, ch in enumerate(chords):
            at, last = bar * BAR, b == len(chords) - 1
            bright = (b + 1) / len(chords) if "rise" in on else 1
            root = tones(ch, midi("E1"))[0] + up
            final = "end" in on and last

            if "bass" in on and not final:          # the game's line: root, with the octave on 4 and 12
                for s in (0, 2, 3, 4, 6, 7, 8, 10, 11, 12, 14, 15) if b % 4 == 3 else (0, 2, 3, 4, 6, 7, 8, 10, 11, 12, 14):
                    m = root + (12 if s in (4, 12) else 0) + (7 if b % 4 == 3 and s == 15 else 0)
                    long = STEP * (1.8 if s in (0, 4, 8, 12, 14) else .95)
                    a = .5 * tone(m, long, "saw", 2400, 420, .08) + .6 * tone(m + 12, long, "saw", 2600, 500, .08)
                    put(duck, shape(a, .003, .03), at + s * STEP, .24)
            if "octaves" in on and not final:
                for s in range(0, 16, 2):
                    m = root + (12 if s % 4 == 2 else 0)
                    a = .5 * tone(m, STEP * 1.7, "saw", 2800, 500, .09) + .6 * tone(m + 12, STEP * 1.7, "saw", 3000, 600, .09)
                    put(duck, shape(a, .003, .04), at + s * STEP, .24)
            if "low" in on:
                for s, n in ((0, 7), (8, 3), (11, 5)):
                    put(duck, shape(.4 * tone(root, n * STEP, "saw", 500, 200, .3) + .6 * tone(root + 12, n * STEP, "saw", 900, 300, .3), .01, .08), at + s * STEP, .16)
            if "pulse" in on:
                for s in range(16):
                    put(duck, shape(tone(root + 12, STEP * .8, "saw", 500 + 3000 * bright, 300 + 900 * bright, .06), .003, .02), at + s * STEP, .16)

            t3 = tones(ch, midi("G3"))
            if "arp" in on and not final:           # up and down the chord, as in the game, but not always the same way
                order = ((0, 1, 2, 1), (0, 1, 2, 1), (0, 1, 2, 3), (3, 2, 1, 2))[(b // 2 + bar // 8) % 4]
                notes = t3 + [t3[0] + 12]
                for s in range(16):
                    m = notes[order[s % 4]] + up + (12 if s >= 8 and b % 2 else 0)
                    a = shape(tone(m, STEP * 1.1, "pulse", 900 + 6500 * bright ** 2, 700 + 2300 * bright ** 2, .09), .002, .05, .02)
                    put(duck, a, at + s * STEP, .17 if "lead" in on else .24, -.55 if s % 2 else .55, .3)
            if "pluck" in on:
                for s, k in ((0, 0), (3, 1), (6, 2), (8, 3), (11, 2), (14, 1)):
                    m = (t3 + [t3[0] + 12])[k] + 12 + up
                    put(duck, shape(tone(m, .5, "pulse", 5000, 1200, .09), .002, .3, .01), at + s * STEP, .24, (-.5, .1, .5, -.1)[k], .7)
            if "pad" in on or final:
                long = BAR * (2.2 if final else 1.04)
                for i, m in enumerate(tones(ch, midi("E3"))):
                    for det, pan in ((-.09, -.8), (.02, 0), (.1, .8)):
                        put(duck, shape(tone(m + up, long, "saw", 900 + 2200 * bright, 1500, 1.0, det=det), .12, .3 if not final else 2.5), at, .06, pan, .5)

            line = melody[b] if melody else None
            for s, n, m in line or []:
                secs, m = n * STEP, m + up
                if "soft" in on:
                    put(duck, shape(tone(m, secs * 1.1, "square", 2600, 1800, .3, .008), .03, .1), at + s * STEP, .2, 0, .9)
                    continue
                solo = "solo" in on
                for det, pan in ((-.06, -.35), (.06, .35)):
                    a = tone(m, secs * .98 + .03, "saw" if solo else "pulse", 8500, 4800, .3, .009, det)
                    put(dry, shape(a, .004, .04), at + s * STEP, .21, pan, .35)
                put(dry, shape(tone(m - 12, secs * .98, "square", 1500, 900, .2), .004, .04), at + s * STEP, .07)
                if "third" in on:
                    put(dry, shape(tone(scale_below(m - up, ch) + up, secs * .98, "pulse", 3200, 1700, .25, .008), .005, .04), at + s * STEP, .12, .5, .35)
                if ("echo" in on or solo) and n >= 2:
                    for r in (1, 2):
                        put(dry, shape(tone(m, min(secs, .3), "pulse", 2200, 900, .15), .004, .1), at + (s + 3 * r) * STEP, .06 / r, -.7 if r == 1 else .7, .4)

            def hit(what, s, g, pan=0.0, send=0.0):
                put(beat, kit[what], at + s * STEP, g, pan, send)
                if what == "kick":
                    kicks.append(at + s * STEP)

            fill = last and "drums" in on and "end" not in on
            if "drums" in on and not final:
                for s in ((0, 8, 10) if b % 2 == 0 else (0, 6, 8, 10)) if "bass" in on else (0, 4, 8, 12):
                    if not (fill and s >= 8):
                        hit("kick", s, .62)
                for s in (4, 12):
                    if not (fill and s >= 8):
                        hit("snare", s, .62, 0, .18)
                        hit("clap", s, .3 if "ride" in on else .15, .1, .25)
                if b % 4 == 1:
                    hit("snare", 15, .15)
                for s in range(16):
                    hit("hat", s, (.42 if s % 4 == 2 else .24 if s % 2 == 0 else .14) * (1 if not fill or s < 12 else 0), .3)
                if "ride" in on:
                    for s in (2, 6, 10, 14):
                        hit("open", s, .26, -.3)
                if fill:
                    kind = (bar // 8) % 3
                    for s, w, g in [[(8, "snare", .4), (10, "snare", .3), (11, "snare", .35), (12, "tom0", .6), (13, "tom0", .5), (14, "tom1", .6), (15, "tom2", .7)],
                                    [(8, "tom0", .6), (9, "tom0", .4), (10, "tom1", .6), (12, "tom1", .5), (13, "tom2", .6), (14, "snare", .5), (15, "snare", .55)],
                                    [(8, "kick", .8), (10, "snare", .4), (12, "snare", .45), (13, "snare", .35), (14, "snare", .5), (15, "snare", .6)]][kind]:
                        hit(w, s, g, {"tom0": -.4, "tom2": .4}.get(w, 0), .15)
            if "half" in on:
                hit("kick", 0, .45)
                hit("kick", 10, .32)
                hit("snare", 8, .3, 0, .7)
                for s in range(0, 16, 4):
                    hit("hat", s + 2, .26, .3)
            if "roll" in on:
                for s in (0, 4, 8, 12):
                    hit("kick", s, .5)
                for s in range(0, 16, (4, 4, 2, 1)[b]):
                    hit("snare", s, .12 + .3 * (b * 16 + s) / 64, 0, .2)
            if b == 0 and ("drums" in on or name in ("quiet", "hush")) or final:
                hit("crash", 0, .3, -.2, .3)
            if final:
                hit("kick", 0, .9)
                put(duck, shape(tone(root, BAR * 2, "saw", 1500, 300, .5) + tone(root + 12, BAR * 2, "saw", 1500, 400, .5), .004, 1.5), at, .2)
                put(dry, shape(tone(midi("A4") + up, BAR * 1.6, "pulse", 3500, 900, .6, .008), .004, 1.4), at, .2, 0, .5)
            if "rise" in on and last:               # wind up to what's next
                n = int(BAR * RATE)
                u = np.linspace(0, 1, n)
                put(dry, band(RNG.standard_normal(n), 1500, 9000) * u ** 3, at, .16, 0, .3)
            bar += 1

    # the bass and chords dip under each kick
    env = np.ones(size, np.float32)
    d = 1 - .55 * np.exp(-np.arange(int(.22 * RATE)) / RATE / .07)
    for k in kicks:
        i = int(k * RATE)
        env[i:i + len(d)] = np.minimum(env[i:i + len(d)], d[:size - i])
    # a room
    n = int(1.7 * RATE)
    fft = 1 << int(np.ceil(np.log2(size + n)))
    mix = dry + duck * env + beat
    for ch in range(2):
        room = band(RNG.standard_normal(n), 250, 6000) * np.exp(-np.arange(n) / RATE * 3.6)
        room[:int(.012 * RATE)] = 0
        room /= np.sqrt((room ** 2).sum())
        mix[ch] += np.fft.irfft(np.fft.rfft(wet[ch], fft) * np.fft.rfft(room, fft), fft)[:size] * .5
    mix = np.stack([band(m, 32, 18000) for m in mix])
    mix = np.tanh(mix * .95 / np.percentile(abs(mix), 99.9))        # soft edges for the peaks
    mix *= .89 / abs(mix).max()
    end = int((bars * BAR + 3.5) * RATE)
    mix = mix[:, :end]
    mix[:, -RATE:] *= np.linspace(1, 0, RATE)
    return mix, marks


def save(path, mix):
    wav = path if path.endswith(".wav") else path + ".tmp.wav"
    with wave.open(wav, "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes((mix.T * 32767).astype("<i2").tobytes())
    if wav != path:
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", wav, "-c:a", "aac", "-b:a", "224k", path], check=True)
        os.remove(wav)


if __name__ == "__main__":
    mix, marks = make()
    save(sys.argv[1], mix)
    for t, name in marks:
        print(f"{int(t // 60)}:{t % 60:04.1f}  {name}")
    print(f"{mix.shape[1] / RATE:.1f} s")
