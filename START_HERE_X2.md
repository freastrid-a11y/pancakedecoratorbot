# X2 repair and short bench tests

Updated for the replacement Y motor, STEPPERONLINE 17HS19-2004S1.
Use [MOTOR_TESTING.md, stage 0](MOTOR_TESTING.md#0-current-bench-setup-motors-and-boards-only)
for the current motor assignments, sourced Y specifications, per-driver VREF
settings and five-step measurement procedure. The full original testing stages
remain in that guide for later assembled-gantry checks.

## What the measurements establish

| Motor role / shield slot | First measured winding | Second measured winding |
|---|---|---|
| X1 / X | contacts 1-2: 5.30 ohms | contacts 3-4: 5.40 ohms |
| Previous Y / Y (Shinano Kenshi, removed) | contacts 1-2: 1.6 ohms | contacts 3-4: 1.6 ohms |
| X2 / A | contacts 1-3: 6.20 ohms | contacts 2-4: 6.30 ohms |

These are historical readings taken before the Y replacement. The new
STEPPERONLINE Y cable has not been measured; do not assign the old Y readings
to it. Its manufacturer specifies black-green and red-blue windings; verify the
final shield-facing contact pairs independently.

The other four combinations are reported OL/open for each measured motor. No cable-motion
intermittency was reported. The probe-short reading is 0.50 ohm. These are raw
measurements. If that lead resistance applies to every reading, the approximate
winding resistances are X1 4.8/4.9 ohms, Y 1.1/1.1 ohms and X2 5.7/5.8 ohms.
Contact and meter uncertainty remain. None of these values establishes a rated
motor current or voltage, and no actual VREF values have been supplied yet.

**X2 has a different contact order.** A standard CNC Shield V3 motor header
connects one winding to its first adjacent pair and the other winding to its
second adjacent pair. The measured X1 and previous Y cables have that arrangement; X2's
reported pairs are interleaved. This is a strong explanation for its rocking.
Physical testing after correction is still required to confirm the outcome.

The color annotation in the screenshot is **not confirmed to belong to X2**.
Use contact positions and measurements, not an assumed black/green/blue/red order.

## 1. Correct X2's cable with ALL power disconnected

Disconnect battery and USB, and keep the pump power disconnected. Let the motor
supply discharge. Identify the X2 cable by tracing it from the physical motor
currently assigned to X2. Leave the motor-end connector unchanged.

At the cable's four-contact **shield-facing end**, exchange the two middle
conductors. Use a properly terminated crossover adapter or have a teammate who
can release and relatch the connector contacts repin that plug. If the connector
is fixed/molded, use an adapter rather than forcing its contacts. Do not press
loose wires against shield pins for a powered test.

| New shield-facing position | Connect to this OLD cable contact |
|---|---|
| 1 | 1 |
| 2 | 3 |
| 3 | 2 |
| 4 | 4 |

The two outer conductors stay in place. The two middle conductors cross. Reversing
the entire plug does not convert the interleaved coil pairs into adjacent pairs.
This correction is at one end only, not at both ends of the same cable.

**Verify before plugging it into the shield.** With the cable connected to its
motor but completely disconnected from the shield, measure all six combinations
at the final shield-facing connector:

| Pair after correction | Required result |
|---|---|
| 1-2 | finite winding resistance, approximately the previous 6.2-ohm reading |
| 3-4 | finite winding resistance, approximately the previous 6.3-ohm reading |
| 1-3, 1-4, 2-3, 2-4 | OL/open |

Small resistance differences can arise from contacts and the meter. The important
first check is which pairs are connected. If the pattern differs, stop and send
the six readings and connector photos. Do not increase VREF or run a motor test
to compensate for an incorrect pair pattern.

## 2. Record and adjust VREF separately

Follow [MOTOR_TESTING.md, stage 0](MOTOR_TESTING.md#0-current-bench-setup-motors-and-boards-only).
For the reported R100 DRV8825 carriers, proposed initial targets are **X/X1 0.15 V,
Y/replacement 0.25 V, A/X2 0.15 V**. These are not recorded measurements.

The new Y's 2.0 A/phase rating is sourced from STEPPERONLINE; X1/X2's rated currents
remain unconfirmed. Resistance alone cannot establish those ratings. No software
command adjusts VREF, and a current increase cannot repair mixed winding pairs.
Keep the existing 9-12.6 V / 3 A battery; pump power remains disconnected during
motor tests. Use the primary guide's five-step power-state table, not an assumed
potentiometer rotation. All three actual VREF readings remain blank until measured.

## 3. Apply a gentle motion profile with battery power OFF

Use the existing Git checkout on the `hardware-bench-fix` branch. Open PowerShell
in its top-level folder.
Close Arduino Serial Monitor and every other serial client. COM4 is the last
reported port; use the actual port if it changes.

USB is ON. External shield and pump battery power are OFF/disconnected.

```powershell
python -m pip install -r requirements-hardware.txt
python pancake_hardware_test.py ports
python pancake_hardware_test.py --port COM4 configure-bench
python pancake_hardware_test.py --port COM4 check
python pancake_hardware_test.py --port COM4 send '$N'
```

`configure-bench` asks you to type `OFF` before it opens the serial port. It saves
and reads back only these settings:

| Setting | Bench value | Meaning |
|---|---:|---|
| $110, $111 | 300 | X/Y speed caps, mm/min (5 mm/s) |
| $120, $121 | 2.5 | X/Y acceleration, mm/s squared |
| $1 | 25 | Disable holding current about 25 ms after movement |

It preserves the existing X/Y steps/mm, direction mask, endstop/homing settings,
and pump PWM configuration. It does not unlock alarms or reset EEPROM.

The earlier session used $100=$101=160: nominal for 200 full steps/revolution,
1/32 microsteps, a 20-tooth pulley and 2-mm belt pitch. This is not calibrated
travel. Verify the current readback and jumpers. If those assumptions are correct
and only new Y's scale needs correcting, with battery power still OFF use:

```powershell
python pancake_hardware_test.py --port COM4 send '$101=160'
```

Do not change X's scale solely because Y was replaced. Both X motors share
X STEP/DIR, so their travel per pulse must eventually be verified to match.

Read and investigate any nonempty startup blocks ($N0/$N1) before motor power.
Opening USB normally resets the Uno, so the pump must remain physically
disconnected even for a motor-only test. No GRBL firmware re-upload is needed.

## 4. Short one-way shaft tests AFTER the cable and current checks

Keep the shafts mechanically free: remove/disengage the loose Y belt as well as
the unfinished X belts. A loose belt can still catch. With both supplies OFF,
connect X1 to X, X2 to A, and Y to Y. A must clone both X STEP and X DIR. Keep
M0/M1/M2 jumpers in place on each driver (1/32 for DRV8825).

Power USB and then the shield battery. Pump power remains disconnected.

```powershell
python pancake_hardware_test.py --port COM4 jog 4 0 --speed 1
```

This commands X, so both X1 and A/X2 receive the same STEP/DIR signals. It requests
one positive move and no automatic return. With 160 steps/mm and a 1.8-degree
motor, 4 nominal mm is approximately 36 shaft degrees, not four revolutions.
The low-speed move is about 4.4 seconds with the proposed acceleration.

Then test Y:

```powershell
python pancake_hardware_test.py --port COM4 jog 0 4 --speed 1
```

If X2 alone must be isolated, power BOTH supplies off, unplug X1 from X, and
repeat the X jog with the mechanically free X2 in A. Never disconnect a motor
while powered, and do not run a single X motor once the two are mechanically
coupled by the gantry.

Stop for shaft rocking, stalled motion, unexpected resets or heating. Keep the
physical motor-power disconnect accessible. Ctrl+C requests an abort over USB;
it cannot replace a physical power cutoff.

After one-way moves are smooth, use only stage 0's short out-and-back commands
in MOTOR_TESTING.md. Its stages 4-7 are the later assembled-gantry plan. They intentionally reverse, which is different from jitter.
If direction correction is later needed, $3 changes the entire logical X axis,
including A. It cannot independently reverse only X2. Correct a single motor's
polarity within one verified winding, with all power off, after the coil grouping
has been established. Gantry direction must eventually be checked by belt travel.

## What to send back

- X2's six post-correction contact readings, plus a photo of the completed adapter/plug.
- Measured driver VREF: X, Y and A; all six readings for the replacement Y cable.
- The `check` transcript and the exact jog log from `logs/`.
- Whether each shaft rotates steadily, rocks without progressing, or only makes
  an audible whine while rotating. If a driver swap is repeated, label the boards
  and record whether the symptom follows a board or the physical motor/cable.

The supplied measurements are transcribed in `measurements/resistance_results.json`.
The original screenshot remains in the project attachments.
`measurements/after_rewire.csv` has blank fields for the next readings.

## References

- Pololu, incorrect coil pairing causes erratic motion: https://www.pololu.com/docs/0J88/2
- Pololu, DRV8825 current limiting and powered-disconnection warning: https://www.pololu.com/product/2133
- GRBL settings and units: https://github.com/gnea/grbl/wiki/Grbl-v1.1-Configuration

This package was tested offline. The physical repair, VREFs, temperatures, loaded
motion, gantry synchronization and completed robot are not yet verified.
