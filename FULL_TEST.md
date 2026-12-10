# Testing the whole pancake decorator

This guide takes the robot from "everything is plugged in" to a decorated pancake. It checks each part on its own first, then puts them together one at a time, so when something goes wrong you know which part to look at.

The detailed guides for each part are still the reference. This one puts them in order and adds the steps that join them up:

- Motors: [MOTOR_TESTING.md](MOTOR_TESTING.md)
- Camera and display: [TESTING.md](TESTING.md)
- Wiring, GRBL settings and the pump: [pi/ROBOT.md](pi/ROBOT.md)
- The learning loop (ILC): [pi/ilc/README.md](pi/ilc/README.md)

| Stage | What it checks | Time |
|---|---|---|
| [0. Before you start](#0-before-you-start) | You have everything, and the bench is set up | 10 min |
| [1. Automated tests](#1-automated-tests) | The code, with no hardware | 5 min |
| [2. The camera and the display](#2-the-camera-and-the-display) | Pi, camera, camera server, display screen | 15 min |
| [3. The Arduino and GRBL](#3-the-arduino-and-grbl) | The Pi can talk to the motor board, settings are right | 5 min |
| [4. The motors](#4-the-motors) | All three steppers, no lost steps | 30 min |
| [5. Directions](#5-directions-the-motors-and-the-camera-picture) | Which way each motor moves in the camera picture | 10 min |
| [6. The pump](#6-the-pump) | The pump turns, the right way, at the right speed | 15 min |
| [7. Dry run](#7-dry-run-everything-moving-no-syrup) | Motors and camera together, no syrup | 10 min |
| [8. Syrup on paper](#8-syrup-on-paper) | Line width: finding `--flow` and `--speed` | 20 min |
| [9. Camera calibration](#9-camera-calibration) | Camera pixels match robot millimetres | 15 min |
| [10. The first decorated pancake](#10-the-first-decorated-pancake) | The whole thing, start to finish | 15 min |
| [11. Several pancakes: learning](#11-several-pancakes-learning) | The robot improves its line | 30+ min |
| [12. Cleaning up](#12-cleaning-up) | | 10 min |

Write down what you find as you go. There's a [results sheet](#results-sheet) at the end. To print this guide, use [docs/full-test.pdf](docs/full-test.pdf) (rebuild it with `python docs/build_full_test_pdf.py` after changing this page).

> **Safety**
> - **Always switch off the 12–24 V power before plugging or unplugging a motor, a driver or the pump.** A DRV8825 driver is destroyed if a motor is unplugged while it's powered.
> - **Emergency stop: switch off the 12–24 V supply.** Ctrl-C on the Pi stops sending new moves, but GRBL still finishes the move it already has.
> - There are no endstops. Nothing stops the gantry at the edge of the frame except you.
> - Keep electronics away from the syrup. Have paper towels ready.

---

## 0. Before you start

**You'll need**

- [ ] The robot: gantry, two X motors and one Y motor, Arduino Uno + CNC Shield V3 with three DRV8825 drivers, L298N board, peristaltic pump and its tube and nozzle
- [ ] Raspberry Pi with the overhead camera (Pi Camera Module or USB webcam), and its power supply
- [ ] 12–24 V supply for the motors, and a 12 V supply for the pump (one 12 V supply can do both)
- [ ] A laptop, tablet or phone on the same Wi-Fi as the Pi, for the display
- [ ] A multimeter, a ruler, a pen, masking tape
- [ ] Paper (plain white, a few sheets), a cup of warm water, paper towels
- [ ] Chocolate syrup (or another sauce), pancakes (cooked and cooled a little, ideally **at least 12 cm across**; smaller ones work with `--fit`, stage 8), toppings (blueberries, strawberry slices…)

**Set up the bench**

1. Put the robot on a flat, stable table. Put a plate (plain white is best for the camera) under the nozzle.
2. Mount the camera **straight down** above the plate. A tilted camera makes the pancake look oval and the sizes wrong.
3. Light from above or the sides, evenly. Avoid a lamp that makes a bright spot on shiny syrup.
4. Check the nozzle has **at least 55 mm of free travel in every direction** from the centre of the plate. The biggest design, the spiral, reaches 52 mm from the centre; the default calibration dots reach 40 mm.
5. Set the nozzle height a few millimetres above where the pancake's top will be: close enough that the syrup lands neatly, high enough not to drag through the pancake.

**On the Pi**, get the latest code:

```bash
cd ~/pancakedecoratorbot && git pull
```

(First time: `git clone https://github.com/freastrid-a11y/pancakedecoratorbot.git`, then `cd pancakedecoratorbot`.)

All commands below are run from the `pancakedecoratorbot` folder on the Pi, unless it says otherwise.

---

## 1. Automated tests

These check the code against a fake Arduino and a fake camera. If one fails, stop and share its output: the hardware stages would fail for the same reason.

```bash
python3 tests/test_robot_grbl.py
```

```bash
python3 tests/test_camera_server.py
```

```bash
python3 tests/test_ilc.py
```

- [ ] `test_robot_grbl.py` ends with `All robot_grbl tests passed.`
- [ ] `test_camera_server.py` ends with `ALL PASSED`
- [ ] `test_ilc.py` ends with `ALL PASSED`

The browser tests (`test_layouts.py`, `test_tapping.py`, `test_camera_ui.py`) need Playwright. They're easier to run on a laptop: see [TESTING.md, stage 1](TESTING.md#1-automated-tests).

---

## 2. The camera and the display

The full version, with troubleshooting, is [TESTING.md, stage 4](TESTING.md#4-the-pi-and-its-camera).

1. Check the Pi sees the camera:
   - Pi Camera Module: `rpicam-hello --list-cameras` lists one camera.
   - USB webcam: `ls /dev/video*` shows a device, and `sudo apt install -y python3-opencv` is done.

2. Start the camera server in its own terminal, and **leave it running for the rest of the test**:

   ```bash
   python3 pi/camera_server.py
   ```

   Add `--camera usb` or `--camera pi` to force one.

   - [ ] It prints `... camera ready`, not `NOT working`.

3. On the display device, open **http://raspberrypi.local:8000** (or `http://<the Pi's IP>:8000`; `hostname -I` on the Pi gives the IP).

   - [ ] It connects by itself on the **Raspberry Pi** tab and shows a live view.
   - [ ] The plate is in the middle of the picture, and a 12–15 cm pancake would fill about two-thirds of the frame. Move the camera if not.
   - [ ] The picture is sharp and evenly lit.

4. Put a plain pancake (no syrup yet) on the plate and press **📸 Take photo**.

   - [ ] *What the camera found* says *Pancake found*. *Syrup* will be missing or tiny, which is right.

5. Measure the pancake with a ruler and set **Pancake diameter** under *Tuning*. Keep the pancake for later or put it aside.

6. Check the robot's signal reaches the display. Press **👁 Live view**, then in a second terminal on the Pi:

   ```bash
   python3 pi/robot_client.py
   ```

   - [ ] Within about a second the display takes a photo by itself.

---

## 3. The Arduino and GRBL

Only the Uno's USB cable to the Pi is needed. Leave the 12–24 V power **off**. If GRBL isn't on the Uno yet, follow [pi/ROBOT.md, section 2](pi/ROBOT.md#2-put-grbl-on-the-uno) first.

```bash
python3 pi/robot_grbl.py check
```

(Add `--port /dev/ttyUSB0` before `check` if `ls /dev/ttyACM* /dev/ttyUSB*` shows the Uno as `ttyUSB0`. Add it to every `robot_grbl.py` command below too.)

- [ ] It prints `Grbl 1.1…` and the settings.
- [ ] It ends with `Settings look right.` If it lists lines starting with `!`, send what it asks for, e.g. `python3 pi/robot_grbl.py send '$32=1'` (single quotes), and run `check` again.
- [ ] `$32=1` (laser mode). **Without it the syrup line gets a blob at every pump change.**
- [ ] `$100`/`$101` are 160 (1/32 microstepping) or 80 (1/16).

---

## 4. The motors

Follow [MOTOR_TESTING.md](MOTOR_TESTING.md) stages 3 to 6. It's the longest part, and the one most worth doing carefully. In short:

1. **Power off:** check driver placement, microstepping jumpers, the A-slot jumpers set to clone X, and the power polarity.
2. **Power on:** set each driver's current limit (about 0.5 V on the adjusting screw for a 1.5 A motor).
3. One axis at a time, slowly, pressing Enter before each move:

   ```bash
   python3 pi/robot_grbl.py motors 10 --axes y --speeds 5 --step
   ```

   ```bash
   python3 pi/robot_grbl.py motors 10 --axes x --speeds 5 --step
   ```

4. The full test, with a pen mark under the nozzle:

   ```bash
   python3 pi/robot_grbl.py motors
   ```

5. Measure 100 mm moves of each motor and a 60 mm square (MOTOR_TESTING.md stage 6).

The motor test moves the motors' own axes: **X** is the two X motors, **Y** is the Y motor. Which way that is in the camera picture doesn't matter yet: stage 5 sorts it out.

- [ ] Both X motors turn together, with no clicking, and the nozzle comes back to the pen mark after three runs in a row.

Don't go on until the motors pass. Every later stage depends on the nozzle never losing its place.

---

## 5. Directions: the motors and the camera picture

Every command after this one works in **the camera picture's directions**, as you see them on the display's screen:

- `jog 20 0` moves the nozzle 20 mm towards the **right edge** of the picture.
- `jog 0 20` moves it 20 mm towards the **bottom edge** of the picture.

"Up" and "down" here mean towards the top and bottom edges of the picture on the screen, never the nozzle's height. The nozzle always stays at the same height; it only moves around flat, above the plate.

The motors don't know where the camera is, so this stage measures which way each motor moves in the picture, once, and saves it. After that, the robot turns every move to match the picture. You don't need to change `$3` or rewire anything.

1. Start the camera server (if it isn't running), open the display's live view, and make sure the nozzle is in the picture.
2. Check the nozzle has 20 mm of free room in every direction.
3. Run:

   ```bash
   python3 pi/robot_grbl.py axes
   ```

4. Press Enter, and the **X motors** move the nozzle 20 mm. Look at the live view and type which way the nozzle moved on the screen: `right`, `left`, `up` (towards the top edge) or `down` (towards the bottom edge). It then moves back.
5. The same for the **Y motor**.

   ```
   Next: the X motors move the nozzle 20 mm. Press Enter to move
   Which way did the nozzle move in the camera picture? ...: down
   Next: the Y motor moves the nozzle 20 mm. Press Enter to move
   Which way did the nozzle move in the camera picture? ...: left
   Saved in .../pi/robot_axes.json: the X motors move down and the Y motor moves left in the picture.
   ```

   One answer must be left or right, and the other up or down. If both are left/right (or both up/down), it says so and saves nothing: run it again and watch closely.

6. Check it, watching the live view:

   ```bash
   python3 pi/robot_grbl.py jog 20 0
   ```

   ```bash
   python3 pi/robot_grbl.py jog -20 0
   ```

   ```bash
   python3 pi/robot_grbl.py jog 0 20
   ```

   ```bash
   python3 pi/robot_grbl.py jog 0 -20
   ```

   - [ ] `jog 20 0` moves the nozzle towards the **right edge** of the picture, and `jog -20 0` brings it back.
   - [ ] `jog 0 20` moves it towards the **bottom edge** of the picture, and `jog 0 -20` brings it back.

If you already know the answers, you can skip the questions, e.g. `python3 pi/robot_grbl.py axes --x down --y left`.

**Run `axes` again** whenever you move or turn the camera, change `$3`, or swap a motor's wires. Then redo the camera calibration (stage 9).

The camera should look **straight down** at the plate from above (stage 0). If it looks at the plate from the side, at an angle, the pancake looks oval in the picture and the topping circles come out the wrong size.

---

## 6. The pump

Test with **water** first: it's easy to clean up, and it shows the direction and the flow without wasting syrup.

1. **Power off.** Check the L298N wiring against the table in [pi/ROBOT.md, section 1](pi/ROBOT.md#1-wiring):
   - [ ] ENA's jumper removed, ENA to the shield's **Z+** signal pin
   - [ ] IN1 to the L298N's own +5V, IN2 to GND
   - [ ] Pump supply + to **+12V**, − to **GND**, **and a wire from the L298N's GND to a GND pin on the shield** (common ground)
   - [ ] Pump wires on OUT1/OUT2
   - [ ] 5V-EN jumper on, and the pump supply is 12 V or less
2. Put the pump's inlet tube in a cup of water and hold the nozzle over a second cup or the sink. Power on.
3. Run the pump for 3 seconds at full speed. (`--flow` goes **before** `pump`.)

   ```bash
   python3 pi/robot_grbl.py --flow 1 pump 3
   ```

   - [ ] The pump turns for about 3 seconds, then stops.
   - [ ] Water comes **out** of the nozzle, not back into the cup. If it's backwards, power off and swap OUT1 and OUT2.
   - [ ] It stops cleanly when told to, with no drip that keeps going.

   You can also run it until you press Enter, like the pump switch on Ricky's control page (`ricky_pumptest.js`): `python3 pi/robot_grbl.py --flow 1 pump`. If anything is left running, `python3 pi/robot_grbl.py pump off` stops it.

   **If the pump doesn't turn at all**, check you have the pump fix: `grep -c "G1 F" pi/robot_grbl.py` should print a number above 0 after `git pull`. Without it, GRBL's laser mode keeps the pump at zero power when the robot isn't moving. Then check the common ground wire and that ENA is on **Z+**. To see exactly what's sent, add `-v`: `python3 pi/robot_grbl.py -v --flow 1 pump 3` should show `G1 F1200` and then `M3 S1000`.

4. Check the speed control. Run it at half and at a quarter:

   ```bash
   python3 pi/robot_grbl.py --flow 0.5 pump 3
   ```

   ```bash
   python3 pi/robot_grbl.py --flow 0.25 pump 3
   ```

   - [ ] Each one is clearly slower than the last. If the pump runs at the same speed every time, the ENA jumper is probably still on, or `$32`/`$30` aren't set. If it doesn't turn at all at 0.25, note the lowest setting that works.

5. Empty the water: take the inlet out of the cup and run `python3 pi/robot_grbl.py --flow 1 pump`, press Enter once the water has stopped coming out. Dry the nozzle.

6. **Fill with syrup.** Put the inlet in the syrup and start the pump. With no number, it runs until you press Enter, so you can watch the syrup climb the tube:

   ```bash
   python3 pi/robot_grbl.py --flow 1 pump
   ```

   Press **Enter** as soon as syrup comes out of the nozzle, catching it on a paper towel. Filling a long tube can take a minute or more, especially with thick, cold syrup. Run it again if there are still air bubbles. Wipe the nozzle.

   A fixed time works too, e.g. `pump 60` for a minute, once you know how long your tube takes.

---

## 7. Dry run: everything moving, no syrup

This checks a whole drawing's moves with the camera watching, before any syrup is used. Put a pancake (or a paper circle the same size) on the plate.

1. **Centre the nozzle over the pancake.** Jog it in small steps while watching the live view:

   ```bash
   python3 pi/robot_grbl.py jog 5 0
   ```

   Once it's right over the centre, save that position:

   ```bash
   python3 pi/robot_grbl.py center set
   ```

   From then on, whenever you've jogged away (to fill the pump, to clean the nozzle, or to test a move), this brings the nozzle back to the saved centre:

   ```bash
   python3 pi/robot_grbl.py center
   ```

   It remembers every `jog` since `center set`. It can't follow the gantry being pushed by hand, a drawing stopped halfway (Ctrl-C or an error), or a move typed with `send`. After any of those it says it doesn't know where the nozzle is: jog it back over the centre by eye and run `center set` again.

   **Drawings are centred on wherever the nozzle is when they start**, and every drawing returns there at the end. If you start one away from the saved centre, it warns you first: run `center`, then draw again.

2. Draw a 60 mm square with the pump off:

   ```bash
   python3 pi/robot_grbl.py square 60
   ```

   - [ ] The square is centred on the pancake in the live view, and the nozzle comes back to the centre.

3. A design with the pump off. `--flow 0` keeps the pump still:

   ```bash
   python3 pi/robot_grbl.py --flow 0 draw spiral
   ```

   - [ ] The nozzle stays over the pancake the whole time (the spiral is the biggest design), and never hits the frame.

---

## 8. Syrup on paper

Now find the pump setting and speed that give a good line, about **5 mm wide**. Use paper, not pancakes: it's cheap and you can measure the line with a ruler.

1. Put a sheet of white paper on the plate, taped down. Bring the nozzle back to the centre with `python3 pi/robot_grbl.py center`.
2. Draw the heart with the default settings (pump 75%, 20 mm/s):

   ```bash
   python3 pi/robot_grbl.py --flow 0.75 --speed 20 draw heart
   ```

   `--flow` and `--speed` must come **before** the command (`draw`, `pancake`, `pump`…). Put after it, they give `unrecognized arguments`.

3. Measure the line width in a few places with a ruler.
   - Too thin, or broken: raise `--flow` (up to 1) or lower `--speed`.
   - Too wide, or puddles: lower `--flow` or raise `--speed`.
   - A blob where each stroke starts: the pump is priming too long, or the speed is too slow.
   - Thin for the first few millimetres of each stroke: normal. The learning loop improves it, but not completely.

4. New sheet of paper, adjust, draw again. Change one thing at a time.

   - [ ] The line is about 5 mm wide with: `--flow ____  --speed ____`. **Use these numbers in every command from here on.**

5. Try the other designs with those settings: `star`, `smiley` (face, mouth and two eyes; with `--drops` each eye is one drop), `A`, `spiral`, and the simple shapes `square`, `circle` and `triangle`.

   ```bash
   python3 pi/robot_grbl.py --flow 0.75 --speed 20 draw star
   ```

   - [ ] Each design is recognisable and fits on a 12 cm circle.

   **Smaller pancakes:** the heart, star, smiley, A, square, circle and triangle reach about 30–35 mm from the centre, so they fit a 9–10 cm pancake as they are. The spiral reaches 52 mm and needs about 12 cm. `--fit` scales any design to the pancake's diameter in mm (it then reaches 80% of the way to the edge), and works with `--drops` and `--pulse` too:

   ```bash
   python3 pi/robot_grbl.py --flow 1 draw spiral --fit 100 --drops 8
   ```

   Measure your pancake and use its real diameter. `--scale 0.75` scales by a fixed amount instead. The line width stays the same, so the spiral's arms get closer: about 17 mm apart on a 10 cm pancake instead of 22 mm. `pancake` takes `--fit` and `--scale` too, and learns each size separately.

Syrup is thicker when cold. Test at the temperature you'll use it at, and expect the setting to drift a little during the day.

### If nothing comes out at first

The syrup has to fill the whole tube before anything reaches the nozzle, and a short drop or the first part of a line isn't enough to do that. Fill the tube first (stage 6, step 6). Or add `--prime` to `draw`, `dots` or `pancake`: before anything moves, it asks you to hold a cup under the nozzle, runs the pump at full power until you press Enter (when syrup comes out), then asks you to take the cup away and draws.

```bash
python3 pi/robot_grbl.py --flow 1 draw heart --drops 8 --prime
```

If the syrup slips back down the tube between runs, use `--prime` every time, and check the tube sits fully in the pump's rollers.

### If the syrup splashes, or the line is too thick

A nozzle that's high above the pancake splashes, and a pump that needs a high `--flow` to turn at all gives thick lines. Lowering the nozzle helps most. Without that, two ways of drawing put down less syrup. Both work at full pump power, so the pump always starts:

- **Drops:** the nozzle stops every few millimetres along the design and pumps one drop, so there's no moving stream to splash. `--drops` is the distance between drops in mm, and `--drop-time` sets how long each one pumps (bigger drops):

  ```bash
  python3 pi/robot_grbl.py --flow 1 draw heart --drops 8 --drop-time 0.5
  ```

  After each drop the nozzle stays still for half a second (`--drop-wait 0.5`), so syrup that keeps running out of the nozzle once the pump stops lands on the same drop. **If you get two drops for every one** (common with thin, watery syrup), the second one is that run-off landing after the nozzle has moved. Try, one change at a time:

  1. A longer wait: `--drop-wait 1`.
  2. Less pumping per drop: `--drop-time 0.3`, or even `0.2`.

  ```bash
  python3 pi/robot_grbl.py --flow 1 draw heart --drops 8 --drop-time 0.3 --drop-wait 1
  ```

  Thicker (or colder) syrup drips less. The calibration dots (stage 9) wait after each dot the same way.

- **Pulses:** the nozzle keeps moving, and the pump runs for the first number of millimetres, then is off for the second, over and over. You get a beaded or dashed line with about a third of the syrup:

  ```bash
  python3 pi/robot_grbl.py --flow 1 --speed 20 draw spiral --pulse 4,8
  ```

Try them on paper and adjust: closer drops (`--drops 6`) or longer pulses (`--pulse 6,6`) join up into more of a line. `pancake` (the learning loop) still draws continuous lines: it learns from the line's width, which drops don't have. The topping guide hasn't been tried on a design made of drops yet, so check its circles stay off the syrup.

---

## 9. Camera calibration

This teaches the code where each robot millimetre lands in the camera's picture. It's needed for the learning loop (stage 11). Redo it whenever the camera or the robot moves, and after running `axes` again.

1. Put a pancake on the plate, centred under the nozzle (`python3 pi/robot_grbl.py center`). Check the camera server is still running.
2. **All five dots must land well inside the pancake.** The camera only looks for syrup inside the pancake's edge, so a dot on the edge or past it isn't seen. The dots are the corners of a square around the nozzle plus one extra dot, and they don't depend on the pancake's size. Choose the square's size with `--size` (mm) to fit your pancake:

   | Pancake across | `--size` |
   |---|---|
   | 13 cm or more | `80` (the default) |
   | 11–12 cm | `60` |
   | 9–10 cm (small waffles) | `50` |

   ```bash
   python3 pi/robot_grbl.py --flow 0.75 dots --size 50
   ```

   For drops, `--flow 1` with the drop settings from stage 8 works too, e.g. `--flow 1 dots --size 50`. Each dot waits still afterwards, as `--drop-wait` does.

3. Check the live view: five distinct dots, all inside the pancake, none smeared together. If the pattern sits to one side, the nozzle wasn't over the pancake's centre: wipe or replace the pancake, centre the nozzle and draw them again. `calibrate` looks for the size you last drew, so there's nothing else to set.
4. Run the calibration:

   ```bash
   python3 pi/ilc/robot_loop.py calibrate
   ```

   - [ ] It finds all 5 dots and saves `pi/ilc/calibration.json`.

If it says *could not match the dots*, an axis direction is probably wrong: run the direction setup again ([stage 5](#5-directions-the-motors-and-the-camera-picture)). If it can't find 5 dots, look at http://raspberrypi.local:8000/api/snapshot.jpg: dots too small (raise `--flow`), on or past the pancake's edge (a smaller `--size`, or centre the nozzle better), or a glare spot.

The dots pancake can be eaten.

---

## 10. The first decorated pancake

The whole thing, start to finish. Ideally ask someone who hasn't seen the robot to do the topping part.

**Before:**

- [ ] Camera server running; display open on the **Raspberry Pi** tab, showing the live view
- [ ] Under the pancake photo, *Take the photo when the robot says the syrup is done* is ticked
- [ ] **Pancake diameter** set to the real pancake's size
- [ ] Toppings chosen under *Toppings*, and a layout under *Layout* (start with *Hug the syrup*)
- [ ] Nozzle at the centre (`python3 pi/robot_grbl.py center`), tube full of syrup

**Run it:**

1. Put a fresh pancake on the plate, centred under the nozzle.
2. Draw the heart, photograph it and learn from it, in one command:

   ```bash
   python3 pi/robot_grbl.py --flow 0.75 --speed 20 pancake heart
   ```

   The robot draws the syrup, tells the display it's done, takes its own photo, measures the line and saves what it learned. It prints the width error, e.g. `{'rms_mm': 0.6, 'within_1mm': 0.9, ...}`.

   (No calibration yet? Use `draw heart` instead, then send the signal yourself with `python3 pi/robot_client.py`.)

3. On the display:
   - [ ] Within about a second of the robot finishing, the live view changes to the photo with topping circles, and says *The robot finished the syrup, so I took the photo*.
   - [ ] *What the camera found* says *Pancake found* and *Syrup found*, with a sensible syrup percentage.
   - [ ] Turn on **Show what the camera detected**: pink covers the syrup and nothing else, the green circle sits on the pancake's edge. If not, adjust the **Syrup detection threshold** under *Tuning* and note the value: ____.
   - [ ] The circles stay off the syrup and inside the pancake.

4. **Decorate.** Put each topping on its circle and tap the circle to check it off.
   - [ ] The toppings fit the circles (if they're the wrong size, the pancake diameter setting is off, or the camera is tilted).
   - [ ] When every circle is ticked, the celebration screen appears.
   - [ ] The tester understood what to do without help.

5. Take a photo of the finished pancake for the team.

**Optional checks:**

- Press **Export for the robot team** and measure one or two spots on the real pancake with a ruler. `x_mm`/`y_mm` are from the pancake centre, +x right, +y down in the picture. They should be within a few millimetres.
- Switch the screen to **Projector** if you're shining the circles onto the pancake.
- Try the other layouts (*Take turns*, *Sprinkle*, *Surprise me*) on the same photo.

---

## 11. Several pancakes: learning

Each `pancake` run learns from the last one for that design. Most of the improvement comes in the first 3 pancakes.

1. For each pancake: put it down, check the nozzle is still centred (it returns there by itself; `center` brings it back if you jogged it), and run the same command as stage 10:

   ```bash
   python3 pi/robot_grbl.py --flow 0.75 --speed 20 pancake heart
   ```

2. After a few, see the trend:

   ```bash
   python3 pi/ilc/robot_loop.py status
   ```

   ```
   heart        flow     5 pancakes   width error (mm): 0.72 -> 0.33 -> 0.92 -> 0.26 -> 0.28
   ```

   - [ ] The width error goes down over 3–5 pancakes. Single pancakes jump around (warmer syrup, a darker pancake); judge the trend, not one number.
   - [ ] The blob at the end of each stroke gets smaller.

3. Try other designs the same way (`star`, `spiral`, `smiley`, `A`, `square`, `circle`, `triangle`). Each design learns separately.

Every photo is kept in `pi/ilc/corrections/photos/`. If the error goes **up** steadily, stop and share the photos and the `status` output: the calibration may be off, or `--flow` is far from right. To start a design over, delete `pi/ilc/corrections/<design>.json`.

To draw without changing what's been learned (e.g. for a demo), add `--no-learn`: `python3 pi/robot_grbl.py --flow 0.75 --speed 20 pancake heart --no-learn`.

---

## 12. Cleaning up

1. Take the pump's inlet out of the syrup. Run it into a cup until it's empty: `python3 pi/robot_grbl.py --flow 1 pump`, then Enter.
2. Put the inlet in **warm water** and pump it through until the water runs clear, then pump air to empty it.
3. Switch off the 12–24 V and pump power, then the Pi (`sudo shutdown now`).
4. Wipe the nozzle, the plate and the gantry. Check no syrup reached the electronics.

---

## When something goes wrong

| What you see | Look at |
|---|---|
| A test in stage 1 fails | Share the output before going further |
| Display can't connect, live view missing, wrong detection | [TESTING.md, troubleshooting](TESTING.md#troubleshooting) |
| `no answer from GRBL`, motors skipping, fighting, wrong direction | [MOTOR_TESTING.md, what to try](MOTOR_TESTING.md#what-you-see-and-what-to-try) |
| `ALARM` | Fix the cause, then `python3 pi/robot_grbl.py send '$X'` |
| Pump doesn't turn | `git pull` for the laser-mode fix (stage 6); common ground wire from the L298N to the shield; ENA jumper removed; ENA on Z+ (not the GND beside it); `$32=1`, `$30=1000` |
| Pump always full speed | ENA jumper still on |
| Nothing comes out for the first drops or the start of a line | The tube isn't full yet: `pump` until syrup comes out, or add `--prime` (stage 8) |
| Pump runs backwards | Swap OUT1 and OUT2 (power off) |
| Blobs all along the line | `$32` isn't 1 (laser mode) |
| Drawing is off-centre on the pancake | Re-centre the nozzle with `jog`; don't move the gantry by hand between runs |
| Drawing is mirrored, turned or upside down in the photo | Run `python3 pi/robot_grbl.py axes` again (stage 5) |
| `calibration.json not found` | Run stage 9, or use `draw` instead of `pancake` |
| A note says *the motor directions aren't set up yet* | Run `python3 pi/robot_grbl.py axes` (stage 5) |
| `could not match the dots` | The directions are wrong: run `axes` again (stage 5) |
| The display didn't take the photo after the robot finished | The auto-photo box is unticked, the live view wasn't on, or the robot is talking to a different server (`pancake --server http://...`) |
| Toppings don't fit the circles | Pancake diameter setting; camera tilted |

---

## Results sheet

Copy this into a GitHub issue or a message to the team.

```
Date:
Testers:
Pi model:              Camera: Pi Camera Module / USB webcam (model:        )
Syrup/sauce:           Pancake diameter:

Stage 1, automated tests:     pass / fail
Stage 2, camera and display:  pass / fail
Stage 3, Arduino and GRBL:    pass / fail    GRBL version:
Stage 4, motors:              pass / fail    $100:     $101:
Stage 5, directions:          pass / fail    X motors move: ______  Y motor moves: ______
  (full motor results sheet: MOTOR_TESTING.md)
Stage 6, pump:                pass / fail
  direction right first time: yes / no      lowest working --flow:
Stage 7, dry run:             pass / fail
Stage 8, syrup on paper:      --flow ____  --speed ____  line width ____ mm
Stage 9, calibration:         pass / fail
Stage 10, first pancake:
  display took the photo by itself:  yes / no
  best detection threshold:
  toppings fit the circles:          yes / no
  tester understood without help:    yes / no
Stage 11, learning:
  design:        pancakes:        width error first -> last:      mm

Photos attached:
Anything else:
```
