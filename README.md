# VicDrive

**A street race against the clock for the unexpanded VIC-20.**

![VicDrive's title screen](shots/title.png)

Four stages, big hills, hard bends, other people in the way, and never quite enough
time. VicDrive is an arcade racer in the spirit of *Pole Position*, but with street cars
and hills, and it runs on a PAL VIC-20 with no memory expansion.

## The race

| | |
|---|---|
| ![Green hills](shots/hills.png) | ![Desert](shots/desert.png) |
| **1. Green hills**: a gentle start, more or less | **2. Desert**: harder bends, less time |
| ![Snow](shots/snow.png) | ![Night](shots/night.png) |
| **3. Snow**: steep climbs, and bends that switch back | **4. Night**: the hardest bends of all, in the dark |

You start with 32 seconds. Each stage you reach adds more, and whatever you save carries
over to the next. Get through all four and the clock stops: that's your time to beat.

- **LEFT** is the seconds you have left. At zero, it's over.
- **HIT** counts your crashes. The third one ends the race.
- **SPEED** is in km/h, up to 200.
- **TIME** is how long you've taken so far.

## Controls

| Joystick | Keyboard | |
|---|---|---|
| Left / right | Z / X | steer |
| Fire | SPACE | accelerate, and start a race |
| Pull back | J | brake |

## Staying on the road

![Coming up behind another car](shots/traffic.png)

- **Brake before the bend, not in it.** Bends push you outwards, harder the faster you go.
- **Listen to the tyres.** When they squeal they've lost their grip, and steering does
  nothing until you slow down. You can't take every bend flat out.
- **Start a bend on the inside.** It gives you the whole road to drift across.
- **Keep off the verge.** It drags you down to 20 km/h almost at once. One slip costs about
  5 seconds; stay there for long and you won't finish.
- **Count the signs.** Each stage has 7 or 8, evenly spaced, and the last one stands exactly
  where the stage changes.
- **Leave room to pass.** Hitting anything, road signs included, costs about as much as a
  slip, and you only get two.

## Playing it

Download [`vicdrive.prg`](vicdrive.prg).

**In [VICE](https://vice-emu.sourceforge.io/):**

```
xvic -pal -memory none -autostart vicdrive.prg
```

The keys work straight away. To use a joystick, set one up in VICE's settings.

**On a real PAL VIC-20**, with no expansion and a joystick if you have one:

```
LOAD"VICDRIVE",8
RUN
```

It needs a PAL machine: the picture is timed to the PAL screen.

## Make your own

![The track editor](shots/editor.png)

Open `editor.html` in Chrome or Edge to change the track, the cars and signs, the skyline,
the sounds and the tune, and how the car handles. Then `run.bat` builds the game and
starts it in VICE. You'll need Python 3 with numpy, and the ACME assembler;
[TECHNICAL.md](TECHNICAL.md#building) has the details.

## Technical addendum

- **Memory:** 5K in all, about 3.5K of it free to BASIC. The file is 3351 bytes, and
  unpacks to fill nearly everything else: not a byte is left over.
- **Speed:** 25 frames a second. Each is drawn within two PAL frames, 44,304 cycles, give
  or take a very rare late one.
- **The road** is drawn from the bottom of the screen up. Adding the curve twice for each
  step into the distance makes the bends, and the same sum up and down makes the hills.
- **No flicker, with one bitmap:** each line is put together in zero page, cars and all, and
  then copied to the screen in one go.
- **Colour:** the sky, the mountains and the stripes in the grass are all the background
  colour, changed on the fly by a timer interrupt as the beam goes down. Its vector lies
  inside the screen memory, so two characters of the road decide where the handler goes.
- **Odd corners:** the track, the tune and the messages live in spare colour RAM, 4 bits at
  a time. The start-up code is overwritten by the road.
- **Sound:** a four-voice tune on the title. In the race it drops to two, to make way for
  the engine and the tyres.

[TECHNICAL.md](TECHNICAL.md) goes further, with building, editing and testing.
