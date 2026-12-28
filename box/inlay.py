"""The cassette inlay: back flap, spine and front, left to right, at 600 dots an inch. The painting, its logo and its
sticker, and the logo on the spine, are lifted from gemini.webp (not in the repository); the rest is drawn here.

python box/inlay.py     writes vicdrive-inlay.pdf (print at 100%), vicdrive-inlay.png and vicdrive-front.png"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, JpegImagePlugin, PdfImagePlugin      # (the last two are for the PDF)

HERE = os.path.dirname(os.path.abspath(__file__))
mm = lambda v: round(v * 600 / 25.4)
FLAP, SPINE, FRONT, TALL, BLEED, EDGE = 16, 13, 65, 102, 3, 10     # millimetres; EDGE is the white paper round it
CREAM, INK, NAVY, TAN = (249, 242, 224), (16, 14, 14), (27, 31, 48), (210, 190, 150)
RED, YELLOW, GREEN, BLUE = (222, 73, 60), (251, 206, 56), (113, 178, 76), (74, 136, 190)
SUNSET = ((250, 206, 60), (234, 139, 44), (206, 63, 49))


def font(size, name="arialbd"):
    """size is the height of the capitals, in mm."""
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}.ttf", mm(size / .716))


def text(im, x, y, s, size, name="arialbd", wide=None, anchor="l", fill=INK, track=0.):
    """x, y in mm, y being the foot of the capitals; squeezed or stretched to `wide` mm if that's given."""
    f = font(size, name)
    pen = [0]
    for c in s:
        pen.append(pen[-1] + f.getlength(c) + mm(track))
    m = Image.new("L", (round(pen[-1]) + mm(1), mm(size * 1.8)))
    d = ImageDraw.Draw(m)
    if track:
        for c, p in zip(s, pen):
            d.text((p, mm(size * 1.3)), c, font=f, fill=255, anchor="ls")
    else:
        d.text((0, mm(size * 1.3)), s, font=f, fill=255, anchor="ls")
    l, _, r, _ = m.getbbox()
    m = m.crop((l, 0, r, m.height))
    if wide:
        m = m.resize((mm(wide), m.height), Image.LANCZOS)
    at = mm(x) - {"l": 0, "m": m.width // 2, "r": m.width}[anchor]
    im.paste(fill, (at, mm(y) - mm(size * 1.3)), m)
    return m.width * 25.4 / 600


def bar(im, x0, y0, x1, y1, fill):
    ImageDraw.Draw(im).rectangle((mm(x0), mm(y0), mm(x1) - 1, mm(y1) - 1), fill=fill)


def spine_logo(art):
    """Cut out along its dark outline."""
    pic = art.crop((560, 416, 678, 1116))
    a = np.asarray(pic).astype(int).sum(2) > 270
    m = Image.fromarray((a * 255).astype(np.uint8))
    m = m.convert("L").point(lambda v: 255 if v else 0)
    for x in range(0, m.width):
        for y in (0, m.height - 1):
            if m.getpixel((x, y)) == 255:
                ImageDraw.floodfill(m, (x, y), 128)
    for y in range(0, m.height):
        for x in (0, m.width - 1):
            if m.getpixel((x, y)) == 255:
                ImageDraw.floodfill(m, (x, y), 128)
    m = m.point(lambda v: 0 if v == 128 else 255)
    box = m.getbbox()
    pic.putalpha(m.filter(ImageFilter.GaussianBlur(.7)))
    return pic.crop(box)


def front(art):
    """All measured from the corner of the trimmed front, moved on by the bleed."""
    b = BLEED
    im = Image.new("RGB", (mm(FRONT + 2 * b), mm(TALL + 2 * b)), CREAM)
    pic = art.crop((704, 340, 1769, 1751))
    pic = pic.resize((mm(61), round(mm(61) * pic.height / pic.width)), Image.LANCZOS)
    foot = TALL - 6.6                               # top of the navy band
    top = foot - 1.8 - pic.height * 25.4 / 600
    im.paste(pic, (mm(b + 2), mm(b + foot - 1.8) - pic.height))
    for i, c in enumerate(SUNSET):
        bar(im, 0, b + foot - 1.8 + .6 * i, FRONT + 2 * b, b + foot - 1.2 + .6 * i, c)
    bar(im, 0, b + foot, FRONT + 2 * b, TALL + 2 * b, NAVY)
    text(im, b + FRONT / 2, b + foot + 3.75, "CASSETTE  •  JOYSTICK OR KEYBOARD  •  PAL VERSION", 1.6, wide=54, anchor="m", fill=CREAM)
    bar(im, b + 2, b + top - .95, b + FRONT - 2, b + top - .55, TAN)
    # the header
    text(im, b + 3.6, b + 7.9, "KWEEPA", 4.3, "ariblk", wide=21)
    text(im, b + 3.6, b + 10.6, "SOFTWARE", 1.75, "arial", wide=21, track=1.3)
    x = b + FRONT - 4.6
    w = text(im, x, b + 10.6, "VIC-20", 4.6, wide=17.5, anchor="r")
    text(im, x, b + 5., "FOR THE UNEXPANDED", 1.45, wide=20, anchor="r")
    for i, c in enumerate((RED, YELLOW, GREEN, BLUE)):
        y = b + 6. + i * 1.24
        bar(im, b + 26, y, x - w - .8 + .1 * i, y + .88, c)
        bar(im, x + .8, y, FRONT + 2 * b, y + .88, c)
    return im


def spine(art):
    """Drawn lying down, then stood up so that it reads from the top."""
    b = BLEED
    im = Image.new("RGB", (mm(TALL + 2 * b), mm(SPINE)), CREAM)
    for i, c in enumerate((RED, YELLOW, GREEN, BLUE)):
        bar(im, 0, 3.7 + 1.27 * i, TALL + 2 * b, 4.6 + 1.27 * i, c)
    logo = spine_logo(art).transpose(Image.ROTATE_90)
    k = mm(44) / logo.width
    logo = logo.resize((mm(44), round(logo.height * k)), Image.LANCZOS)
    y = mm(6.05) - logo.height // 2
    x = b + 15.5
    bar(im, x + .4, 3.6, x + 43.6, 8.5, CREAM)      # the stripes stop at the logo
    im.paste(logo, (mm(x), y), logo)
    text(im, x + 22, 11.6, "100% MACHINE CODE  •  BY STEVE McCREA", 1.35, wide=41, anchor="m")
    x = b + 76.5
    bar(im, x - .8, 3.6, x + 16.3, 8.5, CREAM)
    text(im, x, 8.4, "VIC-20", 4.6, wide=15.5)
    text(im, x, 3.1, "FOR THE UNEXPANDED", 1.2, wide=15.5)
    text(im, x + 15.5, 11.6, "KWEEPA SOFTWARE  •  KS-01", 1.35, wide=26, anchor="r")
    return im.rotate(-90, expand=True)


def flap():
    """What folds round the back: drawn lying down too, with its head towards the spine."""
    b = BLEED
    im = Image.new("RGB", (mm(TALL + 2 * b), mm(FLAP + b)), CREAM)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((mm(b + 2.5), mm(1.2), mm(b + TALL - 2.5), mm(FLAP - 1.3)), mm(1.4), outline=TAN, width=mm(.25))
    for x in (35.6, 68.6):
        bar(im, b + x, 2.7, b + x + .2, FLAP - 2.8, TAN)
    cols = ((4.8, "LOADING", (("", "Rewind the tape. Hold SHIFT and"), ("", "press RUN/STOP, then PLAY."), ("", "The game starts by itself."),
                              ("", "Remove any memory expansion"), ("", "first. PAL machines only."))),
            (37.6, "DRIVING", (("Joystick: ", "left and right to steer,"), ("", "FIRE to go, pull back to brake."), ("Keys: ", "Z and X to steer,"),
                               ("", "SPACE to go, J to brake."), ("", "Three crashes and you're out."))),
            (70.6, "THE RACE", (("", "Hills, desert, snow, night."), ("", "Beat the clock to each stage."), ("", "Brake before the bend!"))))
    plain, bold = font(1.16, "arial"), font(1.16)
    for x, head, lines in cols:
        text(im, b + x, 4.0, head, 1.4)
        for i, (strong, rest) in enumerate(lines):
            at = (mm(b + x), mm(6.15 + 1.76 * i))
            d.text(at, strong, font=bold, fill=INK, anchor="ls")
            d.text((at[0] + d.textlength(strong, font=bold), at[1]), rest, font=plain, fill=INK, anchor="ls")
    text(im, b + 70.6, 6.15 + 1.76 * 3 + .15, "100% MACHINE CODE BY STEVE McCREA", 1.0, wide=27)
    d.text((mm(b + 70.6), mm(6.15 + 1.76 * 4)), "© 2026 Kweepa Software", font=font(1.05, "arial"), fill=INK, anchor="ls")
    return im.rotate(-90, expand=True)


def main():
    art = Image.open(os.path.join(HERE, "gemini.webp")).convert("RGB")
    b, e, wide = mm(BLEED), mm(EDGE), FLAP + SPINE + FRONT
    face = front(art)
    face.crop((b, b, b + mm(FRONT), b + mm(TALL))).save(os.path.join(HERE, "vicdrive-front.png"), dpi=(600, 600))
    page = Image.new("RGB", (mm(wide) + 2 * e, mm(TALL) + 2 * e), "white")
    page.paste(face, (e + mm(FLAP + SPINE) - b, e - b))
    page.paste(flap(), (e - b, e - b))
    page.paste(spine(art), (e + mm(FLAP), e - b))
    d = ImageDraw.Draw(page)
    for x in (0, FLAP, FLAP + SPINE, wide):         # cut marks solid, folds dashed; all clear of the artwork
        fold = 0 < x < wide
        for y0, y1 in ((mm(1), e - mm(4)), (page.height - e + mm(4), page.height - mm(1))):
            for y in range(y0, y1, mm(1) if fold else y1 - y0):
                d.line((e + mm(x), y, e + mm(x), min(y1, y + mm(.5)) if fold else y1), fill="black", width=3)
    for y in (0, TALL):
        for x0, x1 in ((mm(1), e - mm(4)), (page.width - e + mm(4), page.width - mm(1))):
            d.line((x0, e + mm(y), x1, e + mm(y)), fill="black", width=3)
    page.save(os.path.join(HERE, "vicdrive-inlay.png"), dpi=(600, 600))
    page.save(os.path.join(HERE, "vicdrive-inlay.pdf"), resolution=600, quality=95)


if __name__ == "__main__":
    main()
