# VicDrive: technical notes

How the game works, and how to build, edit and test it. For playing it, see [README.md](README.md).

## How it works

**The screen** is 20 × 15 characters, moved down to $0200 so that the 4K at
$1000 is free. The road is 200 of them used as a bitmap: 80 fat pixels across, 80
lines, drawn 2 lines at a time.

**The road** is drawn from the bottom of the screen up, one row for each step
further away. Two sums run as it goes:

- *Bends:* the curve is added to a sideways step, and the step to the middle
  of the road. Adding twice makes a parabola, which looks like a bend.
- *Hills:* the same again, up and down. The track stores how fast the slope
  changes; that bends the height of each step. The road climbs up the screen, or
  falls away until the horizon is just over your roof. A step that lands on a row
  already drawn, as many do over a crest, is skipped.

Each row is put together in zero page (road, kerbs, line, cars, signs), then copied
to the bitmap by 20 loads and 40 stores in a row, no loop. The screen only ever gets finished
rows, so there is one bitmap and no flicker. Your own car isn't in the rows: the copy
steps round it. When you steer, its top rows are slid a pixel or two sideways, in the
bitmap itself, so it seems to be seen from slightly to one side.

**The colours** of the sky, the hills' feet and the grass stripes are all the one
background colour, changed as the beam goes down. A VIA timer does it, from a list
the road drawing makes. The periods in a list add up to exactly one frame, so
it never needs to look at the raster again. The interrupt is an NMI, whose vector
at $0318 is in the screen's bottom left corner: the two characters there are
numbers $0E and $18, so the handler sits at $180E.

**Time:** two PAL frames are 44304 cycles. A usual frame takes 30,000 to 35,000, and
busy ones up to 43,900. Every few minutes one runs over, by a few hundred cycles at
most in the tests, and is shown a fiftieth of a second late.

**Space:** `vicdrive.prg` is 3351 bytes, of the 3583 there are.

- It's packed, ZX0 style. The unpacker runs in zero page and fills
  memory to $1FFF.
- The track and the tune are nibbles, in the colour RAM that the screen doesn't use.
- The start-up code is loaded where the road's bitmap goes, and is overwritten by it.
- Code and tables are in the stack page and pages 2 and 3 as well. The stack has 43
  bytes, and needs up to 39 of them: the road behind each car is kept there.

## Building

Needs, at these paths (change them in `build.bat`, `run.bat` and `tools/` if
yours differ):

- Python 3, with numpy
- ACME 0.97: `C:\app\acme\acme.exe`
- VICE 3.10: `C:\app\vice3.10\bin\xvic.exe` (for `run.bat` and the tests)

Then:

```
build.bat
```

1. `tools/build_data.py` turns `game.json` into tables in `gen/`, and checks them.
2. ACME assembles `game.asm` (and `init.asm`, the start-up and title) into
   `gen/vicdrive.raw.prg`. It says how many bytes are left: 3 for the game now, 300 for
   the start-up code. Its "oversized addressing mode" warning is harmless.
3. `tools/pack.py` packs that, with the unpacker, into `vicdrive.prg`.

If something gets too big, the build stops and says so.

## Editing

Open `editor.html` in Chrome or Edge, press **Folder...** and choose this folder; from
then on **Save** writes `game.json`. Run `run.bat` to see it in the game.

- **Track:** each stage is a list of pieces with a length, a bend and a hill. The
  view on top is drawn with the game's own sums, and **Drive** goes along it.
  Below are the height and the plan. Each stage has its own colours, time and
  traffic speed. There's room for 64 pieces; 61 are used. Road signs are 24 stripes
  apart, counted back from the end of the stage.
- **Graphics:** cars and signs, in each of their sizes and the skyline.
  **Make the smaller sizes from this one** saves drawing them all.
  The big car is 14 pixels wide and shows 12: a turn slides it a pixel, and the column
  drawn at that side comes in. There are buttons to see it.
- **Sound:** engine, effects and the tune: 4 voices, up to 32 bars, 12
  patterns. The title plays all four voices. In the race two go on, because the engine
  and the tyres need the others.
- **Gameplay:** speeds, brakes, steering, slowing on grass, how many
  crashes, the cars' colours.

More track, patterns and bars don't take space from the program. More code does.

## Testing

Run `build.bat` first. These need `pip install py65 pillow` too.

```
python tools/test_run.py gen/shot.png --start 20 --frames 100,300 --script "61:- 900:A"
```

plays a script in VICE (`A` is an auto-driver) and saves pictures, with the count of late
frames and the longest. Others:

- `tools/check.py controls`, `title`, `steady`, `gameover`, `crashes`, `finish` or `stages 0 900`: checks in a simulated 6502.
- `tools/profile.py`: where a frame's cycles go.
- `tools/vicsim.py race out.wav 20`: the sound, as a WAV.
- `tools/shot_real.py out.png 26`: the finished file, loaded on an unexpanded machine.
- `tools/sizes.py`: how big each routine is.
- `video/make.py`: makes the explainer video from the words in `video/SCRIPT.md`, with the tune
  as arranged by `video/music.py`. Needs ffmpeg.
