"""Tests for pi/robot_grbl.py against a fake GRBL (no Arduino needed). Needs numpy.

    python tests/test_robot_grbl.py
"""
import pathlib
import re
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pi"))
from robot_grbl import (Grbl, GrblError, Robot, RobotConfig, axes_matrix, check_settings,   # noqa: E402
                        drop_points, flow_cap, load_axes, pump_seconds_per_mm, picture_direction, pulse_commands, save_axes)
from ilc import get_design, CALIBRATION_DOTS                                   # noqa: E402

GOOD = {0: 10, 1: 255, 30: 1000, 31: 0, 32: 1, 100: 160, 101: 160, 110: 6000, 111: 6000}


class FakeGrbl:
    """Answers like GRBL 1.1 and keeps track of where the nozzle went and when the pump ran."""

    def __init__(self, settings=GOOD, reject=None):
        self.settings = dict(settings)
        self.reject = reject
        self.out = [b"\r\n", b"Grbl 1.1h ['$' for help]\r\n"]
        self.lines = []
        self.pos = np.zeros(2)
        self.offset = np.zeros(2)
        self.pump = 0                 # S while M3 is on, else 0
        self.s = 0
        self.m3 = False
        self.mode = "G0"              # modal motion mode; GRBL starts in G0
        self.power = 0                # what the pump actually gets, as GRBL does it in laser mode
        self.dwells = []              # (seconds, pump power) for every G4
        self.drawn = []               # (from, to, S, F) for every G1
        self.buf = b""
        self.jogging = 0              # status reports left before a jog finishes

    def write(self, data):
        if data == b"?":
            state = "Jog" if self.jogging else "Idle"
            self.jogging = max(0, self.jogging - 1)
            self.out.append(f"<{state}|MPos:{self.pos[0]:.3f},{self.pos[1]:.3f},0.000|FS:0,0>\r\n".encode())
            return
        self.buf += data
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            line = line.decode().strip()
            if not line:
                self.out.append(b"ok\r\n")
                continue
            self.lines.append(line)
            self.out.extend(r.encode() + b"\r\n" for r in self.handle(line))

    def handle(self, line):
        if self.reject and self.reject in line:
            return ["error:20"]
        if self.jogging and not line.startswith("$"):
            return ["error:9"]        # like GRBL: G-code is locked out while a jog runs
        if line == "$$":
            return [f"${k}={v:g}" for k, v in sorted(self.settings.items())] + ["ok"]
        w = dict(re.findall(r"([A-Z])([-\d.]+)", line.replace("$J=", "")))
        if line.startswith("G92"):
            self.offset = self.pos.copy()
        if "S" in w:
            self.s = int(float(w["S"]))
        for m in ("G0", "G1"):
            if re.match(rf"{m}(?!\d)", line):
                self.mode = m
        if "M3" in line:
            self.m3 = True
            # Laser mode ($32=1): M3 only gets its S in G1 mode, otherwise the pump stays off.
            self.power = self.s if self.mode == "G1" else 0
        if line.startswith("M5"):
            self.m3 = False
            self.power = 0
        if line.startswith("G4"):
            self.dwells.append((float(w["P"]), self.power))
        if line.startswith(("G0", "G1", "$J")) and ("X" in w or "Y" in w):
            new = self.pos.copy() if line.startswith("$J") else self.offset.copy()
            if line.startswith("$J"):
                new += [float(w.get("X", 0)), float(w.get("Y", 0))]
            else:
                new += [float(w.get("X", self.pos[0] - self.offset[0])), float(w.get("Y", self.pos[1] - self.offset[1]))]
            if line.startswith(("G0", "G1")):
                self.power = self.s if (self.m3 and line.startswith("G1")) else 0
            if line.startswith("G1"):
                self.drawn.append((self.pos - self.offset, new - self.offset, self.s if self.m3 else 0, float(w["F"])))
            self.pos = new
            if line.startswith("$J"):
                self.jogging = 2
        return ["ok"]

    def readline(self):
        return self.out.pop(0) if self.out else b""

    def reset_input_buffer(self):
        self.out.clear()


def check(cond, msg):
    assert cond, msg
    print("ok ", msg)


# --- connecting and settings
fake = FakeGrbl()
g = Grbl(ser=fake, timeout=1)
check(g.version.startswith("Grbl 1.1"), f"connects and reads the version ({g.version})")
check(g.settings() == {k: float(v) for k, v in GOOD.items()}, "reads the settings")
check(check_settings(g.settings()) == [], "good settings give no warnings")
bad = check_settings({1: 25, 30: 1000, 32: 0, 100: 250, 101: 160})
check(len(bad) == 3 and any("$32" in w for w in bad), "warns about laser mode, $1 and default steps/mm")
check(g.status() == "Idle", "reads the status")

# --- drawing with learned pump commands
fake = FakeGrbl()
robot = Robot(Grbl(ser=fake, timeout=1), RobotConfig(speed=20))
pts = get_design("heart").resampled()
cmds = [np.linspace(0.3, 0.9, len(p)) for p in pts]
robot.draw(pts, cmds, control="flow")
segs = [d for d in fake.drawn]
check(len(segs) == sum(len(p) - 1 for p in pts), f"one G1 per 2 mm segment ({len(segs)})")
ends = np.array([d[1] for d in segs])
check(np.abs(ends - np.vstack([p[1:] for p in pts])).max() < 1e-3, "follows the design's points exactly")
s_sent = np.array([d[2] for d in segs])
s_want = np.round(np.concatenate([c[:-1] for c in cmds]) * 1000)
check(np.array_equal(s_sent, s_want), "the pump PWM at each segment is the learned command (0..1 -> S0..1000)")
check(all(d[3] == 1200 for d in segs), "drawing speed 20 mm/s -> F1200")
check(not fake.m3 and np.allclose(fake.pos, 0), "pump off and back at the centre at the end")
i_m3 = fake.lines.index(next(l for l in fake.lines if "M3" in l))
check(fake.lines[i_m3 - 2].startswith("G0") and fake.lines[i_m3 - 1] == "G1 F1200" and fake.lines[i_m3 + 1].startswith("G4"),
      "travels with G0 (pump off), switches to G1, then starts the pump just before moving")
check(fake.dwells[0][1] == s_want[0], "the pump really runs while it primes (laser mode needs G1 mode)")
check(fake.lines[:4] == ["G21", "G90", "M5", "G92 X0 Y0"], "the start position is the pancake centre")

# --- learning speed instead
fake = FakeGrbl()
robot = Robot(Grbl(ser=fake, timeout=1), RobotConfig(flow=0.6))
sp = [np.full(len(p), 15.0) for p in pts]
sp[0][10:20] = 30.0
robot.draw(pts, sp, control="speed")
check({d[2] for d in fake.drawn} == {600}, "speed mode: constant pump setting")
check(sorted({d[3] for d in fake.drawn}) == [900, 1800], "speed mode: F follows the learned speeds")

# --- flipped y, dots, jog, pump
fake = FakeGrbl()
robot = Robot(Grbl(ser=fake, timeout=1), RobotConfig(flip_y=True))
robot.draw([np.array([[0, 0], [0, 10.0]])], [[0.5, 0.5]])
check(np.allclose(fake.drawn[0][1], [0, -10]), "--flip-y mirrors y")
fake = FakeGrbl()
robot = Robot(Grbl(ser=fake, timeout=1))
robot.dots(CALIBRATION_DOTS)
check(fake.dwells[:2 * len(CALIBRATION_DOTS)] == [(0.6, 750), (0.5, 0)] * len(CALIBRATION_DOTS),
      "calibration: the pump really runs at each dot (laser mode needs G1 mode), then waits still")
stops = [l for l in fake.lines if l.startswith("G0")]
check(len(stops) == len(CALIBRATION_DOTS) + 1 and fake.lines.count("M5") == len(CALIBRATION_DOTS) + 1,
      "calibration: one pumped dot at each position")
robot.jog(5, -3)
check(np.allclose(fake.pos, [5, -3]), "jog moves relative to where the nozzle is")
check(fake.lines[-1].startswith("$J=") and not fake.jogging,
      "jog waits for the jog to finish without sending G-code during it (GRBL answers error:9)")
robot.jog(-5, 3)
check(np.allclose(fake.pos, [0, 0]), "a second jog right after the first works")
robot.pump(2.0)
check(fake.dwells[-2:] == [(2.0, 1000), (0.0, 0)], "pump runs for the given time at full power, then stops")
n = len(fake.lines)
robot.pump(2.0)
check(fake.lines[n:n + 3] == ["G4 P0", "G1 F1200", "M3 S1000"],
      "pump: the same G1 F1200 then M3 S1000 as ricky_pumptest.js, which ran the real pump")
seen = []
robot.pump(None, wait=lambda q: seen.append(fake.power))
check(seen == [1000] and fake.power == 0 and fake.lines[-2:] == ["M5", "G4 P0"],
      "pump with no time: runs at full power until Enter, then stops")
try:
    robot.pump(None, wait=lambda q: (_ for _ in ()).throw(KeyboardInterrupt()))
except KeyboardInterrupt:
    pass
check(fake.power == 0 and "M5" in fake.lines[-2:], "pump: Ctrl-C still switches the pump off")
robot.pump(None, wait=lambda q: None)
fake.lines.append("x")
robot.pump_off()
check(fake.power == 0 and fake.lines[-2] == "M5", "pump off")


class SlowDwell(FakeGrbl):
    """Like real GRBL: a G4 dwell only answers ok once it has finished."""
    def handle(self, line):
        out = super().handle(line)
        if line.startswith("G4"):
            self.ok_at = time.time() + float(line[4:])
        return out

    def readline(self):
        if self.out and self.out[0] == b"ok\r\n" and time.time() < getattr(self, "ok_at", 0):
            return b""
        return super().readline()


fake = SlowDwell()
robot = Robot(Grbl(ser=fake, timeout=0.3))
t0 = time.time()
robot.pump(0.8)
check(time.time() - t0 >= 0.8 and fake.power == 0,
      "pump: a run longer than the usual reply timeout waits for GRBL instead of failing")

# --- motor test
fake = FakeGrbl()
robot = Robot(Grbl(ser=fake, timeout=1))
said = []
n = robot.motor_test(10, (5, 50), say=said.append)
check(n == 9 and len(said) == 10, f"motor test: 2 directions x 2 speeds per axis, plus a diagonal ({n} moves)")
check(all(d[2] == 0 for d in fake.drawn) and not fake.m3, "motor test: the pump stays off")
xs = [d[1][0] for d in fake.drawn]
ys = [d[1][1] for d in fake.drawn]
check(max(xs) == 10 and min(xs) == -10 and max(ys) == 10 and min(ys) == -10, "motor test: both directions on both axes")
check({d[3] for d in fake.drawn} == {300, 3000}, "motor test: runs at each requested speed")
check(np.allclose(fake.pos, 0), "motor test: ends back at the centre")
fake = FakeGrbl()
robot = Robot(Grbl(ser=fake, timeout=1))
robot.motor_test(10, (5,), axes="y", say=said.append)
check(all(d[1][0] == 0 for d in fake.drawn) and len(fake.drawn) == 4, "motor test: --axes y moves only Y")

# --- motor directions in the camera picture (`axes`)
# A robot like the one this was written for: the X motors move the nozzle down in the picture,
# the Y motor moves it left.
MOTOR_TO_PICTURE = {"x": np.array([0, 1]), "y": np.array([-1, 0])}


def in_picture(motor_xy):
    return motor_xy[0] * MOTOR_TO_PICTURE["x"] + motor_xy[1] * MOTOR_TO_PICTURE["y"]


fake = FakeGrbl()
robot = Robot(Grbl(ser=fake, timeout=1))
answers = iter(["", "Down", "", "l"])          # Enter, the X answer, Enter, the Y answer
found = robot.find_axes(lambda q: next(answers), 20, say=lambda t: None)
check(found == ("down", "left"), "axes: the answers become the saved directions")
check(np.allclose(fake.pos, 0), "axes: each motor goes back after moving")
check([l for l in fake.lines if l.startswith("$J")][:2] == ["$J=G91 X20.000 Y0.000 F3000", "$J=G91 X-20.000 Y0.000 F3000"],
      "axes: moves the X motors on their own first")
answers = iter(["", "sideways", "right", "", "r"])
try:
    robot.find_axes(lambda q: next(answers), 20, say=lambda t: None)
    check(False, "axes: two answers on the same line are refused")
except ValueError as e:
    check("left/right" in str(e), "axes: two answers on the same line are refused (and unclear ones asked again)")
check([picture_direction(t) for t in ("U", "towards the bottom", "top edge", "nope")] == ["up", "down", "up", None],
      "axes: understands r/l/u/d, words and top/bottom")

fake = FakeGrbl()
robot = Robot(Grbl(ser=fake, timeout=1), RobotConfig(axes=("down", "left")))
robot.jog(20, 0)
check(np.allclose(in_picture(fake.pos), [20, 0]), "with axes set, jog 20 0 moves right in the picture")
robot.jog(-20, 20)
check(np.allclose(in_picture(fake.pos), [0, 20]), "with axes set, jog 0 20 moves down in the picture")
robot.jog(0, -20)
fake.drawn.clear()
pts = get_design("heart").resampled()
robot.draw(pts, [[0.5] * len(x) for x in pts])
drawn = np.array([in_picture(d[1]) for d in fake.drawn if d[2] > 0])
want = np.vstack([x[1:] for x in pts])
check(np.allclose(drawn, want, atol=1e-3), "with axes set, a design lands in the picture the right way up")
fake.drawn.clear()
robot.motor_test(10, (5,), axes="x", say=lambda t: None)
check(all(d[1][1] == 0 for d in fake.drawn), "the motor test still moves the motors' own X axis")

import tempfile, os                                                          # noqa: E401,E402
path = os.path.join(tempfile.mkdtemp(), "robot_axes.json")
check(load_axes(path) is None, "axes: none saved yet")
save_axes("down", "left", path)
check(load_axes(path) == ("down", "left"), "axes: saved and loaded again")
check(axes_matrix() == ((1, 0), (0, 1)) and axes_matrix("right", "up") == ((1, 0), (0, -1)),
      "axes: the default changes nothing, and y=up is the old --flip-y")


# --- `center`: the commands one after another, as typed on the Pi. Every command reconnects,
# which restarts GRBL at 0,0, but the nozzle physically stays where it was.
import contextlib, io                                                         # noqa: E401,E402
import robot_grbl as rg                                                       # noqa: E402

tmp = tempfile.mkdtemp()
rg.POSITION_FILE = os.path.join(tmp, "robot_position.json")
rg.AXES_FILE = os.path.join(tmp, "robot_axes.json")
save_axes("down", "left", rg.AXES_FILE)
nozzle = np.array([3.0, -7.0])          # where the nozzle physically is, in motor mm
start = nozzle.copy()
real_grbl = rg.Grbl


def run(*args, reject=None):
    """Run `robot_grbl.py ARGS`; returns (printed text, exit message or None)."""
    global nozzle
    fake = FakeGrbl(reject=reject)
    fake.pos = nozzle.copy()
    rg.Grbl = lambda port, log=None: real_grbl(ser=fake, timeout=1)
    sys.argv = ["robot_grbl.py", *args]
    out, exit_msg = io.StringIO(), None
    with contextlib.redirect_stdout(out):
        try:
            rg.main()
        except SystemExit as e:
            exit_msg = str(e)
        except GrblError:
            exit_msg = "GrblError"
    nozzle = fake.pos.copy()
    run.fake = fake
    return out.getvalue(), exit_msg


_, msg = run("center")
check(msg and "center set" in msg, "center: with no centre saved, says to run `center set`")
run("center", "set")
run("jog", "20", "0")
run("jog", "0", "-15")
run("jog", "--motors", "5", "5")
check(not np.allclose(nozzle, start), "center: the nozzle was jogged away")
text, _ = run("draw", "heart")
check("from the saved centre" in text, "center: drawing away from the centre warns first")
out, _ = run("center")
check(np.allclose(nozzle, start) and "back to the centre" in out, "center: comes back to the saved centre after several jogs")
out, _ = run("center")
check("Already at the centre" in out, "center: does nothing when already there")
text, _ = run("draw", "heart")
check("Note" not in text and np.allclose(nozzle, start), "center: a drawing from the centre ends there, with no warning")
_, msg = run("draw", "heart", reject="G1")
check(msg == "GrblError", "center: a drawing stopped by an error...")
_, msg = run("center")
check(msg and "interrupted" in msg, "center: ...means the position is unknown, and center says so")
run("center", "set")
run("send", "$J=G91 X5 F600")
_, msg = run("center")
check(msg and "interrupted" in msg, "center: a move sent by hand with `send` also makes the position unknown")
run("center", "set")
run("send", "$32=1")
out, msg = run("center")
check(msg is None, "center: a setting sent with `send` doesn't")

# --- dripping instead of a continuous line: draw --drops and --pulse
heart_pts = get_design("heart").resampled()
drops = drop_points(heart_pts, 8)
gaps = np.linalg.norm(np.diff(drops, axis=0), axis=1)
check(len(drops) == 20 and gaps.max() < 8.01 and gaps.min() > 6,
      f"drops: a drop every 8 mm along the heart ({len(drops)} drops, gaps {gaps.min():.1f}-{gaps.max():.1f} mm)")
check(np.linalg.norm(drops[-1] - drops[0]) > 4, "drops: a closed shape doesn't get two drops on the same spot")
cmds = pulse_commands(heart_pts, 1.0, 4, 8)
on = np.concatenate(cmds)
check(set(on) == {0.0, 1.0} and abs(on.mean() - 1 / 3) < 0.05 and cmds[0][0] == 1.0,
      f"pulse: pump on for 4 mm out of every 12 ({on.mean():.0%} of the path), starting on")

before = nozzle.copy()
text, msg = run("--no-cap", "--flow", "1", "draw", "heart", "--drops", "8", "--drop-time", "0.4")
check(msg is None and "20 drops" in text and np.allclose(nozzle, before), "draw --drops: runs and ends where it started")
f = run.fake
pumped = [(t, p) for t, p in f.dwells if p > 0]
check(len(pumped) == 20 and all(t == 0.4 and p == 1000 for t, p in pumped),
      "draw --drops: the pump really runs (full power, 0.4 s) at each of the 20 drops")
check(all(d[2] == 0 for d in f.drawn), "draw --drops: the pump is never on while the nozzle moves")

text, msg = run("--flow", "0.75", "draw", "star")
check(msg is None and "S150" in text and {d[2] for d in run.fake.drawn if d[2]} == {150},
      "draw star: capped at 1/5 of --flow 0.75 (S150 instead of S750)")
text, msg = run("--flow", "1", "draw", "heart", "--drops", "8", "--drop-time", "0.4")
check(msg is None and all(0 < p < 1000 for t, p in run.fake.dwells if t == 0.4), "draw --drops: the cap lowers each drop too")
text, msg = run("--flow", "0.75", "--star-cap", "0.4", "draw", "star")
check({d[2] for d in run.fake.drawn if d[2]} == {300}, "--star-cap 0.4: the star pumps at 0.4 x 0.75 (S300)")

# the smiley's eyes: tiny closed loops that come out as one drop each, at the display demo's eye spots
smiley = get_design("smiley").resampled()
eyes = smiley[2:]
check(len(smiley) == 4 and all(np.linalg.norm(e.mean(0) - c) < 0.5 for e, c in zip(eyes, [(-11.3, -9.3), (11.3, -9.3)]))
      and all(np.ptp(e, axis=0).max() < 3 for e in eyes), "smiley: face, mouth and two small eyes above the mouth")
check([len(drop_points([e], 8)) for e in eyes] == [1, 1], "smiley --drops: one drop per eye")
text, msg = run("--no-cap", "--flow", "1", "draw", "smiley", "--drops", "8", "--drop-time", "0.4")
check(msg is None and "31 drops" in text, "draw smiley --drops: face, mouth and both eyes (31 drops)")

# simple shapes: one closed line each, sized to fit a 10 cm pancake
for name, reach in [("square", 32.5), ("circle", 30.0), ("triangle", 33.0)]:
    d = get_design(name)
    pts = d.resampled()
    check(len(pts) == 1 and np.allclose(pts[0][0], pts[0][-1], atol=0.5) and abs(d.reach() - reach) < 0.5
          and np.allclose(pts[0].mean(0), 0, atol=2),
          f"{name}: one closed line around the centre, reaching {d.reach():.1f} mm")
    text, msg = run("--flow", "1", "draw", name)
    check(msg is None and run.fake.drawn and any(p > 0 for *_, p in run.fake.drawn), f"draw {name}: runs with the pump on")
check(f.dwells[:4] == [(0.4, 1000), (0.5, 0), (0.4, 1000), (0.5, 0)],
      "draw --drops: after each drop the pump stops and the nozzle stays still 0.5 s (default --drop-wait)")
run("--no-cap", "--flow", "1", "draw", "heart", "--drops", "8", "--drop-time", "0.2", "--drop-wait", "1.5")
check(run.fake.dwells[:2] == [(0.2, 1000), (1.5, 0)], "draw --drops: --drop-time and --drop-wait are used")
run("--no-cap", "--flow", "1", "draw", "heart", "--drops", "8", "--drop-wait", "0")
check(all(p > 0 for t, p in run.fake.dwells[:20]), "draw --drops: --drop-wait 0 doesn't wait")
text, msg = run("--flow", "1", "draw", "spiral", "--pulse", "4,8")
f = run.fake
wet = np.mean([d[2] > 0 for d in f.drawn])
check(msg is None and abs(wet - 1 / 3) < 0.05 and np.allclose(nozzle, before),
      f"draw --pulse 4,8: the pump is on for about a third of the path ({wet:.0%}), at full power")
_, msg = run("draw", "heart", "--drops", "8", "--pulse", "4,8")
check(msg and "not both" in msg, "draw: --drops and --pulse together are refused")
_, msg = run("draw", "heart", "--pulse", "4")
check(msg and "ON,OFF" in msg, "draw: a --pulse without ON,OFF explains the format")
import ilc.vision as iv                                                      # noqa: E402
iv.DOTS_FILE = os.path.join(tmp, "calibration_dots.json")
run("center", "set")
text, msg = run("dots", "--size", "50")
f = run.fake
stops = np.array([[float(v) for v in re.findall(r"[XY](-?[\d.]+)", l)] for l in f.lines if l.startswith("G0")])
check(msg is None and np.abs(stops[:-1]).max() == 25 and "8 cm" in text,
      "dots --size 50: the dots are 25 mm from the centre each way (says it needs an 8 cm pancake)")
check(iv.load_dots_size() == 50, "dots --size 50: saved for robot_loop.py calibrate")
import builtins                                                               # noqa: E402
prompts = []


def fake_input(q=""):
    prompts.append((q, run_fake[0].power, len(run_fake[0].lines)))
    return ""


real_input, builtins.input = builtins.input, fake_input
run_fake = [None]
_make = FakeGrbl.__init__


def _track(self, *a, **k):
    _make(self, *a, **k)
    run_fake[0] = self


FakeGrbl.__init__ = _track
before = nozzle.copy()
text, msg = run("--no-cap", "--flow", "0.6", "draw", "heart", "--drops", "8", "--prime")
FakeGrbl.__init__ = _make
builtins.input = real_input
f = run.fake
check(msg is None and len(prompts) == 3, "--prime: asks for a cup, waits while pumping, then asks to take it away")
check(prompts[0][1] == 0 and prompts[1][1] == 1000 and prompts[2][1] == 0,
      "--prime: the pump runs at full power (whatever --flow) only while waiting for syrup to come out")
first_move = next(i for i, l in enumerate(f.lines) if l.startswith("G0"))
check(prompts[2][2] <= first_move, "--prime: nothing moves until the cup is taken away")
check(np.allclose(nozzle, before) and sum(p == 600 for t, p in f.dwells) == 20,
      "--prime: then draws the 20 drops at --flow as usual, and ends where it started")
before = nozzle.copy()
text, msg = run("draw", "spiral", "--fit", "100")
f = run.fake
reach = max(np.hypot(*(d[1])) for d in f.drawn)
check(msg is None and abs(reach - 40) < 0.5 and "x0.76" in text and np.allclose(nozzle, before),
      f"draw --fit 100: the spiral reaches {reach:.1f} mm, inside a 10 cm waffle, and ends where it started")
text, msg = run("--no-cap", "--flow", "1", "draw", "spiral", "--fit", "100", "--drops", "8")
check(msg is None and max(np.hypot(*(np.array([float(v) for v in re.findall(r"[XY](-?[\d.]+)", l)])))
                          for l in run.fake.lines if l.startswith("G0")) <= 40.01,
      "draw --fit 100 --drops 8: the drops fit too")
_, msg = run("draw", "spiral", "--fit", "100", "--scale", "0.5")
check(msg and "not both" in msg, "draw: --fit and --scale together are refused")
rg.Grbl = real_grbl

# --- errors
fake = FakeGrbl(reject="G1")
robot = Robot(Grbl(ser=fake, timeout=1))
try:
    robot.draw([np.array([[0, 0], [5, 0.0]])], [[0.5, 0.5]])
    check(False, "an error from GRBL stops the drawing")
except GrblError as e:
    check("error:20" in str(e), "an error from GRBL stops the drawing")


class Silent:
    def write(self, d): pass
    def readline(self): return b""
    def reset_input_buffer(self): pass


try:
    Grbl(ser=Silent(), timeout=0.2)
    check(False, "no Arduino gives a clear message")
except GrblError as e:
    check("GRBL" in str(e), "no Arduino gives a clear message")
# Per-design syrup caps: the star pumps at 1/5 of --flow, the others scaled by output vs need.
cfg = RobotConfig(flow=0.75)
check(abs(flow_cap(get_design("star"), cfg) - 0.15) < 1e-9, "the star's cap is 1/5 of --flow (0.75 -> 0.15)")
caps = {n: flow_cap(get_design(n), cfg) for n in ("heart", "spiral", "smiley", "A")}
check(all(0 < c <= 0.75 for c in caps.values()), f"every cap is above 0 and at most --flow: {caps}")
check(caps["spiral"] > 0.15 > caps["smiley"], "a smooth design gets a higher cap than the star, a cornery one lower")
spm = {n: pump_seconds_per_mm(get_design(n).resampled(), cfg) for n in ("star", "spiral", "smiley")}
check(spm["star"] > spm["spiral"] and spm["smiley"] > spm["star"], f"corners and stroke starts add pump time per mm: {spm}")
check(abs(flow_cap(get_design("star").scaled(0.6), cfg) - 0.15) < 0.01, "a smaller star keeps about the same cap")
check(flow_cap(get_design("star"), cfg, star_cap=5) == 0.75, "a cap is never above --flow")
print("\nAll robot_grbl tests passed.")
