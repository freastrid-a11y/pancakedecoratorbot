# Current motor test: X2 cable correction first

Use [START_HERE_X2.md](START_HERE_X2.md) for the current Windows/Uno setup.
The 8 December measurements identify X2's winding pairs as contacts 1-3 and 2-4.
X1 and Y have pairs 1-2 and 3-4. On the standard adjacent-pair shield output,
X2 needs a different cable order before software tests can be meaningful.

1. Disconnect both USB and battery. Keep pump power disconnected.
2. Cross only the two middle conductors of X2's four-contact **shield-end** cable
   using a correctly terminated adapter or a properly repinned plug. Leave the
   motor-end connector alone. Do not infer colors from an unconfirmed annotation.
3. With the motor connected to its cable and that cable unplugged from the shield,
   remeasure all six contact combinations. The shield-facing end must now show
   winding pairs 1-2 and 3-4, with the four cross-pairs open/OL.
4. Measure and record the existing X/A/Y driver VREFs. Changing the cable does not
   set VREF, and the resistance readings do not establish rated motor current.
5. With external battery power OFF and USB ON, run the bench configuration below.
   The command asks for `OFF` before opening the port.

```powershell
python -m pip install -r requirements-hardware.txt
python pancake_hardware_test.py --port COM4 configure-bench
python pancake_hardware_test.py --port COM4 check
```

After the wiring and VREF checks, disengage the belts completely, reconnect the
motor cables with all power off, and power USB plus the shield. Leave the pump
power disconnected. Test one logical axis at a time:

```powershell
python pancake_hardware_test.py --port COM4 jog 4 0 --speed 1
python pancake_hardware_test.py --port COM4 jog 0 4 --speed 1
```

An X command drives both X and A when A clones X STEP and DIR. A positive jog is
one-way; it has no automatic reverse/return. To test X2 alone, disconnect X1 from
X **with both USB and battery off** first, while the shafts are mechanically free.

Only after those moves are smooth, use a slow back-and-forth test:

```powershell
python pancake_hardware_test.py --port COM4 motors 2 --axes x --speeds 1 --step
python pancake_hardware_test.py --port COM4 motors 2 --axes y --speeds 1 --step
```

This command intentionally reverses. The one-way jog above is the better first
test for distinguishing commanded reversal from unwanted rocking.

The older `pi/robot_grbl.py motors` CLI now defaults to 2 mm, Y only and 1 mm/s.
Its drawing/camera paths remain a later stage. Use the root-level bench utility
for this repair. The previous 5/20/50 mm/s sweep is no longer the default plan.

Offline checks, without hardware:

```powershell
python tests/test_hardware_controller.py
python tests/test_robot_grbl.py
```

The first test needs only Python's standard library. The existing drawing tests
also require NumPy. A software PASS confirms the protocol behavior under the
fake controller, not the physical cable, motor, VREF or actual motion.
