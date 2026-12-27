"""python tools/sheet.py OUT.png IN.png... : screenshots side by side, cropped to the picture, 3 across."""
import sys
from PIL import Image
ims = [Image.open(f).convert("RGB").crop((100, 70, 444, 214)) for f in sys.argv[2:]]
w, h = ims[0].size
o = Image.new("RGB", (w * min(3, len(ims)), h * ((len(ims) + 2) // 3)))
for i, im in enumerate(ims):
    o.paste(im, (i % 3 * w, i // 3 * h))
o.save(sys.argv[1])
