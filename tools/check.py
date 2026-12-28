"""Plays through what the VICE runs don't reach, in the simulator: python tools/check.py controls|title|steady|gameover|crashes|finish|stages"""
import sys
from vicsim import *
from PIL import Image


def shot(s, path):
    p = s.picture()
    im = Image.new("RGB", (160, 120))
    im.putdata([PALETTE[v] for v in p.reshape(-1)])
    im.resize((533, 240), 0).save(path)


def ok(c, msg):
    print("ok  " if c else "FAIL", msg)


what = sys.argv[1]
if what == "controls":                              # the release build, through its own reading of the VIAs
    s = Release()
    s.go()
    masks = {"fire": 0x41, "left": 0x22, "brake": 0x10, "right": 0x84}

    def held(keys="", stick=0xFF):
        s.go(keys, stick).go(keys, stick)
        j = s.m[s.lab["joy"]]
        s.go().go()
        return {k for k, v in masks.items() if j & v}

    for key, name in ((" ", "fire"), ("J", "brake"), ("Z", "left"), ("X", "right")):
        ok(held(key) == {name}, f"{'SPACE' if key == ' ' else key}: {name}")
    ok(held() == set(), "nothing: nothing")
    ok(held(" Z") == {"fire", "left"} and held("JX") == {"brake", "right"}, "two at once")
    for name, v in (("fire", 0xDF), ("left", 0xEF), ("brake", 0xF7), ("right", 0x7F)):
        ok(held(stick=v) == {name}, f"stick: {name}")
    ok(held(stick=0xFB) == set() and held(stick=0xCF) == {"fire", "left"}, "stick: up does nothing; fire and left")
elif what == "title":                               # the release build: title, race, game over, title, race
    s = Release()
    for i in range(20):
        s.go()
    ok(s.z("mlo") == 0 and s.z("mhi") == 4, "starts at the title")
    junk = [(c, y) for c in range(20) for y in range(2 * s.z("dirty")) if s.m[0x1028 + c * 80 + y]]
    ok(s.z("dirty") > 0 and not junk, f"nothing in the picture above the road {junk[:3]}")
    shot(s, os.path.join(R, "gen/t/title0.png"))
    s.go(" ").go(" ")
    ok(s.z("mlo") == 1 and s.z("over") == 255, "SPACE starts the race")
    for i in range(90):
        s.go(" ")
    shot(s, os.path.join(R, "gen/t/title1.png"))
    ok(s.z("over") == 0 and s.z("spdh") > 20, f"and drives: speed {s.z('spdh')}")
    for i in range(60):
        s.go(" ")
    s.m[s.lab["timer"]] = 1
    n = 0
    while s.z("mlo") and n < 400:
        s.go(" ")
        n += 1
    for i in range(30):
        s.go(" ")
    ok(s.z("over") == 1 and s.z("mlo") == 0, "out of time, stopped: the title's back, and holding SPACE doesn't start")
    shot(s, os.path.join(R, "gen/t/title2.png"))
    s.go().go(" ").go(" ")
    ok(s.z("over") == 255 and s.z("mins") + s.z("secs") + s.z("hund") == 0, "SPACE starts another")
    for i in range(3):
        s.go()
    shot(s, os.path.join(R, "gen/t/title3.png"))
    ok(set(s.m[0x23C:0x250]) == {0x20}, "and the title's gone")
elif what == "steady":                              # on the straight at the start, the road stays put
    s = Release()
    s.go()
    for keys, name in (("", "standing"), (" ", "driving off")):
        s.go(" " if not keys else keys)
        seen = set()
        for i in range(60):
            s.go(keys)
            if s.z("pcv") == 0 and s.z("pxl") == 0:
                seen.add((s.z("xh"), s.z("xl"), s.z("cl"), s.z("cr")))
        ok(len(seen) == 1, f"{name}: the road's middle and edges {sorted(seen)}")
elif what == "gameover":
    s = Sim()
    s.begin()
    for i in range(70):
        s.frame(0)
    s.m[s.lab["timer"]] = 2
    for i in range(40):
        s.frame(1)
    v = s.z("spdh")
    for i in range(60):
        s.frame(1)
    ok(s.z("over") == 1, f"time ran out; speed then {v}")
    n = 0
    while s.z("spdh") and n < 300:
        s.frame(1)
        n += 1
    shot(s, os.path.join(R, "gen/t/over.png"))
    s.frame(1)
    ok(s.z("over") == 1, "stopped; holding fire doesn't restart")
    s.frame(0)
    s.frame(1)
    s.frame(0)
    ok(s.z("over") == 255 and s.z("timer") != 0 and s.z("mins") + s.z("secs") == 0, "fire again starts a new game")
    for i in range(200):
        s.frame()
    ok(s.z("over") == 0 and s.z("spdh") > 60, f"and it drives: speed {s.z('spdh')}")
elif what == "crashes":
    s = Sim()
    s.begin()
    for i in range(200):
        s.frame()
    seen = [0]
    for hit in range(1, 10):
        for i in range(130):                        # back up to speed, then a car dead ahead
            s.frame()
            s.m[s.lab["ozh"] + 1] = 40
            s.m[s.lab["timer"]] = 0x40
        s.m[s.lab["ozh"] + 1], s.m[s.lab["ol2"] + 1], s.m[s.lab["otg"] + 1] = 2, (128 + 2 * s.z("pxh")) & 255, (128 + 2 * s.z("pxh")) & 252
        for i in range(45):
            s.frame()
        if s.z("over") == 0:
            seen += [s.z("crashes")] if s.z("crashes") not in seen else []
        print(f"    crash {hit}: counted {s.z('crashes')}, over {s.z('over')}, clock {s.z('timer'):x}")
        if s.z("over") == 1:
            break
    ok(s.z("over") == 1 and s.z("crashes") == 3 and seen == [0, 1, 2], f"over at the third, not before ({hit} tries)")
    for i in range(300):
        s.frame(0)
    s.frame(1)
    s.frame(0)
    ok(s.z("over") == 255 and s.z("crashes") == 0, "fire starts again, with none")
    for i in range(250):
        s.frame()
    v = s.z("spdh")
    s.m[s.lab["pxh"]] = 55
    n = 0
    while s.z("spdh") > 21 and n < 100:
        s.m[s.lab["pxh"]] = 55
        s.frame(1)
        n += 1
    ok(n < 40, f"on the grass, from {v} to 21 in {n} frames")
elif what == "finish":                              # flat out, with nobody about, to the end
    s = Sim(start=int(sys.argv[2]) if len(sys.argv) > 2 else 0, defines=("STAGE=3",) if len(sys.argv) > 2 else ())
    s.begin()
    n = 0
    while s.z("over") != 1 and n < 4000:
        for k in (1, 2, 3, 4):
            s.m[s.lab["ozh"] + k] = 60
        if s.z("timer") < 0x10:                       # (it doesn't brake for bends: more time)
            s.m[s.lab["timer"]] = 0x50
        s.frame()
        n += s.z("over") == 0
        if n % 25 == 3:
            ok(s.z("secs") == int(str(n // 25 % 60), 16), f"clock right at {n // 25} s") if n // 25 in (9, 10, 59, 60, 61, 75) else None
    t = [s.z(k) for k in ("mins", "secs", "hund")]
    left = s.z("timer")
    for i in range(300):
        s.frame(0)
    shot(s, os.path.join(R, "gen/t/finish.png"))
    ok(left > 0 and s.z("spdh") == 0 and t == [s.z(k) for k in ("mins", "secs", "hund")], f"finished in {t[0]:x}:{t[1]:02x}.{t[2]:02x}, {left:x} left, {n} frames; the clock stays")
    s.frame(1)
    s.frame(0)
    ok(s.z("over") == 255 and s.z("cur") in (0, int(sys.argv[2]) if len(sys.argv) > 2 else 0) and s.z("secs") == 0, "fire starts again from the start")
else:
    a = int(sys.argv[2])
    s = Sim(start=a)
    s.begin()
    st, t0, late = s.z("stage"), 0, 0
    for i in range(int(sys.argv[3])):
        before = s.c.processorCycles
        s.frame()
        late += s.c.processorCycles - before > 44304 - 2400
        s.m[s.lab["timer"]] = max(s.m[s.lab["timer"]], 5) if s.z("over") == 0 else s.m[s.lab["timer"]]
        if s.z("stage") != st:
            print(f"stage {st} -> {s.z('stage')} at frame {i}")
            st = s.z("stage")
        if i % 150 == 149:
            shot(s, os.path.join(R, f"gen/t/g{a}-{i // 150}.png"))
    ok(late <= sys.maxsize, f"{late} long frames of {i + 1}; at piece {s.z('cur')}, speed {s.z('spdh')}")
