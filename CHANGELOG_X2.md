# X2 wiring repair package, 8 December 2026

Based on Bruce's uploaded `pancakedecoratorbot-main(1).zip` and partial resistance
results. The original uploaded archive was not overwritten.

## Hardware finding

X1 and Y report adjacent winding pairs 1-2 and 3-4. X2 reports interleaved pairs
1-3 and 2-4. On the standard shield output this mixes the two physical windings
across the driver's bridge pairs. Correct X2's shield-end cable using the
old-contact order 1,3,2,4, then verify continuity before a powered test.

The screenshot's wire colors are not confirmed to be X2's. The instructions use
measured contact positions instead. At the initial X2 repair stage exact rated currents and measured VREFs were
unknown. The replacement Y rating is now sourced below; X1/X2 ratings and all
actual VREFs remain unknown. No current increase or firmware reflash is prescribed as a cure
for mixed coil wiring.

## Changes

- Added `START_HERE_X2.md`, with the raw findings, hardware correction, remeasurement,
  USB/battery states and short PowerShell commands.
- Added the root-level `pancake_hardware_test.py` from the earlier bench kit and
  extended it with `configure-bench`. The command requires an operator statement
  that external battery power is off, applies low motion limits, reads them back,
  and preserves directions, endstop/homing settings, PWM settings and the existing
  steps/mm unless a scale is explicitly supplied. It sends no motor or pump-on
  command. It records transcripts. The default motor-test speed is 1 mm/s.
- Added `requirements-hardware.txt` (pyserial) and the offline bench tests.
- Changed the older `pi/robot_grbl.py motors` CLI default from 20 mm / both axes /
  5,20,50 mm/s to 2 mm / Y only / 1 mm/s. Its programmatic motor-test default is
  also 2 mm at 1 mm/s. Drawing and learning algorithms were not rewritten.
- Changed the older settings checker to accept $1=25 for bench use instead of
  recommending continuous holding for every bench run. Updated its regression
  check accordingly.
- Replaced the assembled-mechanism motor test plan with the current unloaded
  bench procedure. Added current-stage links to README.md and pi/ROBOT.md and
  corrected the latter's generic motor-current paragraph.
- Added the raw measurement JSON and a blank post-repair CSV. The original source
  screenshot remains in the project attachments.

## Verification performed

- `python tests/test_hardware_controller.py`: 24 tests passed against a fake serial
  controller. Includes the new settings write/readback, alarm and mismatch refusal,
  cancellation before port opening, pump-off motor moves, abort and port closure.
- `python tests/test_robot_grbl.py`: all existing controller/drawing checks passed
  after the intended bench idle-delay expectation was updated.
- 12 documented bench commands passed offline `--dry-run` previews.
- Python syntax was checked for both controller files and both controller test files.
- Independently applied the middle-contact permutation to all six X2 resistance
  observations: only new 1-2 and 3-4 are connected. This verifies the proposed
  mapping mathematically, not the physical workmanship.
- The deliverable ZIP was checked for archive integrity and original file preservation.

## Still to verify physically

Post-adapter winding pairs, actual VREF and coil-current limits, stable motion,
driver/motor temperatures, supply voltage under load, gantry synchronization and
loaded travel. The shafts must remain mechanically free for the initial tests.
No physical hardware was operated while producing this package.

The root-level bench tool is the supported path for this repair. The older
camera/drawing entry point remains a later assembled-system workflow.

## Replacement Y and driver setup update

- Modified existing repository files only; added no new repository files.
- Restored the original MOTOR_TESTING.md stages 1-7 and added stage 0 for the
  incomplete mechanism, coil verification, sourced Y specifications, per-driver
  VREF proposals and five-step USB/battery measurement procedure. Later full sweeps
  now use explicit arguments because the CLI defaults are intentionally gentle.
- Identified new Y as STEPPERONLINE 17HS19-2004S1, S/N 202604300209: manufacturer
  rates 2.0 A/phase, 1.6 ohms/phase and 1.8 degrees/step. Initial unloaded proposal
  is Y VREF 0.25 V / nominal 0.50 A, with bounded conditional trials up to 0.40 V.
  X1 and X2 remain provisional 0.15 V / nominal 0.30 A; their rated currents cannot
  be established from winding resistance and are not guessed.
- Preserved historical Y resistance readings and added an explicit current motor
  map. Added blank replacement-Y cable readings to the existing CSV. No actual
  VREF, repaired cable or powered-test result is fabricated.
- Kept controllers and firmware unchanged: VREF requires a physical adjustment.
  No pump wiring, supply-voltage increase or full-current Y operation is prescribed.
- Manufacturer and TI sources are linked in MOTOR_TESTING.md. The low-VREF current
  conversions are nominal because TI notes reduced accuracy below 1 V VREF.
