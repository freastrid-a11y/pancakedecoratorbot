# The robot's motors and pump

The motors are driven by an **Arduino Uno** with a **CNC Shield V3** and **DRV8825** drivers, running **GRBL 1.1**. GRBL is the standard firmware for this board: it turns G-code into motor steps, moves both axes together in straight lines with smooth acceleration, and runs the pump with a PWM output.

The Raspberry Pi does everything else. `pi/robot_grbl.py` sends the G-code over USB. [docs/robot-workflow.pdf](../docs/robot-workflow.pdf) explains the whole flow, from a design to G-code to motor steps.

```
Raspberry Pi                                     Arduino Uno + CNC Shield V3 (GRBL)
 designs.py: path in mm, a point every 2 mm        X slot ─ X motor 1 ┐ belt, both move together
 ILC: pump setting at each point       ── USB ──►  A slot ─ X motor 2 ┘ (A clones X)
 camera server, display                            Y slot ─ Y motor
 robot_grbl.py: sends one G-code line per point    D11 (Z+ pin) ─ L298N motor driver ─ peristaltic pump
```

Each 2 mm piece of the path is one line, for example `G1 X12.400 Y-3.100 F1200 S640`: move to that point at 20 mm/s with the pump at 64%. The ILC learns the `S` number (or the `F` number) for each piece.

## 1. Wiring

> **Always turn the 12–24 V power off before plugging or unplugging a motor or a driver.** A DRV8825 is destroyed if a motor is disconnected while it's powered.

**Drivers**
- Put the DRV8825s in the **X**, **Y** and **A** slots. The Z slot stays empty.
- Each driver's **EN** pin goes to the shield's **EN** pin. The DRV8825's small adjusting screw ends up on the opposite side from an A4988's, so check the labels rather than copying a photo of a different driver. A driver put in backwards burns out.
- Stick the heat sinks on.

**Microstepping:** three jumpers (M0, M1, M2) under each driver. All three on gives 1/32 steps, which is smooth and quiet. Use the same setting on every driver.

**The second X motor (A slot):** the shield has jumpers next to the A slot that choose which axis A copies. Set both of them (STEP and DIR) to **X**. Check the labels printed on your board. Both X motors then always get exactly the same steps.
- If the two X motors turn in opposite directions and fight each other, turn the power off and swap the two wires of **one coil** on **one** of the motors. The two wires of a coil are the pair that makes the shaft hard to turn when you touch their ends together.

**Motor current:** set each driver's current limit before running the motors for long. Measure the voltage between the adjusting screw and GND with the power on. Current limit = 2 × that voltage, so 0.5 V gives 1.0 A. Set it to about 70% of the motor's rated current: for a 1.5 A NEMA 17, about 0.5 V.

**Power:** 12–24 V into the shield's blue screw terminal (check + and −). The Uno itself gets its power from the Pi's USB cable.

**The pump, through an L298N motor driver board.** An Arduino pin gives 5 V and at most about 0.04 A, while the pump needs 12 V and a few hundred mA. The L298N switches the pump's 12 V supply on and off thousands of times a second, following the pump signal from GRBL, so the pump runs at the speed the signal asks for.

| L298N terminal | Connect to |
|---|---|
| **ENA** | Pull its jumper off first. Then connect it to the shield's **Z+** endstop pin (the signal pin, not the GND beside it). In GRBL 1.1 this is D11, the pump signal. |
| **IN1** | The L298N's own **+5V** screw terminal. With the 5V-EN jumper on, the board makes 5 V from its 12 V input. |
| **IN2** | **GND**: the GND pin next to Z+ on the shield. |
| **+12V** | The pump power supply's **+** |
| **GND** | The pump power supply's **−**, **and** a wire to a GND pin on the shield. The common ground is needed, or the pump signal has nothing to be measured against. |
| **OUT1, OUT2** | The pump's two wires. If it pumps backwards, swap them. |
| **5V-EN jumper** | Leave it on. This needs a supply of 12 V or less on +12V. |

- ENA, IN1 and IN2 together mean: one direction (IN1 high, IN2 low), with ENA's on/off signal setting the speed. GRBL's `S` value (0–1000) becomes 0–100% pump speed.
- The L298N loses about 2 V, so a 12 V pump runs a little slower than on a direct 12 V supply. That's fine: you choose `--flow` to suit when you first test the pump.
- The L298N has protection diodes built in, so no extra diode is needed.
- If the shield already runs on 12 V, the L298N can share that supply. If the shield runs on 24 V, give the pump a separate 12 V supply.

If your pump is driven by a stepper motor rather than a DC motor, this part is different; ask before wiring it.

## 2. Put GRBL on the Uno

Done once, on the Pi over SSH. The Uno only needs its USB cable to the Pi; the shield's 12–24 V power can stay off. The same steps, with troubleshooting, are on the last page of [docs/robot-workflow.pdf](../docs/robot-workflow.pdf).

```bash
sudo apt install -y gcc-avr avr-libc avrdude make python3-serial
```

```bash
cd ~ && git clone --depth 1 https://github.com/gnea/grbl.git
```

```bash
cd ~/grbl && make
```

`make` builds `grbl.hex` (about 29.7 KB, which fits in the Uno's 32 KB). Find the Uno's port: `/dev/ttyACM0` on a genuine Uno, often `/dev/ttyUSB0` on a clone.

```bash
ls /dev/ttyACM* /dev/ttyUSB*
```

```bash
avrdude -p atmega328p -c arduino -P /dev/ttyACM0 -b 115200 -D -U flash:w:grbl.hex:i
```

It should end with `avrdude done. Thank you.`. If it says `not in sync` or `programmer is not responding`, the Uno probably has the older bootloader that many clones use: run it again with `-b 57600`.

**Alternative, from a laptop with the Arduino IDE:** download GRBL (github.com/gnea/grbl → Code → Download ZIP) and unzip it. Copy the inner `grbl` folder (not `grbl-master`) into `~/Arduino/libraries/`. Then **File → Examples → grbl → grblUpload**, board **Arduino Uno**, **Upload**.

## 3. Connect it to the Pi

Plug the Uno into a USB port on the Pi, then on the Pi:

```bash
python3 pi/robot_grbl.py check
```

Add `--port /dev/ttyUSB0` before `check` if your Uno showed up as `ttyUSB0`.

`check` prints GRBL's version and settings, and tells you which settings to change. If it says "permission denied", add yourself to the group that may use USB serial ports, then log out and back in:

```bash
sudo usermod -aG dialout $USER
```

## 4. GRBL settings

Send each setting with `python3 pi/robot_grbl.py send '$32=1'`. Use single quotes, or the shell eats the `$`. GRBL saves the settings on the Uno, so this is done once.

| Setting | Value | Why |
|---|---|---|
| `$32` | `1` | **Laser mode. Required.** Without it, GRBL stops for a moment at every pump change, which leaves blobs along the line. It also turns the pump off during travel moves. |
| `$30` | `1000` | Pump setting 100% = S1000 |
| `$31` | `0` | Pump setting 0% = S0 |
| `$1` | `255` | Keep the motors powered, so the gantry can't be pushed out of place between pancakes |
| `$100`, `$101` | steps per mm for X and Y | GT2 belt on a 20-tooth pulley: **160** at 1/32 microstepping, **80** at 1/16. Then measure (below). |
| `$110`, `$111` | `3000` | Top speed, mm per minute (50 mm/s) |
| `$120`, `$121` | `300` | Acceleration, mm/s². Lower it if the motors skip or the gantry shakes. |
| `$3` | `0` | Reverses X (1), Y (2) or both (3). Not needed for the camera's directions: `axes` takes care of those (see "Directions" below). |

**Measure steps per mm.** Put a pen mark at the nozzle's position, then:

```bash
python3 pi/robot_grbl.py jog --motors 100 0
```

Measure how far it actually moved, then set `$100` = current value × 100 ÷ measured distance. Do the same for the Y motor with `jog --motors 0 100` and `$101`. (`--motors` moves the X motors and the Y motor themselves, whichever way they go in the camera picture.)

**Directions.** Designs, `jog` and every drawing command use mm from the pancake centre in **the camera picture's directions: +x towards the right edge of the picture, +y towards the bottom edge**. ("Down" means towards the bottom of the picture on the screen, not the nozzle's height.) Which way each motor moves in the picture depends on how the camera and the motors are mounted, so measure it once, with the camera's live view open:

```bash
python3 pi/robot_grbl.py axes
```

It moves the X motors 20 mm and asks which way the nozzle moved on the screen (right, left, up or down), moves back, then does the same for the Y motor. The answers are saved in `pi/robot_axes.json`, and every command uses them from then on. If you already know them: `axes --x down --y left`. Then check: `jog 20 0` should move the nozzle right in the picture, and `jog 0 20` down.

Run `axes` again whenever the camera is moved or turned, `$3` changes or a motor is rewired, then redo the camera calibration. If the directions are wrong, the calibration fails with "could not match the dots". The motor test (`motors`) and `jog --motors` ignore these directions and move the motors' own axes.

## 5. First runs

There are no endstop switches, so **the nozzle's position when a command starts is the pancake centre**. Every drawing command returns there at the end. Don't move the gantry by hand between runs.

GRBL can't remember the centre either: opening the USB port restarts the Uno. So `robot_grbl.py` remembers it in `pi/robot_position.json`. `center set` saves where the nozzle is now as the centre, every `jog` after that is added up, and `center` moves back. A drawing, the motor test or `axes` that is interrupted (Ctrl-C, an error), a move typed with `send`, or the gantry pushed by hand make the saved position unknown. `center` then says so: jog back by eye and run `center set` again.

Set up the directions with `axes` first (see "Directions" above), so `jog` moves the way you see it in the camera picture.

1. Line up the nozzle over the centre of where the pancake will be. Jog in steps (mm), for example `jog -5 0`:

   ```bash
   python3 pi/robot_grbl.py jog 10 0
   ```

   Then save it, so `python3 pi/robot_grbl.py center` can bring the nozzle back later:

   ```bash
   python3 pi/robot_grbl.py center set
   ```

2. Fill the pump's tube with syrup. With no number, `pump` runs until you press Enter: press it when syrup comes out of the nozzle. `pump 60` runs for 60 seconds instead, and `pump off` stops it. `draw`, `dots` and `pancake` also take `--prime`, which does the same (with a cup under the nozzle) right before drawing. The pump is switched on with `G1 F1200` and then `M3 S1000`, as in `ricky_pumptest.js`: in laser mode GRBL keeps the pump at zero power unless it's in G1 mode:

   ```bash
   python3 pi/robot_grbl.py --flow 1 pump
   ```

3. Test the motors **without syrup**. Each axis goes 20 mm out and back in both directions at 5, 20 and 50 mm/s, then both axes move together corner to corner. The pump stays off the whole time, and the nozzle should end exactly where it started:

   ```bash
   python3 pi/robot_grbl.py motors
   ```

   Watch for:
   - **Both X motors turning together**, with the belt staying tight on both sides. If one fights the other, see "The second X motor" in the wiring section.
   - **Straight moves:** each axis moves along one line only. (`X +` here is the X motors' own direction; which way that is in the picture is what `axes` measures.)
   - **Skipping:** a clicking or grinding sound, or the nozzle not coming back to its pen mark, means lost steps. Lower `$120`/`$121` (acceleration) or `$110`/`$111` (top speed), or raise the driver current a little.
   - **Hot motors or drivers:** warm is fine, too hot to touch for a few seconds means the current limit is too high.

   [MOTOR_TESTING.md](../MOTOR_TESTING.md) walks through this in stages, from the first power-on to measuring accuracy.

   Options: `motors 40` for 40 mm each way, `--axes x` or `--axes y` for one axis, `--speeds 5,10` for other speeds, and `--step` to press Enter before each move so you can watch them one at a time.

4. Draw a 60 mm square **without syrup**. Check that the X motors move together, the corners are square, and it returns to the start:

   ```bash
   python3 pi/robot_grbl.py square 60
   ```

5. Draw a heart with syrup, on paper or a pancake. Adjust `--flow` (pump 0–1) and `--speed` (mm/s) until the line is roughly 5 mm wide:

   ```bash
   python3 pi/robot_grbl.py --flow 0.75 --speed 20 draw heart
   ```

   The built-in designs are `heart`, `star`, `spiral`, `smiley`, `A`, and the simple shapes `square` (46 mm sides), `circle` (6 cm across) and `triangle` (57 mm sides, pointing up). All but the spiral fit a 9–10 cm pancake. `draw square` is the design; the separate `square` command (no `draw`) is the motor test from step 4.

   **Syrup cap.** `draw` and `pancake` don't pump at the full `--flow`: each design has a cap. The star pumps at 1/5 of `--flow` (`--flow 0.75` gives S150). Every other design is scaled from the star by how much syrup it gets per mm of line it needs. That counts the pump time on straight lines, the prime at each stroke start, and the slowdown at corners, where the pump keeps running. So a smooth spiral gets a little more than the star, and the smiley (4 strokes) a little less. `--star-cap 0.3` sets the star's share and scales the others with it. `--no-cap` pumps at the full `--flow`. If the pump doesn't turn at the capped setting (below about S100), raise `--star-cap` or use `--flow 1 --pulse 4,8`.

   If the nozzle is high and the syrup splashes, or the pump only turns at a high `--flow`: `draw heart --drops 8` makes the design from separate drops (the nozzle stops for each, `--drop-time` seconds), and `draw spiral --pulse 4,8` keeps moving but pumps only 4 mm out of every 12 mm. Both can run at `--flow 1`. On a small pancake, `--fit 100` scales the design to a pancake 100 mm across (the spiral needs it below about 12 cm; `--scale 0.75` scales by a fixed amount). With thin syrup, a drop can come out as two: `--drop-wait 1` (stay still longer after each drop, default 0.5 s) and a shorter `--drop-time` fix that.

6. Calibrate the camera. Start the camera server first (`python3 pi/camera_server.py --camera usb`), then draw the calibration dots on a pancake and run the calibration:

   ```bash
   python3 pi/robot_grbl.py dots
   ```

   ```bash
   python3 pi/ilc/robot_loop.py calibrate
   ```

   The dots are the corners of an 80 mm square (plus one), and they must all land inside the pancake: the camera ignores syrup past its edge. On a smaller pancake use a smaller square, about 1/1.6 of the pancake's diameter: `dots --size 50` for a 10 cm waffle. `calibrate` uses the size you last drew.

7. Learn. Run this once per pancake: each run draws, photographs, measures and improves the next one. Use the `--flow` you found in step 5 (options like `--flow` go before the command):

   ```bash
   python3 pi/robot_grbl.py --flow 0.75 pancake heart
   ```

   ```bash
   python3 pi/ilc/robot_loop.py status
   ```

Add `-v` before the command (`python3 pi/robot_grbl.py -v draw heart`) to see every G-code line as it's sent. If GRBL reports an **ALARM**, fix the cause, then unlock it with `python3 pi/robot_grbl.py send '$X'`.

## In Python

```python
import sys; sys.path.insert(0, "pi")
from robot_grbl import Grbl, Robot, RobotConfig, load_axes
from ilc import ILCSettings
from ilc.robot_loop import RobotLoop

robot = Robot(Grbl("/dev/ttyACM0"), RobotConfig(speed=20, axes=load_axes()))   # here = the pancake centre
loop = RobotLoop(ILCSettings(control="flow", nominal=0.75))
for _ in range(5):
    input("Put a new pancake down and press Enter ")
    print(loop.pancake("heart", robot.draw)["stats"])
```

Keeping one program running like this also avoids a small delay: opening the USB connection restarts the Uno, which takes about 2 seconds.

## Testing without the Arduino

```bash
python3 tests/test_robot_grbl.py
```

This checks the G-code against a fake GRBL: the path, the motor test, the pump setting at every point, speed mode, the calibration dots, and errors.
