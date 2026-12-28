# VicDrive: how it works (script for the YouTube video)

**Bold** is spoken, or shown as subtitles; *italics* are what's on screen. Each bold line is one subtitle.
Each section starts with its title on a card of its own, which goes before anything else happens (not the first and last).
The VIC's pixels are always 1.5 times as wide as they're high, so the fat ones the road is made of are 3 to 1.
`python video/make.py` makes the video from this file, and fills in the times.
(The shorter one that went on Twitter is in the history, at commit a1be718.)

Running time: 6:12, the same as the music (`music.py`).

## 1. What it is (0:00, 17 s)

*The game running: green hills, traffic. Music up, then under.*

**This is VicDrive, a racing game for the unexpanded VIC-20.**

**It has bends, hills, traffic, roadsigns and a tune, at twenty-five frames a second.**

**Here's how it all fits in four kilobytes.**

## 2. A picture made of letters (0:16, 17 s)

*The desert stage. A grid fades in over the road, and its 200 characters are numbered one by one.*

**The VIC has no sprites and no bitmap mode, only characters.**

**So each of these two hundred characters gets its own place on the screen, and the game draws by changing their shapes.**

## 3. From the bottom up (0:33, 32 s)

*The road builds up row by row: slowly at first, then faster and faster. A line across it shows how wide it is. Then the car's drawing, large, sliding behind a frame.*

**The road is drawn from the bottom of the screen up.**

**Each step is a little further away, so the road gets narrower: forty pixels either side down here, and just five at the horizon.**

**Your own car stays put. Its drawing is fourteen pixels wide, but only twelve of them show.**

**When you steer, it slides over by one, and a little of the car's side comes into view.**

## 4. Going fast (1:06, 44 s)

*The road standing still. Beside it, a 1 or a 0 for each row, lined up with the row it belongs to. A marker goes up the rows, and each one gets its colours as it's tested: light grass, white kerb and a dash for 1, dark grass and red kerb for 0. Then the car pulls away in slow motion, the ones and zeros slide down the list, and the stripes slide with them. The list goes, and the last sentence is at full speed.*

**The stripes are what make it look fast, and they all come from one number: how far along the track you are.**

**Each row adds its own distance to that, and looks at one bit of the answer.**

**A one means light grass, a white kerb and a dash of centre line. A zero means dark grass, a red kerb and no dash.**

**Every frame, your speed is added to your position. The bits flip, and the stripes slide towards you.**

**At top speed they move almost half a stripe pair each frame. Any more, and they'd seem to run backwards.**

## 5. Bends (1:50, 28 s)

*Driving the first stage, with its map from the editor beside it: a dot moves along as the car does, the piece it's on lights up, and that piece's number is next to the dot. The map goes, then the road bends right and left, and beside it is the middle of the road seen from above, one dot for each step.*

**Every piece of track has a number for how hard it bends.**

**At each step, that number is added to a sideways speed, and the speed is added to the middle of the road.**

**Adding twice makes a parabola, which looks just like a bend.**

## 6. Hills (2:18, 19 s)

*Driving the first stage again, with its height diagram from the editor beside it: a marker moves along as the car does, the piece it's on lights up, and that piece's hill number is next to the marker. The diagram goes, then the road climbs and drops away, and beside it is a bar for each step's height: green if it's drawn, red if it's skipped.*

**Hills are the same trick, up and down.**

**If a step lands on a row that's already been drawn, the game skips it.**

## 7. Traffic and signs (2:36, 24 s)

*Traffic on the green hills, with a strip that shows how far ahead each car and sign is. Then the end of the stage: the strip shows its eight signs, ticked off one by one, and the colours change at the last.*

**There are only ever three other cars and one roadsign. Pass one, and it's used again further up the road.**

**The signs are evenly spaced, and the last one stands exactly where the stage ends.**

**So you can count them, and know when the next stage is coming.**

## 8. Drawing the traffic (3:00, 33 s)

*The road is drawn from the bottom again, and stops at a car. The seven drawings of a car, with the right one picked out. Close up, the car goes onto the road a line at a time. The five drawings of a sign.*

**On its way up the road, the game asks at every step: is anything standing here?**

**If there's a car, its wheels go on this row. The distance picks one of seven images, from near to far, so nothing has to be scaled.**

**Then each row of road gets the next line of the car laid over it, until the whole car is there.**

**Roadsigns work the same way. They have five images.**

## 9. No flicker (3:33, 17 s)

*One row of the road, enlarged, with traffic in it, dropping into place on the screen again and again.*

**Each row is put together on the zero page, with its kerbs, signs and traffic, then copied to the screen in one go.**

**You only ever see finished rows, so nothing flickers.**

## 10. Colours (3:50, 23 s)

*A TV beam comes down the screen once, in very slow motion, taking most of the section. It waits for a moment at each change of colour, and beside the screen is the colour it is now.*

**The sky, the mountains and the stripes in the grass are all one background colour.**

**A timer changes it as the TV beam comes down the screen.**

**The list of colours and times is made afresh with each picture, so the stripes follow the hills.**

## 11. Finding the space (4:12, 33 s)

*A map of the memory fills up, block by block, and whatever is being talked about lights up.*

**The game loads as 3351 bytes, and unpacks to fill everything there is.**

**The start-up code sits where the road will be drawn, and the road wipes it out.**

**The track, the tune and even the messages are tucked into spare colour memory.**

**After all that, there isn't a single byte left.**

*Then a few seconds with no words: the whole map holds still, with every block labelled.*

| Address | Label |
|---|---|
| `$0000` | Variables, and one row of road |
| `$0100` | Copying code, tables, stack |
| `$0200` | The screen |
| `$0340` | Colour lists, distance tables |
| `$0400` | Nothing here: no expansion |
| `$1000` | Small tables |
| `$1028` | The road's picture |
| `$1668` | Mountains |
| `$16B8` | Graphics |
| `$175E` | Start of a race, main loop, colour timer, clock and messages |
| `$1926` | Update: steering, speed and traffic |
| `$1B89` | Joystick and keys, sound effects, music |
| `$1C44` | Render: the road |
| `$1EC7` | Render: putting each row together, with cars and signs |
| `$9400` | Colour memory: track, tune, messages, the screen's colours |

## 12. Where the time goes (4:45, 44 s)

*The game running, and under it a bar: the time there is for one picture. It fills up with the real time each job takes, measured as the game runs. When the traffic arrives, it's nearly full.*

**At twenty-five frames a second, there are about forty-four thousand cycles to make each picture.**

**Working out the road, with its kerbs and stripes, takes seventeen thousand.**

**Copying it to the screen, row by row, takes another ten thousand.**

**The steering, the colours, the mountains and the music only need a few thousand between them.**

**What's left is for traffic. On an empty road it costs very little, but three cars and a sign close up take nearly ten thousand.**

**Then it's within a few hundred cycles of running out of time.**

## 13. Making it a race (5:29, 21 s)

*A bend taken flat out: the tyres squeal, the car slides onto the verge and the speed drops to 20. Then the same bend again, braking first.*

**Bends push you outwards, harder the faster you go.**

**Push too hard and the tyres let go, and then steering does nothing at all.**

**So brake before the bend. The verge drops you to a crawl, and you lose time.**

## 14. Make your own (5:50, 11 s)

*The editor: the track, the graphics, the tune.*

**There's an editor too, for the track, the graphics, the sound and the handling.**

## 15. The end (6:01, 11 s)

*The night stage. Music up. When the words have gone, the address: github.com/Kweepa/VicDrive*

**That's VicDrive. Drive safely!**
