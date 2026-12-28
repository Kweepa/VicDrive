# VicDrive: how it works (script)

**Bold** is spoken, or shown as subtitles; *italics* are what's on screen. Each bold line is one subtitle.
`python video/make.py` makes the video from this file, and fills in the times.

Running time: 3:30, the same as the music (`music.py`).

## 1. What it is (0:00, 16 s)

*The game running: purple car, green hills, traffic. Music up, then under.*

**This is VicDrive, a racing game for the unexpanded VIC-20.**

**It has bends, hills, traffic, roadsigns and a tune, at twenty-five frames a second.**

**Here's how it all fits in four kilobytes.**

## 2. A picture made of letters (0:16, 14 s)

*The desert stage. A grid fades in over the road, and its 200 characters are numbered one by one.*

**The VIC has no sprites and no bitmap mode, only characters.**

**So each of these two hundred characters gets its own place on the screen, and the game draws by changing their shapes.**

## 3. From the bottom up (0:30, 25 s)

*The road builds up row by row. A counter shows the distance, and the road's width shrinking.*

**The road is drawn from the bottom of the screen up.**

**Each step is a little further away, so the road gets narrower: forty pixels either side down here, and just five at the horizon.**

**Your own car stays put. When you steer, its top slides over a pixel or two, so it seems to turn to show the side.**

## 4. Bends (0:55, 20 s)

*The road bends right, then left. Beside it, the middle of the road is plotted as dots, seen from above.*

**Every piece of track has a number for how hard it bends.**

**At each step, that number is added to a sideways speed, and the speed is added to the middle of the road.**

**Adding twice makes a parabola, which looks just like a bend.**

## 5. Hills (1:14, 11 s)

*The road climbs, then drops away. Beside it, a bar for each step's height: green if it's drawn, red if it's skipped.*

**Hills are the same trick, up and down.**

**If a step lands on a row that's already been drawn, the game skips it.**

## 6. Traffic and signs (1:25, 17 s)

*Traffic on the green hills. Beside it, all the drawings of cars and signs, with the ones in use lit up. Below, a strip shows how far ahead each one is.*

**There are only ever three other cars and one roadsign. Pass one, and it's used again further up the road.**

**There are seven drawings of a car and five of a sign, from near to far, so nothing has to be scaled.**

## 7. No flicker (1:43, 14 s)

*One row of the road, enlarged, with cars and signs in it, dropping into place on the screen again and again.*

**Each row is put together on the zero page, with its kerbs, signs and traffic, then copied to the screen in one go.**

**You only ever see finished rows, so nothing flickers.**

## 8. Colours (1:57, 30 s)

*A slow-motion TV beam comes down the screen, and the background changes as it passes. Then the two characters in the bottom left corner light up, and turn into an address.*

**The sky, the mountains and the stripes in the grass are all one background colour.**

**A timer changes it as the TV beam comes down the screen.**

**But the address of the timer's routine has to be kept in memory the screen is using, down in this corner.**

**The two characters there are always fourteen and twenty-four. So that's the address: the routine lives where the road says it does.**

## 9. Finding the space (2:27, 29 s)

*A map of the memory fills up, block by block. The start-up code appears in the road's space, then is painted over. Last, a strip of colour memory.*

**The game loads as 3356 bytes, and unpacks to fill nearly everything there is.**

**The start-up code sits where the road will be drawn, and the road wipes it out.**

**The track, the tune and even the messages are tucked into spare colour memory.**

**After all that, there are three bytes left.**

*Then five seconds with no words: the whole map holds still, with every block labelled.*

| Address | Label |
|---|---|
| `$0000` | Variables, and one row of road |
| `$0100` | Copying code, tables, stack |
| `$0200` | The screen, with the timer's address inside it |
| `$0340` | Colour lists, distance tables |
| `$0400` | Nothing here: no expansion |
| `$1000` | Small tables |
| `$1028` | The road's picture |
| `$1668` | Mountains |
| `$16B8` | Program, cars and signs |
| `$9400` | Colour memory: track, tune, messages, the screen's colours |

## 10. Making it a race (2:55, 18 s)

*A bend taken flat out: the tyres squeal, the car slides onto the verge and the speed drops to 20. Then the same bend again, braking first.*

**Bends push you outwards, harder the faster you go.**

**Push too hard and the tyres let go, and then steering does nothing at all.**

**So brake before the bend. The verge drops you to a crawl, and you lose time.**

## 11. Make your own (3:13, 7 s)

*The editor: the track, the graphics, the tune.*

**There's an editor too, for the track, the graphics, the sound and the handling.**

## 12. The end (3:20, 10 s)

*The night stage. Music up. The address: github.com/Kweepa/VicDrive*

**That's VicDrive. Drive safely!**
