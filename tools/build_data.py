"""Turns game.json (written by editor.html) into the assembler's data in gen/.

Everything the game needs at a fixed size is checked here, so a bad edit stops the
build with a sentence rather than a crash on the VIC."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAR_SIZES = [(14, 12), (10, 10), (8, 8), (7, 7), (5, 5), (4, 4), (2, 2)]     # near to far
SIGN_SIZES = [(8, 12), (6, 9), (4, 6), (3, 4), (1, 2)]
# which picture to use, by n >> 2 (n: 32 beside the player, 1 at the horizon); None: too far to see
CAR_MAP = [None, 6, 5, 4, 3, 2, 1, 0, 0]
SIGN_MAP = [None, 4, 3, 2, 1, 1, 0, 0, 0]
SIGN_GAP = 24                                       # stripes between road signs
MAX_SEGS, MAX_PATS, MAX_BARS = 64, 12, 32


def fail(msg):
    sys.exit("build_data.py: " + msg)


def byts(rows, w):
    """Rows of digits (2-bit pixels) -> bytes, bottom row first, centred in whole bytes."""
    n = (w + 3) // 4
    left = (n * 4 - w) // 2
    out = []
    for r in reversed(rows):
        r = ("1" * left + r).ljust(n * 4, "1").replace("0", "1")     # solid: black, not see-through
        out += [int(r[i:i + 4], 4) for i in range(0, n * 4, 4)]
    return n, out


def rng(v, lo, hi, what):
    if not isinstance(v, int) or not lo <= v <= hi:
        fail(f"{what} is {v}: it must be {lo} to {hi}")
    return v


def line(name, vals):
    out = [name] if name else []
    for i in range(0, len(vals), 16):
        out.append("        !byte " + ",".join(f"${v & 255:02x}" for v in vals[i:i + 16]))
    return "\n".join(out) + "\n"


def pack_nibbles(v):
    v = v + [0] * (len(v) & 1)
    return [v[i] | v[i + 1] << 4 for i in range(0, len(v), 2)]


def signs(length):
    """The first sign of a stage, in stripes from its start, and how many: the last is right at its end.
    (Not under 12: it would appear from nowhere, close to.)"""
    first = (length - 12) % SIGN_GAP + 12
    return first, (length - first) // SIGN_GAP + 1


def main():
    d = json.load(open(os.path.join(ROOT, "game.json")))
    g, snd, mus = d["gameplay"], d["sound"], d["music"]

    # ---- sprites. The big car has a column more each side than shows, for the player's to turn with
    for y, r in enumerate(d["car"][0]):
        if len(r) == 12:                            # (files from before that: they went round)
            d["car"][0][y] = r[-1] + r + r[0]
    spr, tab = [], []
    for name, pics, sizes, mp in (("car", d["car"], CAR_SIZES, CAR_MAP), ("sign", d["sign"], SIGN_SIZES, SIGN_MAP)):
        info = []
        if len(pics) != len(sizes):
            fail(f"{name}: expected {len(sizes)} sizes")
        for rows, (w, h) in zip(pics, sizes):
            if len(rows) != h or any(len(r) != w or set(r) - set("0123") for r in rows):
                fail(f"{name}: a picture isn't {w} x {h} pixels of 0-3")
            if w == 14:
                rows, w = [r[1:13] for r in rows], 12
            n, b = byts(rows, w)
            info.append((len(spr), n, h))
            spr += b
        tab += [(0, 1, 0) if m is None else info[m] for m in mp]
    player = [r.replace('0', '1') for r in d['car'][0]]
                            # (three bytes are always fetched, so the last reads on into the text: masked off)
    if len(spr) > 256:
        fail(f"sprites take {len(spr)} bytes: 256 at most")

    # ---- the road's edges: a kerb rw pixels wide from pixel ph, grass before and road after
    ta, tb = [], []
    for par in (0, 1):
        for rw in (1, 3):
            for ph in range(4):
                px = [0] * ph + [3 if par else 2] * rw + [1] * 8
                ta.append(int("".join(map(str, px[:4])), 4))
                tb.append(int("".join(map(str, px[4:8])), 4))

    # ---- track
    ln, cv, hl, fl, themes = [], [], [], [], []
    for s in d["stages"]:
        if not s["segs"]:
            fail(f"stage {s['name']} has no road")
        for i, (l, c, h) in enumerate(s["segs"]):
            w = f"{s['name']}, piece {i + 1}: "
            if l % 4:
                fail(w + "lengths go in fours")
            ln.append(rng(l, 4, 60, w + "length") // 4)
            cv.append(rng(c, -7, 7, w + "curve") + 8)
            hl.append(rng(h, -7, 7, w + "hill") + 8)
            fl.append(int(i == 0))
        themes.append(s)
    where = [signs(sum(p[0] for p in s["segs"])) for s in themes]
    if len(ln) > MAX_SEGS:
        fail(f"the track has {len(ln)} pieces: {MAX_SEGS} at most")
    if not 1 <= len(themes) <= 4:
        fail("there must be 1 to 4 stages")
    nseg = len(ln)
    segs = sum(([*a, *[0] * (MAX_SEGS - nseg)] for a in (ln, cv, hl, fl)), [])

    # ---- music
    pats, order = mus["patterns"], mus["order"]
    bars = len(order[0])
    if len(pats) > MAX_PATS or any(len(p) != 16 for p in pats):
        fail(f"music: {MAX_PATS} patterns of 16 steps at most")
    if len(order) != 4 or any(len(o) != bars for o in order) or not 1 <= bars <= MAX_BARS:
        fail(f"music: 4 voices, each the same 1 to {MAX_BARS} bars")
    if any(not 0 <= p < len(pats) for o in order for p in o):
        fail("music: the order uses a pattern that isn't there")
    ords = sum((o + [0] * (MAX_BARS - bars) for o in order), [])
    pat = sum(pats, [])

    sk = d["skyline"]
    if len(sk) != 8 or any(len(r) != 80 for r in sk):
        fail("the skyline must be 80 x 8")
    skyline = [int(sk[y][x:x + 8], 2) for x in range(0, 80, 8) for y in range(8)]

    # ---- the messages, two nibbles to a letter: bits 0-3, then 4 and 5 with bit 3 set on a message's last
    code, at = [], []
    for name, t in (("M_READY", "get ready"), ("M_CHECK", "new stage"), ("M_OVER", "game over"), ("M_END", "finished "), ("M_TITLE", "vicdrive/push fire")):
        at.append((name, len(code)))
        code += [ord(c) - 96 if c.isalpha() else ord(c) & 0x3F for c in t]
        code[-1] |= 0x80
    if len(code) > 64:
        fail("too much text")
    code += [0] * (64 - len(code))
    text = [c & 15 for c in code] + [c >> 4 for c in code]
    with open(os.path.join(ROOT, "gen", "texts.a"), "w", newline="\n") as f:
        f.write("".join(f"{n} = {i}\n" for n, i in at))

    with open(os.path.join(ROOT, "gen", "consts.a"), "w", newline="\n") as f:
        for k, v in dict(TOPSPEED=rng(g["topSpeed"], 100, 220, "top speed"), ACCEL=rng(g["acceleration"], 1, 4, "acceleration"),
                         BRAKE=rng(g["brake"], 1, 10, "brake"), OFFSPEED=rng(g["offroadSpeed"], 20, 200, "off-road speed"),
                         OFFSLOW=rng(g.get("offroadSlow", 6), 1, 20, "slowing on the grass"), 
                         MAXCRASH=rng(g.get("crashes", 3), 1, 9, "crashes allowed"),
                         STEER=rng(g["steer"], 1, 4, "steering"), PCOL=rng(g["playerColour"], 0, 7, "player's colour"),
                         SIGNGAP=SIGN_GAP, CCOL=rng(g["carColour"], 0, 7, "traffic colour"), STARTTIME=int(str(rng(themes[0]["time"], 1, 99, "the first stage's time")), 16),
                         NSEG=nseg, NSTAGE=len(themes), NPAT=len(pats), NBAR=bars, TEMPO=rng(mus["tempo"], 1, 20, "tempo"),
                         GAMEVOICES=2 if mus["inGame"] else 0, ENGBASE=rng(snd["engineBase"], 128, 200, "engine base"),
                         GEARTOP=rng(snd["gearTop"], 8, 120, "gear top"), GEARDROP=rng(snd["gearDrop"], 4, 119, "gear drop"),
                         OFFNOISE=rng(snd["offroad"], 0, 254, "off-road noise"), SKIDNOISE=rng(snd["skid"], 0, 254, "skid noise")).items():
            f.write(f"{k} = {v}\n")
        if snd["gearDrop"] >= snd["gearTop"]:
            fail("the gear drop must be less than the gear top")
        if snd["engineBase"] + snd["gearTop"] > 255:
            fail("engine base + gear top must be under 256")
    with open(os.path.join(ROOT, "gen", "data.a"), "w", newline="\n") as f:       # stays in memory
        f.write(line("spr", spr))
    with open(os.path.join(ROOT, "gen", "side.a"), "w", newline="\n") as f:
        f.write(line("side", [int(r[13] + r[13] + r[0] + r[0], 4) for r in player for _ in (0, 1)]))     # after the car's right edge, round to its left
    with open(os.path.join(ROOT, "gen", "low.a"), "w", newline="\n") as f:        # copied below the bitmap
        def reg(c):
            return rng(c, 0, 15, "a colour") << 4 | 8
        f.write(line("th_ga", [reg(s["grassA"]) for s in themes]) + line("th_gb", [reg(s["grassB"]) for s in themes]))
        f.write(line("th_sky", [reg(s["sky"]) for s in themes]) + line("th_mtn", [reg(rng(s["mountain"], 0, 7, "mountain colour")) for s in themes]))
        f.write(line("th_time", [int(str(rng(s["time"], 0, 99, "stage time")), 16) for s in themes]))
        f.write(line("th_spd", [rng(s["traffic"], 0, 200, "traffic speed") // 2 for s in themes]))
    with open(os.path.join(ROOT, "gen", "signs.a"), "w", newline="\n") as f:
        f.write(line("", [w[0] for w in where] + [0] * (4 - len(where))))
    fx = snd["effects"]
    if len(fx) != 4 or len(mus["scale"]) != 16:
        fail("there must be 4 sound effects and 14 notes (after two for carry on and stop)")
    with open(os.path.join(ROOT, "gen", "init.a"), "w", newline="\n") as f:       # used once, then overwritten
        f.write(line("i_taba", ta) + line("i_tabb", tb) + line("i_segs", pack_nibbles(segs + ords + text)) + line("i_pats", pack_nibbles(pat)))
        f.write(line("i_sizes", [t[0] for t in tab] + [t[1] << 4 | t[2] for t in tab]) + line("i_car", [int(r[c:c + 4], 4) for c in (1, 5, 9) for r in player]) + line("i_notes", mus["scale"] + [rng(e["voice"], 0, 3, "effect voice") for e in fx]
                                            + [e["start"] for e in fx] + [e["step"] for e in fx] + [rng(e["len"], 1, 255, "effect length") for e in fx]))
    with open(os.path.join(ROOT, "gen", "skyline.a"), "w", newline="\n") as f:
        f.write(line("", skyline))
    print(f"data: {len(spr)} bytes of sprites, {nseg} pieces of road, {len(pats)} patterns, {' + '.join(str(w[1]) for w in where)} road signs")


if __name__ == "__main__":
    main()
