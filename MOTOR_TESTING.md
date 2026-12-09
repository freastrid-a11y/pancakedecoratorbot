# Testing the motors

This is a step-by-step plan for checking that the robot's stepper motors work: the two X motors and the Y motor, driven by the Arduino Uno, the CNC Shield V3 and DRV8825 drivers running GRBL. It starts with no hardware at all and ends with the full test at drawing speed. Each stage only adds one new thing, so if something goes wrong you know which piece to look at.

The pump isn't part of this test: it stays off the whole time. The L298N board only drives the pump, so it doesn't need to be connected for these stages. The pump has its own test, `python3 pi/robot_grbl.py pump 3`, described in [pi/ROBOT.md](pi/ROBOT.md#5-first-runs).

| Stage | What you need | Time |
|---|---|---|
| [0. Current unloaded bench setup](#0-current-bench-setup-motors-and-boards-only) | Current X1 / new Y / X2, boards, multimeter | Short checks |
| [1. Automated tests](#1-automated-tests) | A laptop or the Pi | 2 min |
| [2. The Arduino on its own](#2-the-arduino-on-its-own) | The Pi, the Uno with GRBL on it, a USB cable | 5 min |
| [3. Before turning on the motor power](#3-before-turning-on-the-motor-power) | The shield, the drivers, the motors, a multimeter | 15 min |
| [4. One axis at a time, slowly](#4-one-axis-at-a-time-slowly) | The full gantry, a 12–24 V supply | 10 min |
| [5. The full motor test](#5-the-full-motor-test) | The same | 5 min |
| [6. Accuracy: does it come back?](#6-accuracy-does-it-come-back) | A pen, a ruler | 15 min |
| [7. Faster and further (optional)](#7-faster-and-further-optional) | The same | 10 min |

Write down what you find as you go. There's a [results sheet](#results-sheet) at the end.

> **Safety:** always turn the 12–24 V power off before plugging or unplugging a motor or a driver. Disconnecting a motor while powered can destroy a DRV8825; disconnect USB as well as motor power before changing wiring. To stop the motors in an emergency, switch off the 12–24 V supply. Ctrl-C on the Pi stops sending moves, but GRBL still finishes the move it already has.

---

## 0. Current bench setup: motors and boards only

The complete structure is **not** required to use this guide. Stages 1 and 2,
the electrical parts of stage 3, and the unloaded checks below can be done now.
Gantry squareness, belt travel, positioning accuracy and drawing-speed tests must
wait until the mechanical structure is assembled. Keep the original stages below
as the later test plan. Free-shaft rotation does not validate a completed robot.

### Current motors and evidence

| Role | Shield slot | Physical motor | What is established |
|---|---|---|---|
| X1 | X | Minebea 17PM-K142BP03CN | Old cable pairs 1-2 = 5.30 ohms, 3-4 = 5.40 ohms; rated current unknown |
| Y, replacement | Y | STEPPERONLINE 17HS19-2004S1, S/N 202604300209 | Manufacturer: 2.0 A/phase, 1.6 ohms/phase, 1.8 degrees/step; replacement cable not yet measured |
| X2 | A, cloning X STEP and DIR | Creality 42-34(Z), formerly Y | Old cable pairs 1-3 = 6.20 ohms, 2-4 = 6.30 ohms; exact variant current unknown |

The sheet's **old Y** readings of 1.6/1.6 ohms belong to the previous Y motor
(Shinano Kenshi STA-42D2017-01), not to this STEPPERONLINE replacement. Do not
reinterpret that sheet as a measurement of the new motor. The shorted-probe
reading was 0.50 ohm; subtract it only if it applies to that particular reading.
Resistance identifies windings but cannot establish rated current or voltage.

For the new Y, the manufacturer's winding pairs are **black-green** and
**red-blue** (A+/A-/B+/B- = black/green/red/blue). Verify the supplied cable with
the meter at its actual four-contact shield-facing plug; colors alone do not
confirm how an adapter or replacement cable is terminated. Its final contacts
must have finite resistance only on 1-2 and 3-4, with the other four pairs OL.

X2's measured interleaved pairs require the old-contact order **1,3,2,4** at one
end of the cable: cross only the middle conductors, with **USB and battery OFF**.
Use a properly terminated adapter or repinned plug and remeasure all six pairs.
If that correction has already been made, verify the final pairs rather than
crossing it a second time. Reversing the whole plug or changing GRBL settings
cannot correct mixed windings. See [the detailed X2 procedure](START_HERE_X2.md#1-correct-x2s-cable-with-all-power-disconnected).

### Physical DRV8825 current limits (R100 carriers)

Both sense resistors on each reported carrier are R100 = 0.100 ohm. For that
hardware, the nominal full-scale/peak winding-current limit is:

`I_limit [A] = VREF [V] / (5 * 0.100) = 2 * VREF [V]`.

| Motor / driver slot | Proposed initial VREF | Nominal current limit | Status / next adjustment |
|---|---:|---:|---|
| X1 / X | 0.15 V | 0.30 A | Provisional short unloaded test only; rated current unconfirmed; no automatic increase |
| New Y / Y | 0.25 V | 0.50 A | Below the verified 2.0 A/phase rating; start here |
| X2 / A | 0.15 V | 0.30 A | Provisional short unloaded test only; correct winding order first; no automatic increase |

These are **proposed settings, not measured VREFs or validated operating ratings**.
X1 and X2's low-current trials do not certify that any current is safe for an
unidentified variant. If either still rocks, stop and inspect the winding pairs,
connectors, actual VREF and driver behavior; do not compensate by raising current.

Only for the identified **new Y**, if the cable is verified but the initial
short move stalls, try **0.30 V (0.60 A), then 0.35 V (0.70 A), then 0.40 V
(0.80 A)**. Change one setting between brief tests, remeasure, and stop at the
first smooth result. Do not keep stepping upward through a rocking fault. Stay
at or below 0.40 V for this initial bench procedure; this is a chosen test cap,
not the motor's rated limit. Persistent jitter needs diagnosis, not another
increase. Record temperature if a suitable sensor is available; stop for rapid
heating, thermal cycling, resets or stalling. Do not test hot parts by touch.

**Do not set 1.00 V merely because it calculates to the motor's 2.0 A rating.**
The carrier's cooling, construction and shared supply have not been qualified
for that current. The DRV8825 chip rating is not a guarantee for every carrier.
TI also notes degraded current accuracy below 1 V VREF: the low-current numbers
above are nominal, not precision current measurements.

The new Y's nominal winding drop is `2.0 A * 1.6 ohms = 3.2 V` at rated current.
That calculation is **not** a required shield supply voltage. Use the existing
9-12.6 V / 3 A battery on the shield's motor-power terminals, with the Uno on
USB. The DRV8825 regulates winding current; never connect a winding directly to
the battery. Keep the loaded voltage above the driver's 8.2 V operating minimum.
The battery's 3 A rating is a shared input limit, not 3 A available to every motor
and not a direct sum of the motor phase currents. Its adequacy under later
combined motor/pump load remains to be measured. Pump power stays disconnected
for these motor tests. Do not raise supply voltage to cure jitter.

### Measure and adjust VREF: five steps

| Step | USB | Shield battery | Motor plugs / pump | Action |
|---|---|---|---|---|
| 1 | OFF / unplugged | OFF / unplugged | Unplug all three motors from shield; pump power disconnected | Label X/X1, Y/new Y, A/X2; check carrier orientation and both R100 resistors |
| 2 | OFF | OFF | Motors and pump remain disconnected | Meter black lead in COM, red in V/ohms; select DC volts; clip black to confirmed shield GND; identify the carrier's documented VREF test point |
| 3 | ON | ON | Motors and pump remain disconnected | Touch red probe to VREF without bridging nearby pins; record X, Y and A before changing anything |
| 4 | OFF while adjusting; ON only to remeasure | OFF while adjusting; ON only to remeasure | Motors and pump remain disconnected | After supplies discharge, make a tiny adjustment using the carrier's procedure; remove the tool, power up and remeasure; repeat toward the table value; rotation direction/amount is not universal |
| 5 | OFF before reconnecting; then ON | OFF before reconnecting; then ON after USB | Reconnect verified motors to X/Y/A only after shutdown; pump power still disconnected | Disengage all belts, secure the motors, then perform the short unloaded tests below |

If the manufacturer requires another adjustment procedure, follow that procedure
with insulated tools. Do not probe an unidentified point or use the meter's A/mA
socket for VREF. Never change motor plugs, drivers or jumpers while powered.
**No PowerShell command, GRBL setting or firmware upload adjusts these VREFs.**

### Software settings and short tests

In the repository folder on Windows, close every other serial client. With
**USB ON and shield/pump battery power OFF**, use the existing bench utility:

```powershell
python -m pip install -r requirements-hardware.txt
python pancake_hardware_test.py --port COM4 configure-bench
python pancake_hardware_test.py --port COM4 check
python pancake_hardware_test.py --port COM4 send '$N'
```

Type `OFF` only after disconnecting external battery power. This writes/readbacks
`$110=$111=300` mm/min, `$120=$121=2.5` mm/s^2 and `$1=25` ms. It preserves direction,
limits/homing, pump PWM and steps/mm. Investigate nonempty startup blocks before
motor power. A new motor does not by itself require a GRBL reflash.

For the new Y's verified 1.8-degree step angle, all three microstep jumpers
(1/32), a 20-tooth pulley and 2-mm belt pitch give nominal `$101=160` steps/mm.
Set just Y if it needs correcting, still with external power OFF:

```powershell
python pancake_hardware_test.py --port COM4 send '$101=160'
```

Do not overwrite X's scale solely because Y changed. X1 and X2 must eventually
produce matching belt travel per pulse when coupled; A clones X and has no
independent steps/mm setting in this GRBL setup. Their compatibility and loaded
synchronization still need measurement.

After the wiring and VREF checks, **power OFF to reconnect**, then turn USB and
shield battery ON with belts disengaged and pump power disconnected. First test
new Y, then X (X and A turn together):

```powershell
python pancake_hardware_test.py --port COM4 jog 0 4 --speed 1
python pancake_hardware_test.py --port COM4 jog 4 0 --speed 1
```

Each is a one-way move, without an automatic return. For new Y at 160 steps/mm,
4 nominal mm is 640 microsteps / approximately 36 shaft degrees, about 4.4 s
with this acceleration. It is not measured belt travel. Only after steady
rotation, the original controller can also run short intentional reversals:

```powershell
python pi/robot_grbl.py --port COM4 motors 2 --axes y --speeds 1 --step
python pi/robot_grbl.py --port COM4 motors 2 --axes x --speeds 1 --step
```

These out-and-back moves deliberately reverse; rocking during one commanded
direction is a different symptom. Keep a physical battery disconnect accessible;
a software abort does not replace it. Record actual VREFs and new Y's six cable
readings in [the existing sheet](measurements/after_rewire.csv).

Sources: [STEPPERONLINE product specifications](https://www.omc-stepperonline.com/nema-17-bipolar-59ncm-84oz-in-2a-42x48mm-4-wires-w-1m-cable-connector-17hs19-2004s1),
[manufacturer drawing/datasheet](https://files.omc-stepperonline.com/17HS19-2004S1_Full_Datasheet.pdf),
[TI DRV8825 datasheet, sections 7.3 and 8.3.2](https://www.ti.com/lit/ds/symlink/drv8825.pdf),
and [carrier current-limit/cooling guidance](https://www.pololu.com/product/2133).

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
- [ ] It ends with `Settings look right.` Review any warnings against the current test stage. For the present unloaded bench, `$1=25` is intentional and continuous holding is not required; use stage 0's profile rather than copying assembled-machine settings.
- [ ] `$100` and `$101` (steps per mm) are set for your belts: **160** at 1/32 microstepping, **80** at 1/16. If they're wrong, every distance in this test is wrong too.
- [ ] For the current bench keep `$110=$111=300`. Only after assembly and current/thermal checks should speed be raised progressively. The later 50 mm/s sweep requires a 3000 mm/min cap; lower caps intentionally limit it.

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

Set the current limit using **stage 0's per-motor table and measurement procedure**.
The new Y is identified, but X1 and X2's rated currents remain unknown. Do not
assume all NEMA 17 motors need 1.5 A, all three VREFs should match, or every
adjusting screw is the correct measurement point. Record the actual values:

- [ ] X/X1: ____ V   Y/new Y: ____ V   A/X2: ____ V
- [ ] Replacement Y cable measured separately; old Y's readings kept historical.
- [ ] X2's final shield-end winding pairs verified as 1-2 and 3-4.

---

## 4. One axis at a time, slowly

**For assembled gantry travel.** Before assembly use stage 0's free-shaft tests;
they cannot validate nozzle direction, belt tension or gantry squareness.

Now the motors move for the first time. Run the Y axis on its own first, because it has only one motor, then X, which has two.

1. Jog the nozzle to the middle of its travel. For example, 10 mm in +x:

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
- [ ] The directions are right. Open the camera's live view if you have it: `X +` moves right in the picture and `Y +` moves down. If one is backwards, reverse it with `$3`: `1` reverses X, `2` reverses Y, `3` reverses both. For example `python3 pi/robot_grbl.py send '$3=2'`.
- [ ] Each move ends where it started.

---

## 5. The full motor test

**Later, after assembly, current checks and progressively qualified speeds.**
The CLI now defaults to a short Y-only bench test; the explicit arguments below
request the original full sweep. Do not run this sweep on the present bench.

This runs both axes in both directions at 5, 20 and 50 mm/s, then both axes together, corner to corner. It takes about a minute.

Put a small pen mark on the bed (or a piece of tape) right under the nozzle, then run:

```bash
python3 pi/robot_grbl.py motors 20 --axes xy --speeds 5,20,50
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
- [ ] No rapid heating or thermal cycling is observed; record temperatures if a suitable sensor is available. Do not use touching the driver as a temperature test.

Add `-v` before `motors` (`python3 pi/robot_grbl.py -v motors`) to see every G-code line as it's sent.

---

## 6. Accuracy: does it come back?

The robot has no endstops, so it relies on never losing a step. This stage checks that.

1. **Repeat.** Run the full test three times in a row without touching the gantry:

   ```bash
   python3 pi/robot_grbl.py motors 20 --axes xy --speeds 5,20,50
   ```

   - [ ] After every run the nozzle is still over the pen mark. A small drift that grows with each run means lost steps.

2. **Measure the distance.** Mark the nozzle position, jog 100 mm in x, and measure how far it actually moved:

   ```bash
   python3 pi/robot_grbl.py jog 100 0
   ```

   - [ ] It moved 100 mm (±0.5 mm). If not, set `$100` = current value × 100 ÷ measured distance.

   Jog back with `jog -100 0`, then do the same for Y with `jog 0 100` and `$101`.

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
| A motor buzzes or shakes but doesn't turn | Mixed windings, loose contact, current/driver or motion issue | Power USB and battery off; verify all six winding pairs and actual VREF first; only the identified Y has the bounded adjustment sequence in stage 0 |
| The two X motors fight each other | One of them is wired backwards | Power off; swap the two wires of **one coil** on **one** X motor |
| Only one X motor turns | The A slot isn't cloning X | Check the A-slot jumpers are set to X and the A driver is seated |
| An axis goes the wrong way | Direction setting | Change `$3` (stage 4) |
| Moves are the wrong length | Wrong steps per mm, or a different microstepping on that driver | Fix `$100`/`$101` (stage 6); check the jumpers |
| Clicking, or the nozzle doesn't return to the mark | Lost steps: too fast, too much acceleration, too little current, or the gantry binding | Lower acceleration and speed appropriate to the test stage; the current bench uses 2.5 mm/s^2 and 300 mm/min; check wiring, VREF and free travel before any current increase |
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
Stage 4, one axis at a time:    pass / fail   $3 needed:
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
