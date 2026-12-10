#!/usr/bin/env python3
"""Drive the robot from the Pi: an Arduino Uno + CNC Shield V3 + DRV8825 drivers running GRBL 1.1.

The Pi sends G-code over USB. GRBL moves the two X motors (one on the X slot, one on the A slot
cloning X) and the Y motor, and runs the peristaltic pump with the spindle PWM output (pin D11,
the shield's Z+ endstop pin) through an L298N motor driver board. Wiring and GRBL settings: pi/ROBOT.md.

Directions: every position is in mm in the camera picture, +x to the right and +y towards the
bottom edge of the picture. Which way the motors actually move in the picture depends on how the
camera and the motors are mounted, so it's measured once with `axes` and saved in pi/robot_axes.json.

Position: there are no endstops, so wherever the nozzle is when a command starts is taken as the
pancake centre (x=0, y=0). Jog the nozzle over the centre first; every drawing command returns
there at the end, so the next command starts from the same place.

    python3 pi/robot_grbl.py check               # connect, show GRBL's settings, warn about wrong ones
    python3 pi/robot_grbl.py axes                # once: which way each motor moves in the camera picture
    python3 pi/robot_grbl.py jog 10 0            # move 10 mm right in the picture (to line up over the pancake)
    python3 pi/robot_grbl.py center set          # remember: the nozzle is over the centre now
    python3 pi/robot_grbl.py center              # go back to the remembered centre
    python3 pi/robot_grbl.py pump 3              # run the pump 3 s (fill the tube)
    python3 pi/robot_grbl.py pump                # run the pump until you press Enter; `pump off` stops it
    python3 pi/robot_grbl.py motors              # move each axis back and forth at rising speeds, pump off
    python3 pi/robot_grbl.py square 60           # a 60 mm square without syrup, to check the motion
    python3 pi/robot_grbl.py draw heart          # draw a design with the nominal settings (no camera)
    python3 pi/robot_grbl.py draw heart --drops 8   # the heart as separate drops, one every 8 mm
    python3 pi/robot_grbl.py draw spiral --pulse 4,8   # a beaded line: pump on 4 mm, off 8 mm
    python3 pi/robot_grbl.py dots                # the calibration dots, then: python3 pi/ilc/robot_loop.py calibrate
    python3 pi/robot_grbl.py pancake heart       # draw, photograph, learn (camera server must be running)

In Python, Robot.draw(points, commands) is the draw function RobotLoop.pancake() expects.
"""
import argparse
import os
import re
import sys
import time
from dataclasses import dataclass

PORT = "/dev/ttyACM0"
AXES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robot_axes.json")

# Directions in the camera picture, as (x, y) with +y towards the bottom edge of the picture.
PICTURE = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}
OPPOSITE = {"right": "left", "left": "right", "down": "up", "up": "down"}


def picture_direction(text):
    """'r', 'Right', 'towards the bottom'... -> 'right', 'left', 'up' or 'down' (None if unclear)."""
    t = text.strip().lower()
    for word, d in (("bottom", "down"), ("top", "up")):
        if word in t:
            return d
    for d in PICTURE:
        if t == d or t == d[0]:
            return d
    return None


def axes_matrix(x="right", y="down"):
    """Turns picture mm into motor mm. x and y say which way in the camera picture the nozzle moves
    when the X motors and the Y motor move +. Returns M, with (X, Y) = M @ (x, y)."""
    ex, ey = PICTURE[x], PICTURE[y]
    if ex[0] * ey[0] + ex[1] * ey[1] != 0:
        raise ValueError(f"the X motors move {x} and the Y motor moves {y} in the picture: one has to move "
                         "left/right and the other up/down. Run `axes` again and watch closely.")
    # The motor -> picture matrix has columns ex and ey. It only swaps and flips axes,
    # so its inverse is its transpose: the rows are ex and ey.
    return ((ex[0], ex[1]), (ey[0], ey[1]))


def load_axes(path=None):
    """(x, y) directions saved by `axes`, or None if it hasn't been run on this robot."""
    import json
    path = path or AXES_FILE
    if not os.path.exists(path):
        return None
    with open(path) as f:
        d = json.load(f)
    axes_matrix(d["x"], d["y"])                  # check it's usable
    return d["x"], d["y"]


POSITION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robot_position.json")


class Position:
    """Where the nozzle is, in motor mm from the centre saved with `center set`, kept in a file
    between commands. GRBL can't remember it: opening the USB port restarts the Uno, and there are
    no endstops. Jogs add to it; drawings and tests end where they started, so they leave it as it
    is, but while one runs it's marked unknown, so an interrupted one (Ctrl-C, an error) is noticed."""

    def __init__(self, path=None):
        self.path = path or POSITION_FILE
        self.saved, self.known, self.x, self.y = False, False, 0.0, 0.0
        if os.path.exists(self.path):
            import json
            with open(self.path) as f:
                d = json.load(f)
            self.saved, self.known = True, bool(d.get("known"))
            self.x, self.y = float(d.get("x", 0.0)), float(d.get("y", 0.0))

    def _write(self):
        import json
        with open(self.path, "w") as f:
            json.dump({"x": round(self.x, 4), "y": round(self.y, 4), "known": self.known,
                       "meaning": "nozzle position in motor mm from the centre saved with `robot_grbl.py center set`"},
                      f, indent=2)

    def set_centre(self):
        self.saved, self.known, self.x, self.y = True, True, 0.0, 0.0
        self._write()

    def moved(self, dx, dy):
        """A jog of dx, dy motor mm was sent."""
        if self.saved:
            self.x, self.y = self.x + dx, self.y + dy
            self._write()

    def busy(self):
        """A move that ends where it started begins; until done(), the position is unknown."""
        if self.saved:
            self.known = False
            self._write()

    def done(self):
        if self.saved:
            self.known = True
            self._write()

    def distance(self):
        return (self.x ** 2 + self.y ** 2) ** 0.5


def save_axes(x, y, path=None):
    import json
    path = path or AXES_FILE
    axes_matrix(x, y)
    with open(path, "w") as f:
        json.dump({"x": x, "y": y, "meaning": "which way the nozzle moves in the camera picture "
                   "when the X motors / the Y motor move +; set by `robot_grbl.py axes`"}, f, indent=2)


class GrblError(RuntimeError):
    pass


class Grbl:
    """A minimal GRBL connection: send a line, wait for its ok.

    GRBL answers ok as soon as a move is in its planner (not when it's finished), so sending one
    line at a time still keeps the planner full and the motion smooth.
    """

    def __init__(self, port=PORT, baud=115200, ser=None, timeout=30.0, log=None):
        if ser is None:
            import serial                       # pyserial: sudo apt install python3-serial
            ser = serial.Serial(port, baud, timeout=0.1)
            time.sleep(2.0)                     # opening the port resets the Uno; GRBL takes ~1.5 s to start
        self.ser = ser
        self.timeout = timeout
        self.log = log
        self.ser.write(b"\r\n\r\n")
        self.version = self._wait_banner()

    def _readline(self):
        line = self.ser.readline()
        return line.decode(errors="replace").strip() if line else ""

    def _wait_banner(self, wait=3.0):
        end = time.time() + wait
        version = None
        while time.time() < end:
            line = self._readline()
            if line.startswith("Grbl"):
                version = line
            elif line == "ok" and version:
                break
        self.ser.reset_input_buffer()
        if not version:
            raise GrblError("no answer from GRBL: is the Uno plugged in, and is GRBL uploaded to it?")
        return version

    def send(self, line, timeout=None):
        """Send one line; return the lines GRBL printed before its ok.
        timeout: seconds to wait for the ok (default self.timeout). A G4 dwell only answers when it ends."""
        if self.log:
            self.log(line)
        self.ser.write((line + "\n").encode())
        out, end = [], time.time() + (self.timeout if timeout is None else timeout)
        while time.time() < end:
            r = self._readline()
            if not r or r.startswith("<"):
                continue
            if r == "ok":
                return out
            if r.startswith("error"):
                raise GrblError(f"GRBL rejected {line!r}: {r}")
            if r.startswith("ALARM"):
                raise GrblError(f"GRBL alarm after {line!r}: {r}. Fix the cause, then send $X to unlock.")
            out.append(r)
        raise GrblError(f"no ok from GRBL for {line!r}")

    def status(self):
        """GRBL's state, e.g. 'Idle', 'Run', 'Alarm'."""
        self.ser.write(b"?")
        end = time.time() + 2.0
        while time.time() < end:
            r = self._readline()
            if r.startswith("<"):
                return r[1:].split("|")[0].split(":")[0]
        raise GrblError("no status from GRBL")

    def wait_idle(self, timeout=600.0, dwell=True):
        """Wait until every queued move has finished.

        dwell=False after a jog: while jogging, GRBL refuses G-code (error:9), so only poll its state.
        GRBL is already in its Jog state when it answers ok to a $J line, so it can't look Idle too early."""
        if dwell:
            self.send("G4 P0")                   # a dwell only completes once the planner is empty
        end = time.time() + timeout
        while time.time() < end:
            s = self.status()
            if s == "Idle":
                return
            if s == "Alarm":
                raise GrblError("GRBL is in alarm state; send $X to unlock")
            time.sleep(0.05)
        raise GrblError("timed out waiting for the robot to finish")

    def settings(self):
        out = {}
        for line in self.send("$$"):
            m = re.match(r"\$(\d+)=([-\d.]+)", line)
            if m:
                out[int(m.group(1))] = float(m.group(2))
        return out


def check_settings(s):
    """Warnings about GRBL settings that break drawing with this robot."""
    w = []
    if s.get(32) != 1:
        w.append("$32 must be 1 (laser mode): without it GRBL stops at every pump change and the line gets blobs. Send: $32=1")
    if s.get(1) != 255:
        w.append("$1 should be 255, so the motors stay powered between moves and can't be pushed out of place. Send: $1=255")
    if s.get(30) not in (None, 1000):
        w.append(f"$30 (max pump setting) is {s.get(30):g}; this code assumes 1000. Send: $30=1000")
    for n, axis in ((100, "X"), (101, "Y")):
        if n in s and s[n] in (250, 0):
            w.append(f"${n} ({axis} steps/mm) is still GRBL's default of 250; set it for your belts (see pi/ROBOT.md)")
    return w


@dataclass
class RobotConfig:
    speed: float = 20.0       # mm/s while drawing (control="flow")
    flow: float = 0.75        # pump setting 0..1 while drawing (control="speed")
    travel: float = 50.0      # mm/s moving between strokes, pump off
    s_max: int = 1000         # GRBL's $30
    prime_s: float = 0.15     # run the pump this long before moving at each stroke start
    axes: tuple = ("right", "down")   # which way the X motors / the Y motor move in the picture (load_axes())
    flip_y: bool = False      # old option: the Y motor moves up in the picture (same as axes y="up")
    dot_s: float = 0.6        # pump time per calibration dot
    drop_wait: float = 0.5    # after each dot or drop, stay still this long so syrup still coming out joins it


class Robot:
    def __init__(self, grbl, config=None):
        self.g = grbl
        self.c = config or RobotConfig()
        self.on_jog = None                       # called with (dx, dy) in motor mm once a jog is sent
        x, y = self.c.axes or RobotConfig.axes       # None: load_axes() found nothing saved
        self.m = axes_matrix(x, OPPOSITE[y] if self.c.flip_y else y)
        # mm, absolute, and "the nozzle is at the pancake centre now"
        for line in ("G21", "G90", "M5", "G92 X0 Y0"):
            self.g.send(line)

    def _motor(self, p, raw=False):
        """Picture mm (x right, y down) -> motor mm. raw=True: p is already motor mm."""
        x, y = float(p[0]), float(p[1])
        if not raw:
            (a, b), (c, d) = self.m
            x, y = a * x + b * y, c * x + d * y
        return x + 0.0, y + 0.0                  # + 0.0 turns -0.0 into 0.0

    def _xy(self, p, raw=False):
        x, y = self._motor(p, raw)
        return f"X{x:.3f} Y{y:.3f}"

    def _s(self, flow):
        return int(round(min(max(flow, 0.0), 1.0) * self.c.s_max))

    def _pump_on(self, s):
        """Pump on at S, also while standing still. In laser mode ($32=1) GRBL only gives M3 its power
        in G1 mode: after a G0 (or at start-up, which is G0), a plain "M3 S..." leaves the pump off.
        "G1 F..." with no position switches to G1 mode without moving. These are the same two lines
        as the pump switch in ricky_pumptest.js, which ran the pump on this robot."""
        self.g.send(f"G1 F{self.c.speed * 60:.0f}")
        self.g.send(f"M3 S{s}")

    def _travel(self, p):
        self.g.send(f"G0 {self._xy(p)}")       # G0 always runs with the pump off in laser mode

    def draw(self, points, commands, control="flow"):
        """Follow each stroke's points (mm from the pancake centre), setting the pump (control="flow",
        commands 0..1) or the speed (control="speed", commands in mm/s) at each point.
        This is the draw function for RobotLoop.pancake()."""
        for pts, cmd in zip(points, commands):
            if len(pts) < 2:
                continue
            self._travel(pts[0])
            first_f = cmd[0] if control == "flow" else self.c.flow
            self._pump_on(self._s(first_f))
            if self.c.prime_s > 0:
                self.g.send(f"G4 P{self.c.prime_s:.2f}")   # start the pump just before moving
            for i in range(1, len(pts)):
                if control == "flow":
                    f, s = self.c.speed, self._s(cmd[i - 1])
                else:
                    f, s = float(cmd[i - 1]), self._s(self.c.flow)
                self.g.send(f"G1 {self._xy(pts[i])} F{f * 60:.0f} S{s}")
            self.g.send("M5")
        self._travel((0.0, 0.0))
        self.g.wait_idle()

    def dots(self, dots_mm, flow=None, seconds=None, wait=None):
        """Single syrup dots: travel to each point, stop, pump for `seconds` (default dot_s), then
        stay still for `wait` seconds (default drop_wait) before going on. Thin syrup keeps running
        out of the nozzle for a moment after the pump stops; without the wait, that lands as a
        second drop once the nozzle has moved. Used for the camera calibration and `draw --drops`."""
        s = self._s(self.c.flow if flow is None else flow)
        t = self.c.dot_s if seconds is None else seconds
        w = self.c.drop_wait if wait is None else wait
        for p in dots_mm:
            self._travel(p)
            self._pump_on(s)
            self.g.send(f"G4 P{t:.2f}", timeout=t + self.g.timeout)
            self.g.send("M5")
            if w > 0:
                self.g.send(f"G4 P{w:.2f}", timeout=w + self.g.timeout)   # pump off, nozzle still
        self._travel((0.0, 0.0))
        self.g.wait_idle()

    def pump(self, seconds=None, flow=1.0, wait=input):
        """Run the pump for `seconds`, or with seconds=None until wait() returns (Enter).
        The pump is switched off at the end even after Ctrl-C."""
        self.g.wait_idle()                       # no moves still running
        try:
            self._pump_on(self._s(flow))
            if seconds is None:
                wait("Pump running. Press Enter to stop it ")
            else:
                self.g.send(f"G4 P{seconds:.2f}", timeout=seconds + self.g.timeout)   # ok comes when it ends
        finally:
            self.g.send("M5")
        self.g.wait_idle()

    def prime(self, wait=input, say=print):
        """Fill the tube before drawing: the pump runs at full power until you press Enter (when syrup
        comes out of the nozzle), then waits for you to take the cup away. Nothing moves."""
        say("Filling the tube. The pump will run at full power until syrup comes out of the nozzle.")
        wait("Hold a cup or a paper towel under the nozzle, then press Enter to start the pump ")
        self.pump(None, 1.0, wait=lambda q: wait("Pump running. Press Enter as soon as syrup comes out of the nozzle "))
        wait("Take the cup away and wipe the nozzle, then press Enter to start drawing ")

    def pump_off(self):
        self.g.send("M5")
        self.g.wait_idle()

    def motor_test(self, distance=20.0, speeds=(5.0, 20.0, 50.0), axes="xy", say=print, wait=None):
        """Check the stepper motors without syrup: each axis goes +distance, back, -distance, back,
        at each speed (mm/s), then both axes together along a diagonal. Ends at the centre.
        Axes here are the motors' own (X = the two X motors, Y = the Y motor), not the picture's.
        say(text) describes each move before it runs; wait(text), if given, is called before each
        step (e.g. input) so you can watch one move at a time."""
        self.g.send("M5")                        # pump off for the whole test
        d = float(distance)
        moves = []
        for axis in axes.lower():
            if axis not in "xy":
                raise ValueError(f"unknown axis {axis!r}; use x, y or xy")
            for v in speeds:
                for sign, where in ((1, "+"), (-1, "-")):
                    p = (sign * d, 0.0) if axis == "x" else (0.0, sign * d)
                    moves.append((f"{axis.upper()} {where}{d:g} mm and back at {v:g} mm/s", [p, (0.0, 0.0)], v))
        if "x" in axes.lower() and "y" in axes.lower():
            v = speeds[len(speeds) // 2]
            moves.append((f"both axes together: corner to corner, {d:g} mm from the centre each way, at {v:g} mm/s",
                          [(d, d), (-d, -d), (d, -d), (-d, d), (0.0, 0.0)], v))
        for i, (text, pts, v) in enumerate(moves, 1):
            if wait:
                wait(f"[{i}/{len(moves)}] {text}. Press Enter to run ")
            else:
                say(f"[{i}/{len(moves)}] {text}")
            for p in pts:
                self.g.send(f"G1 {self._xy(p, raw=True)} F{v * 60:.0f} S0")
            self.g.wait_idle()                   # finish this move before describing the next
        say("Done: the nozzle should be exactly where it started.")
        return len(moves)

    def jog(self, dx, dy, raw=False):
        """Move by dx, dy mm: right/down in the picture, or along the X/Y motors with raw=True."""
        x, y = self._motor((dx, dy), raw)
        self.g.send(f"$J=G91 X{x:.3f} Y{y:.3f} F{self.c.travel * 60:.0f}")
        if self.on_jog:
            self.on_jog(x, y)                    # GRBL finishes the jog even if this program stops now
        self.g.wait_idle(dwell=False)            # G4 would be refused (error:9) while the jog runs

    def find_axes(self, ask, distance=20.0, say=print):
        """Move each motor axis + and back, and ask(question) which way it went in the camera
        picture. Returns (x, y) for save_axes(). Raises ValueError if the answers can't both be right."""
        found = []
        for axis, d in (("X motors move", (distance, 0.0)), ("Y motor moves", (0.0, distance))):
            ask(f"Next: the {axis} the nozzle {distance:g} mm. Press Enter to move ")
            self.jog(*d, raw=True)
            while True:
                answer = picture_direction(ask("Which way did the nozzle move in the camera picture? "
                                               "right, left, up (towards the top edge) or down (towards the bottom edge): "))
                if answer:
                    break
                say("Please type right, left, up or down (or r, l, u, d).")
            self.jog(-d[0], -d[1], raw=True)       # back to where it started
            found.append(answer)
        axes_matrix(*found)
        return tuple(found)


def _arc_lengths(pts):
    import numpy as np
    pts = np.asarray(pts, float)
    return np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])


def drop_points(strokes, spacing):
    """A point every `spacing` mm along each stroke, for a design made of separate drops.
    On a closed shape (it ends where it starts) the last drop is left out if it would land on the first."""
    import numpy as np
    out = []
    for pts in strokes:
        pts = np.asarray(pts, float)
        if len(pts) < 2:
            continue
        s = _arc_lengths(pts)
        at = np.arange(0.0, s[-1] + 1e-9, spacing)
        drops = np.stack([np.interp(at, s, pts[:, 0]), np.interp(at, s, pts[:, 1])], axis=1)
        if np.linalg.norm(pts[-1] - pts[0]) < spacing / 2 and len(drops) > 1 \
                and np.linalg.norm(drops[-1] - drops[0]) < spacing / 2:
            drops = drops[:-1]
        out.extend(drops)
    return np.array(out)


def pulse_commands(strokes, flow, on_mm, off_mm):
    """Pump commands that switch the pump on for on_mm of path, then off for off_mm, and so on.
    The segment leaving point i uses command i, so a point gets `flow` if the path there is in an
    'on' stretch. Every stroke starts with an 'on' stretch."""
    import numpy as np
    period = on_mm + off_mm
    return [np.where(np.mod(_arc_lengths(pts) + 1e-9, period) < on_mm, float(flow), 0.0) for pts in strokes]


def pump_seconds_per_mm(strokes, config=None, accel=300.0, junction=0.01):
    """How much syrup a design gets for each mm of line it needs: the seconds the pump runs per mm
    of path, drawing at config.speed. It counts the prime at each stroke start and the time GRBL
    spends slowing down for corners (the pump keeps running at full setting there, so corners get
    extra syrup). accel is $120 (mm/s^2), junction is $11 (mm). See ROBOT.md."""
    import math
    import numpy as np
    c = config or RobotConfig()
    v, length, t = float(c.speed), 0.0, 0.0
    for pts in strokes:
        pts = np.asarray(pts, float)
        if len(pts) < 2:
            continue
        seg = np.diff(pts, axis=0)
        lens = np.hypot(seg[:, 0], seg[:, 1])
        seg, lens = seg[lens > 1e-9], lens[lens > 1e-9]
        length += float(lens.sum())
        t += float(lens.sum()) / v + c.prime_s
        u = seg / lens[:, None]
        for i in range(len(u) - 1):
            turn = math.acos(min(1.0, max(-1.0, float(u[i] @ u[i + 1]))))
            if turn < 1e-3:
                continue
            h = math.sin((math.pi - turn) / 2)           # GRBL's junction speed formula
            vj = v if h >= 1 else min(v, math.sqrt(accel * junction * h / (1 - h)))
            t += (v - vj) ** 2 / (accel * v)             # time lost braking into the corner and back
    return t / length if length else 0.0


STAR_CAP = 0.2     # the star gets 1/5 of the pump setting; other designs are scaled from it


def flow_cap(design, config=None, star_cap=STAR_CAP):
    """The highest pump setting (0..1) for this design: star_cap times the --flow setting for the
    star, and for other designs scaled by how much syrup they get per mm of line they need,
    compared with the star (pump_seconds_per_mm). A design with more corners or strokes than the
    star gets a lower cap, a smoother one a higher cap. Never above the --flow setting."""
    from ilc import get_design
    c = config or RobotConfig()
    star = pump_seconds_per_mm(get_design("star").resampled(), c)
    this = pump_seconds_per_mm(design.resampled(), c)
    if this <= 0:
        return c.flow
    return min(c.flow, star_cap * c.flow * star / this)


def sized_design(name, fit=None, scale=None, say=print):
    """A design by name or file, scaled with --fit (pancake diameter, mm) or --scale (factor)."""
    from ilc import get_design
    design = get_design(name)
    if fit and scale:
        sys.exit("use --fit or --scale, not both")
    before = design.reach()
    if fit:
        design = design.fit(fit)
    elif scale:
        design = design.scaled(scale)
    if fit or scale:
        say(f"{name}: scaled x{design.reach() / before:.2f}, now reaches {design.reach():.0f} mm from the centre "
            f"(fits a pancake {2 * design.reach() / 0.8:.0f} mm across or more)")
    return design


def square(size):
    import numpy as np
    h = size / 2
    return np.array([[-h, -h], [h, -h], [h, h], [-h, h], [-h, -h]], float)


def capped_flow(design, robot, a, say=print):
    """--flow lowered to this design's cap (flow_cap), unless --no-cap. Also sets robot.c.flow."""
    if a.no_cap:
        return a.flow
    cap = flow_cap(design, robot.c, a.star_cap)
    say(f"Syrup cap for {design.name}: pump at {cap:.0%} (S{robot._s(cap)}) instead of {a.flow:.0%} "
        f"({cap / a.flow:.2f}x; the star is {a.star_cap:g}x). --no-cap turns this off.")
    if robot._s(cap) < 100:
        say("! The pump may not turn at this low a setting. If no syrup comes out, raise --star-cap "
            "or use --flow 1 with --pulse instead.")
    robot.c.flow = cap
    return cap


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", default=PORT)
    p.add_argument("--speed", type=float, default=RobotConfig.speed, help="drawing speed, mm/s")
    p.add_argument("--flow", type=float, default=RobotConfig.flow, help="pump setting 0..1")
    p.add_argument("--star-cap", type=float, default=STAR_CAP, metavar="F",
                   help=f"draw, pancake: the star pumps at F times --flow (default {STAR_CAP:g}); other designs "
                        "get a cap scaled from it by how much syrup they need")
    p.add_argument("--no-cap", action="store_true", help="draw, pancake: pump at the full --flow, no per-design cap")
    p.add_argument("--flip-y", action="store_true", help="old option: flip the picture's y (better: run `axes`)")
    p.add_argument("-v", "--verbose", action="store_true", help="print every G-code line")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="connect and check GRBL's settings")
    s = sub.add_parser("axes", help="once: find which way each motor moves in the camera picture, and save it")
    s.add_argument("--distance", type=float, default=20.0, help="mm to move each motor (default 20)")
    s.add_argument("--x", choices=list(PICTURE), help="skip the questions: which way the X motors move in the picture")
    s.add_argument("--y", choices=list(PICTURE), help="... and the Y motor")
    s = sub.add_parser("send", help="send G-code or a $ setting, e.g. '$100=160'")
    s.add_argument("line", nargs="+")
    s = sub.add_parser("jog", help="move by DX DY mm: +DX right, +DY down in the camera picture")
    s.add_argument("dx", type=float)
    s.add_argument("dy", type=float)
    s.add_argument("--motors", action="store_true", help="DX along the X motors, DY along the Y motor, ignoring `axes`")
    s = sub.add_parser("center", help="'center set' remembers the nozzle's position as the centre; 'center' goes back to it")
    s.add_argument("action", nargs="?", choices=["go", "set"], default="go")
    s = sub.add_parser("pump", help="run the pump for SECONDS; with no SECONDS until you press Enter; 'pump off' stops it")
    s.add_argument("seconds", nargs="?", help="seconds, or 'off'")
    s = sub.add_parser("motors", help="test the stepper motors: each axis back and forth at rising speeds, pump off")
    s.add_argument("distance", type=float, nargs="?", default=20.0, help="mm each way from the centre (default 20)")
    s.add_argument("--axes", default="xy", choices=["x", "y", "xy"], help="which axes to test (default both)")
    s.add_argument("--speeds", default="5,20,50", help="mm/s, comma-separated (default 5,20,50)")
    s.add_argument("--step", action="store_true", help="wait for Enter before each move")
    s = sub.add_parser("square", help="a square of SIZE mm around the centre")
    s.add_argument("size", type=float, nargs="?", default=60.0)
    s.add_argument("--syrup", action="store_true", help="with the pump on")
    s = sub.add_parser("draw", help="draw a design with the nominal settings, no camera")
    s.add_argument("design", help="heart, star, spiral, smiley, A, square, circle, triangle, or a design JSON file")
    s.add_argument("--prime", action="store_true",
                   help="first fill the tube: run the pump (full power) until you press Enter, then draw")
    s.add_argument("--fit", type=float, metavar="MM",
                   help="scale the design to fit a pancake MM across (it reaches 80%% of the way to the edge)")
    s.add_argument("--scale", type=float, metavar="F", help="scale the design F times (e.g. 0.75); line width stays the same")
    s.add_argument("--drops", type=float, metavar="MM",
                   help="no line: stop every MM mm along the design and pump one drop (no moving stream, so no splashing)")
    s.add_argument("--drop-time", type=float, default=0.5, metavar="S", help="seconds of pumping per drop (default 0.5)")
    s.add_argument("--drop-wait", type=float, default=RobotConfig.drop_wait, metavar="S",
                   help="seconds to stay still after each drop, so syrup still dripping joins it "
                        f"instead of landing as a second drop (default {RobotConfig.drop_wait:g})")
    s.add_argument("--pulse", metavar="ON,OFF",
                   help="keep moving, but pump only for ON mm of path out of every ON+OFF mm, e.g. 4,8: a beaded line, less syrup")
    s = sub.add_parser("dots", help="draw the camera calibration dots")
    s.add_argument("--size", type=float, default=80.0, metavar="MM",
                   help="side of the dots' square (default 80). The pancake needs to be about 1.6x this across: "
                        "50 for a 10 cm pancake")
    s.add_argument("--prime", action="store_true",
                   help="first fill the tube: run the pump (full power) until you press Enter, then draw")
    s = sub.add_parser("pancake", help="draw, photograph and learn (ILC); needs the camera server and calibration")
    s.add_argument("design", help="heart, star, spiral, smiley, A, square, circle, triangle, or a design JSON file")
    s.add_argument("--control", choices=["flow", "speed"], default="flow")
    s.add_argument("--no-learn", action="store_true")
    s.add_argument("--fit", type=float, metavar="MM",
                   help="scale the design to fit a pancake MM across (it reaches 80%% of the way to the edge)")
    s.add_argument("--scale", type=float, metavar="F", help="scale the design F times (e.g. 0.75); line width stays the same")
    s.add_argument("--prime", action="store_true",
                   help="first fill the tube: run the pump (full power) until you press Enter, then draw")
    s.add_argument("--server", default="http://localhost:8000")
    a = p.parse_args()

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    g = Grbl(a.port, log=(lambda l: print(">", l)) if a.verbose else None)
    print(g.version)
    if a.cmd == "check":
        s = g.settings()
        print("  ".join(f"${k}={v:g}" for k, v in sorted(s.items())))
        warnings = check_settings(s)
        print("\n".join("! " + w for w in warnings) if warnings else "Settings look right.")
        print("State:", g.status())
        return
    pos = Position()
    if a.cmd == "send":
        line = " ".join(a.line)
        moves = bool(re.match(r"\s*(\$J|G0|G1|G2|G3|G28|G30)", line.upper())) and bool(re.search(r"[XY]", line.upper()))
        if moves:
            pos.busy()                           # a move we can't follow: the saved position is lost
        for out in g.send(line):
            print(out)
        return
    if a.cmd == "axes":
        robot = Robot(g)
        robot.on_jog = pos.moved
        if a.x or a.y:
            if not (a.x and a.y):
                sys.exit("give both --x and --y, or neither to be asked")
            x, y = a.x, a.y
        else:
            print("Open the camera's live view and watch the nozzle. Directions are as you see them on the screen.")
            try:
                x, y = robot.find_axes(input, a.distance)
            except ValueError as e:
                sys.exit(str(e))
        axes_matrix(x, y)
        save_axes(x, y)
        print(f"Saved in {AXES_FILE}: the X motors move {x} and the Y motor moves {y} in the picture.")
        print("From now on `jog 20 0` moves the nozzle right in the picture and `jog 0 20` moves it down.")
        print("If you move the camera, change $3 or rewire a motor, run `axes` again, then redo the camera calibration.")
        return
    axes = load_axes()
    if axes is None:
        print("Note: the motor directions aren't set up yet, so the drawings may come out turned or mirrored "
              "in the picture. Run `python3 pi/robot_grbl.py axes` once.")
    robot = Robot(g, RobotConfig(speed=a.speed, flow=a.flow, flip_y=a.flip_y, axes=axes or RobotConfig.axes))
    robot.on_jog = pos.moved
    if a.cmd in ("square", "draw", "dots", "pancake"):
        if pos.saved and not pos.known:
            print("Note: an earlier move was interrupted, so the saved centre may be off. "
                  "Check where the nozzle is; `center set` once it's over the centre again.")
        elif pos.saved and pos.distance() > 0.5:
            print(f"Note: the nozzle is {pos.distance():.1f} mm from the saved centre, and this draws around "
                  "where it is now. Run `python3 pi/robot_grbl.py center` first to draw at the centre.")
    if getattr(a, "prime", False):
        robot.prime(wait=input)                  # before anything moves, so the position stays known
    if a.cmd in ("motors", "square", "draw", "dots", "pancake"):
        pos.busy()                               # these end where they started; until then, unknown
    if a.cmd == "center":
        if a.action == "set":
            pos.set_centre()
            print(f"Centre saved. `python3 pi/robot_grbl.py center` comes back here. ({pos.path})")
        elif not pos.saved:
            sys.exit("No centre saved yet. Jog the nozzle over the centre, then run `python3 pi/robot_grbl.py center set`.")
        elif not pos.known:
            sys.exit("A move was interrupted (Ctrl-C, an error or a G-code move sent by hand), so I don't know where "
                     "the nozzle is. Jog it over the centre by eye, then run `python3 pi/robot_grbl.py center set`.")
        elif pos.distance() < 0.01:
            print("Already at the centre.")
        else:
            print(f"Moving {pos.distance():.1f} mm back to the centre.")
            robot.jog(-pos.x, -pos.y, raw=True)
    elif a.cmd == "jog":
        robot.jog(a.dx, a.dy, raw=a.motors)
    elif a.cmd == "pump":
        if a.seconds == "off":
            robot.pump_off()
        else:
            try:
                seconds = None if a.seconds is None else float(a.seconds)
            except ValueError:
                sys.exit(f"pump: give a number of seconds, 'off', or nothing (not {a.seconds!r})")
            print(f"Pump at {a.flow:.0%} (S{robot._s(a.flow)})" + (f" for {seconds:g} s" if seconds is not None else ""))
            robot.pump(seconds, a.flow)
    elif a.cmd == "motors":
        speeds = [float(v) for v in a.speeds.split(",") if v.strip()]
        robot.motor_test(a.distance, speeds, a.axes, wait=input if a.step else None)
    elif a.cmd == "square":
        if not a.syrup:
            robot.c.flow, robot.c.prime_s = 0.0, 0.0
        robot.draw([square(a.size)], [[a.speed] * 5], control="speed")
    elif a.cmd == "draw":
        design = sized_design(a.design, a.fit, a.scale)
        a.flow = capped_flow(design, robot, a)
        pts = design.resampled()
        if a.drops and a.pulse:
            sys.exit("draw: use --drops or --pulse, not both")
        if a.drops:
            drops = drop_points(pts, a.drops)
            print(f"{len(drops)} drops, {a.drops:g} mm apart, {a.drop_time:g} s each at {a.flow:.0%}, "
                  f"then {a.drop_wait:g} s still")
            robot.dots(drops, a.flow, a.drop_time, a.drop_wait)
        elif a.pulse:
            try:
                on, off = (float(v) for v in a.pulse.split(","))
                assert on > 0 and off >= 0
            except (ValueError, AssertionError):
                sys.exit("draw: --pulse needs ON,OFF in mm, e.g. --pulse 4,8")
            print(f"Pump on for {on:g} mm, off for {off:g} mm, at {a.flow:.0%}")
            robot.draw(pts, pulse_commands(pts, a.flow, on, off), control="flow")
        else:
            robot.draw(pts, [[a.flow] * len(x) for x in pts], control="flow")
    elif a.cmd == "dots":
        from ilc import calibration_dots, save_dots_size
        print(f"Calibration dots on a {a.size:g} mm square: needs a pancake at least {1.6 * a.size / 10:.0f} cm across, "
              "centred under the nozzle")
        robot.dots(calibration_dots(a.size))
        save_dots_size(a.size)                   # so `robot_loop.py calibrate` looks for this size
    elif a.cmd == "pancake":
        from ilc import ILCSettings
        from ilc.robot_loop import RobotLoop
        design = sized_design(a.design, a.fit, a.scale)
        a.flow = capped_flow(design, robot, a)
        nominal = a.flow if a.control == "flow" else a.speed
        # the ILC may lower the pump but never raise it past the cap
        lo, hi = (min(0.05, a.flow), a.flow) if a.control == "flow" else (0.4 * a.speed, 2.0 * a.speed)
        loop = RobotLoop(ILCSettings(control=a.control, nominal=nominal, lo=lo, hi=hi), server=a.server)
        report = loop.pancake(design,
                              lambda pts, cmd: robot.draw(pts, cmd, control=a.control),
                              learn=not a.no_learn)
        print(report["stats"])
    if a.cmd in ("motors", "square", "draw", "dots", "pancake"):
        pos.done()                               # finished normally, back where it started
    print("Done.")


if __name__ == "__main__":
    main()
