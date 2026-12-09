# Testing the motors

This is a step-by-step plan for checking that the robot's stepper motors work: the two X motors and the Y motor, driven by the Arduino Uno, the CNC Shield V3 and DRV8825 drivers running GRBL. It starts with no hardware at all and ends with the full test at drawing speed. Each stage only adds one new thing, so if something goes wrong you know which piece to look at.

The pump isn't part of this test: it stays off the whole time. The L298N board only drives the pump, so it doesn't need to be connected for these stages. The pump has its own test, `python3 pi/robot_grbl.py pump 3`, described in [pi/ROBOT.md](pi/ROBOT.md#5-first-runs).

| Stage | What you need | Time |
|---|---|---|
| [1. Automated tests](#1-automated-tests) | A laptop or the Pi | 2 min |
| [2. The Arduino on its own](#2-the-arduino-on-its-own) | The Pi, the Uno with GRBL on it, a USB cable | 5 min |
| [3. Before turning on the motor power](#3-before-turning-on-the-motor-power) | The shield, the drivers, the motors, a multimeter | 15 min |
| [4. One axis at a time, slowly](#4-one-axis-at-a-time-slowly) | The full gantry, a 12–24 V supply | 10 min |
| [5. The full motor test](#5-the-full-motor-test) | The same | 5 min |
| [6. Accuracy: does it come back?](#6-accuracy-does-it-come-back) | A pen, a ruler | 15 min |
| [7. Faster and further (optional)](#7-faster-and-further-optional) | The same | 10 min |

Write down what you find as you go. There's a [results sheet](#results-sheet) at the end.

> **Safety:** always turn the 12–24 V power off before plugging or unplugging a motor or a driver. A DRV8825 is destroyed if a motor is disconnected while it's powered. To stop the motors in an emergency, switch off the 12–24 V supply. Ctrl-C on the Pi stops sending moves, but GRBL still finishes the move it already has.

---

## 1. Automated tests

This checks the code against a fake GRBL, with no Arduino. Run it from the project folder:

```bash
python3 tests/test_robot_grbl.py
```

- [ ] It ends with `All robot_grbl tests passed.`
- [ ] The lines starting with `ok  motor test:` are all there (6 of them).

If it fails, stop here and share the output.

---

## 2. The Arduino on its own

This checks the Pi can talk to GRBL. Only the Uno's USB cable to the Pi is needed. Leave the shield's 12–24 V power **off**. If GRBL isn't on the Uno yet, follow [pi/ROBOT.md, section 2](pi/ROBOT.md#2-put-grbl-on-the-uno) first.

```bash
python3 pi/robot_grbl.py check
```

Add `--port /dev/ttyUSB0` before `check` if your Uno shows up as `ttyUSB0` (`ls /dev/ttyACM* /dev/ttyUSB*` tells you).

- [ ] It prints `Grbl 1.1…` and a list of `$` settings.
- [ ] It ends with `Settings look right.` If it prints lines starting with `!`, send the settings it asks for, for example `python3 pi/robot_grbl.py send '$1=255'`, and run `check` again.
- [ ] `$100` and `$101` (steps per mm) are set for your belts: **160** at 1/32 microstepping, **80** at 1/16. If they're wrong, every distance in this test is wrong too.
- [ ] `$110` and `$111` (top speed) are at least `3000`. GRBL never goes faster than this, so with a lower value the 50 mm/s moves in stage 5 quietly run slower.

---

## 3. Before turning on the motor power

With the 12–24 V power **off**, check the hardware. The details and pictures are in [pi/ROBOT.md, section 1](pi/ROBOT.md#1-wiring).

- [ ] The DRV8825s are in the **X**, **Y** and **A** slots, the Z slot is empty, and each driver's **EN** pin lines up with the shield's **EN** pin.
- [ ] The same microstepping jumpers are on under every driver.
- [ ] The two jumpers next to the A slot are set to clone **X**.
- [ ] Each motor's cable is plugged in firmly. The two X motors go into the X and A slots, the Y motor into Y.
- [ ] The power supply's + and − go to the right terminals on the shield.
- [ ] The gantry moves freely by hand, with nothing in its way, and the belts are tight.
- [ ] The nozzle has **at least 20 mm of free travel in every direction** (more if you use a longer distance in stage 7). There are no endstops, so nothing stops the gantry at the edge of the frame.

Then turn the power on and **set the current limit** on each driver before running the motors. Measure the voltage between the driver's small adjusting screw and GND. Current limit = 2 × that voltage. Set it to about 70% of the motor's rated current: for a 1.5 A NEMA 17, about **0.5 V**. The rated current is on the motor's label next to its model number (for example `17HS4401`). A number like `202106111` is usually a date or batch code, not the model.

- [ ] X driver: ____ V   Y driver: ____ V   A driver: ____ V (all about the same)

---

## 4. One axis at a time, slowly

Now the motors move for the first time. Run the Y axis on its own first, because it has only one motor, then X, which has two.

1. Jog the nozzle to the middle of its travel. For example, 10 mm to one side:

   ```bash
   python3 pi/robot_grbl.py jog 10 0
   ```

2. Run Y on its own, slowly, a short distance, pressing Enter before each move:

   ```bash
   python3 pi/robot_grbl.py motors 10 --axes y --speeds 5 --step
   ```

   It prints each move and waits for Enter:

   ```
   [1/2] Y +10 mm and back at 5 mm/s. Press Enter to run
   [2/2] Y -10 mm and back at 5 mm/s. Press Enter to run
   Done: the nozzle should be exactly where it started.
   ```

3. Then X the same way:

   ```bash
   python3 pi/robot_grbl.py motors 10 --axes x --speeds 5 --step
   ```

Watch and listen during each move:

- [ ] Y moves smoothly, without clicking or grinding.
- [ ] **Both X motors turn together.** The gantry stays square, and the belts stay tight on both sides. If the X motors fight each other (a buzz and little or no movement), switch the power off right away and see [What you see, and what to try](#what-you-see-and-what-to-try).
- [ ] Each axis moves in a straight line, along one direction only. Which way that is in the camera picture doesn't matter here: `python3 pi/robot_grbl.py axes` measures it once after the motor tests (see [FULL_TEST.md, stage 5](FULL_TEST.md#5-directions-the-motors-and-the-camera-picture)).
- [ ] Each move ends where it started.

---

## 5. The full motor test

This runs both axes in both directions at 5, 20 and 50 mm/s, then both axes together, corner to corner. It takes about a minute.

Put a small pen mark on the bed (or a piece of tape) right under the nozzle, then run:

```bash
python3 pi/robot_grbl.py motors
```

```
[1/13] X +20 mm and back at 5 mm/s
[2/13] X -20 mm and back at 5 mm/s
[3/13] X +20 mm and back at 20 mm/s
…
[12/13] Y -20 mm and back at 50 mm/s
[13/13] both axes together: corner to corner, 20 mm from the centre each way, at 20 mm/s
Done: the nozzle should be exactly where it started.
Done.
```

- [ ] Every move runs, smoothly, at every speed.
- [ ] No clicking, grinding or stalling, especially at 50 mm/s and when changing direction.
- [ ] In the corner to corner move, the nozzle goes in straight diagonal lines. A curved or bent line means one axis is slower or slipping.
- [ ] The nozzle ends exactly over the pen mark.
- [ ] Afterwards, the motors and drivers are warm, not too hot to touch for a few seconds.

Add `-v` before `motors` (`python3 pi/robot_grbl.py -v motors`) to see every G-code line as it's sent.

---

## 6. Accuracy: does it come back?

The robot has no endstops, so it relies on never losing a step. This stage checks that.

1. **Repeat.** Run the full test three times in a row without touching the gantry:

   ```bash
   python3 pi/robot_grbl.py motors
   ```

   - [ ] After every run the nozzle is still over the pen mark. A small drift that grows with each run means lost steps.

2. **Measure the distance.** Mark the nozzle position, move the X motors 100 mm, and measure how far it actually moved. `--motors` moves the motors' own axes, whichever way they go in the camera picture:

   ```bash
   python3 pi/robot_grbl.py jog --motors 100 0
   ```

   - [ ] It moved 100 mm (±0.5 mm). If not, set `$100` = current value × 100 ÷ measured distance.

   Jog back with `jog --motors -100 0`, then do the same for the Y motor with `jog --motors 0 100` and `$101`.

3. **Check the shape.** Draw a 60 mm square without syrup:

   ```bash
   python3 pi/robot_grbl.py square 60
   ```

   - [ ] The corners are square and it returns to the start.

---

## 7. Faster and further (optional)

Use this to find the robot's limits, or to retest after changing the acceleration or the current. Move the nozzle so there's room first.

```bash
python3 pi/robot_grbl.py motors 40 --speeds 20,40,50
```

- [ ] Note the fastest speed with no skipping: ____ mm/s. Drawing normally runs at about 20 mm/s and travel moves at 50 mm/s, so both should be well within it.

Speeds above `$110`/`$111` (in mm/min ÷ 60) are capped by GRBL, so `--speeds 80` with `$110=3000` still runs at 50 mm/s.

---

## What you see, and what to try

| What you see | Likely cause | What to try |
|---|---|---|
| `no answer from GRBL` | GRBL not on the Uno, or the wrong port | Check `ls /dev/ttyACM* /dev/ttyUSB*`, add `--port`; upload GRBL ([pi/ROBOT.md, section 2](pi/ROBOT.md#2-put-grbl-on-the-uno)) |
| `permission denied` | Your user can't use USB serial ports | `sudo usermod -aG dialout $USER`, then log out and back in |
| Commands finish but nothing moves | No 12–24 V power, or the drivers' current limit is near 0 | Check the supply and its polarity; set the current limit (stage 3) |
| A motor buzzes or shakes but doesn't turn | A coil wired wrongly, or the current too low | Power off; check the motor cable; raise the current a little |
| The two X motors fight each other | One of them is wired backwards | Power off; swap the two wires of **one coil** on **one** X motor |
| Only one X motor turns | The A slot isn't cloning X | Check the A-slot jumpers are set to X and the A driver is seated |
| The nozzle moves the wrong way in the camera picture | The motor directions aren't set up | `python3 pi/robot_grbl.py axes` ([FULL_TEST.md, stage 5](FULL_TEST.md#5-directions-the-motors-and-the-camera-picture)) |
| Moves are the wrong length | Wrong steps per mm, or a different microstepping on that driver | Fix `$100`/`$101` (stage 6); check the jumpers |
| Clicking, or the nozzle doesn't return to the mark | Lost steps: too fast, too much acceleration, too little current, or the gantry binding | Lower `$120`/`$121` (try `200`), then `$110`/`$111`; raise the current a little; check the gantry moves freely |
| Motor or driver too hot to touch | Current too high | Lower the current limit; check the heat sinks are on |
| `ALARM` | GRBL stopped, for example after a reset | Fix the cause, then `python3 pi/robot_grbl.py send '$X'` |
| `error:…` | GRBL rejected a line, often a bad setting | Run `check` and fix the settings it lists |

---

## Results sheet

Copy this into a GitHub issue or a message to the team.

```
Date:
Tester:
Motors (model from the label, rated current):
Microstepping (1/16 or 1/32):     $100:     $101:
Power supply voltage:
Driver voltages (current limit):  X:      Y:      A:

Stage 1, automated tests:       pass / fail
Stage 2, Arduino on its own:    pass / fail   GRBL version:
Stage 3, wiring checks:         pass / fail
Stage 4, one axis at a time:    pass / fail
Stage 5, full motor test:       pass / fail
  skipping seen at (speed/axis):
  returned to the pen mark:     yes / no (off by ___ mm)
Stage 6, accuracy:
  3 runs in a row, drift:       ___ mm
  100 mm jog measured:          X ___ mm   Y ___ mm
  60 mm square:                 ok / not square / didn't return
Stage 7, fastest with no skipping: ___ mm/s
Motor/driver temperature:       cool / warm / too hot

Anything else:
```
