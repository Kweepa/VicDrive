"""Makes video/thumbnail.png for YouTube, 1280 x 720, from a frame of the game. python video/thumbnail.py"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import make

W, H, LINE = 1280, 720, 7                           # a TV line is 7 high here, so a fat pixel is 21 wide


def frame(bend, hill, cars, sign, skip):
    """The game with the traffic put where it looks good: (how near, 32 the nearest; across, 128 the middle) each."""
    g = make.Game(0, 0, skip, True)
    g.bend(bend, hill)
    for _ in range(12):
        g.go()
    g.calm = False
    for i, (n, side) in enumerate((*cars, sign), 1):
        z = 8192 // n + (g.z("hs") if i == 4 else 0)
        g.poke("ozl", z & 255, i), g.poke("ozh", z >> 8, i), g.poke("ol2", side, i)
        g.poke("on", 32, i)                         # (it looks for where it is from there)
        if i < 4:
            g.poke("otg", side, i)
    g.go(0)
    return g.picture()


def words(d, x, y, s, size, col, face="impact", edge=10):
    f = ImageFont.truetype(rf"C:\Windows\Fonts\{face}.ttf", size)
    d.text((x, y), s, font=f, fill=col, anchor="mm", stroke_width=edge, stroke_fill=(0, 0, 0))


def thumbnail(pic, left):
    wide = W // 21 + 1
    art = np.full((H // LINE + 1, wide * 2), pic[24, 0])            # more sky, in place of the score
    art[-96:] = pic[24:, left * 2:(left + wide) * 2]
    im = Image.fromarray(make.PAL[art]).resize((wide * 21, art.shape[0] * LINE), 0).crop((0, art.shape[0] * LINE - H, W, art.shape[0] * LINE))
    d = ImageDraw.Draw(im)
    words(d, W // 2, 112, "3,351 BYTES", 200, (255, 226, 60), edge=14)
    words(d, W // 2, 272, "A WHOLE RACING GAME ON A VIC-20", 74, (255, 255, 255))
    return im


SCENE = 2, 0, ((26, 176), (18, 78), (11, 170)), (19, 240), 90


if __name__ == "__main__":
    os.chdir(make.R)
    thumbnail(frame(*SCENE), 19).save("video/thumbnail.png")
