#!/usr/bin/env python3
"""Drive the robot from the Pi: an Arduino Uno + CNC Shield V3 + DRV8825 drivers running GRBL 1.1.

The Pi sends G-code over USB. GRBL moves the two X motors (one on the X slot, one on the A slot
cloning X) and the Y motor, and runs the peristaltic pump with the spindle PWM output (pin D11,
the shield's Z+ endstop pin) through an L298N motor driver board. Wiring and GRBL settings: pi/ROBOT.md.

Position: there are no endstops, so wherever the nozzle is when a command starts is taken as the
pancake centre (x=0, y=0). Jog the nozzle over the centre first; every drawing command returns
there at the end, so the next command starts from the same place.

    python3 pi/robot_grbl.py check               # connect, show GRBL's settings, warn about wrong ones
    python3 pi/robot_grbl.py jog 10 0            # move 10 mm in +x (to line up over the pancake centre)
    python3 pi/robot_grbl.py pump 3              # run the pump 3 s (fill the tube)
    python3 pi/robot_grbl.py motors              # move each axis back and forth at rising speeds, pump off
    python3 pi/robot_grbl.py square 60           # a 60 mm square without syrup, to check the motion
    python3 pi/robot_grbl.py draw heart          # draw a design with the nominal settings (no camera)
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
        """Wait for GRBL's "Grbl 1.1x" line. Most Unos restart when the port opens and print it; some
        clones don't restart, so if it doesn't come, a soft reset (Ctrl-X) makes GRBL print it again."""
        heard = []
        version = self._read_banner(wait, heard)
        if not version:
            self.ser.write(b"\x18")               # GRBL soft reset: prints the banner again
            version = self._read_banner(wait, heard)
        self.ser.reset_input_buffer()
        if not version:
            said = " | ".join(heard[:5]) if heard else "nothing at all"
            raise GrblError("no answer from GRBL: is the Uno plugged in, and is GRBL uploaded to it? "
                            f"The Uno said: {said}")
        return version

    def _read_banner(self, wait, heard):
        end, version = time.time() + wait, None
        while time.time() < end:
            line = self._readline()
            if line:
                heard.append(line)
            if line.startswith("Grbl"):
                version = line
                end = min(end, time.time() + 0.5)  # collect the oks that follow, then stop
            elif line == "ok" and version:
                break
        return version

    def send(self, line):
        """Send one line; return the lines GRBL printed before its ok."""
        if self.log:
            self.log(line)
        self.ser.write((line + "\n").encode())
        out, end = [], time.time() + self.timeout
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

    def wait_idle(self, timeout=600.0):
        """Wait until every queued move has finished."""
        self.send("G4 P0")                       # a dwell only completes once the planner is empty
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
    for n, axis in ((110, "X"), (111, "Y")):
        if n in s and s[n] < 3000:
            w.append(f"${n} ({axis} top speed) is {s[n]:g} mm/min ({s[n] / 60:.0f} mm/s): too slow for travel moves "
                     f"and the motor test. Send: ${n}=3000")
    for n, axis in ((120, "X"), (121, "Y")):
        if n in s and s[n] < 100:
            w.append(f"${n} ({axis} acceleration) is {s[n]:g} mm/s², so slow that corners and short strokes crawl. "
                     f"Send: ${n}=300")
    return w


@dataclass
class RobotConfig:
    speed: float = 20.0       # mm/s while drawing (control="flow")
    flow: float = 0.75        # pump setting 0..1 while drawing (control="speed")
    travel: float = 50.0      # mm/s moving between strokes, pump off
    s_max: int = 1000         # GRBL's $30
    prime_s: float = 0.15     # run the pump this long before moving at each stroke start
    flip_y: bool = False      # if the robot's +y is the camera image's up
    dot_s: float = 0.6        # pump time per calibration dot


class Robot:
    def __init__(self, grbl, config=None):
        self.g = grbl
        self.c = config or RobotConfig()
        # mm, absolute, and "the nozzle is at the pancake centre now"
        for line in ("G21", "G90", "M5", "G92 X0 Y0"):
            self.g.send(line)

    def _xy(self, p):
        x, y = float(p[0]), float(p[1])
        return f"X{x:.3f} Y{(-y if self.c.flip_y else y):.3f}"

    def _s(self, flow):
        return int(round(min(max(flow, 0.0), 1.0) * self.c.s_max))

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
            self.g.send(f"M3 S{self._s(first_f)}")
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

    def dots(self, dots_mm, flow=None):
        """Single syrup dots, for the camera calibration."""
        s = self._s(self.c.flow if flow is None else flow)
        for p in dots_mm:
            self._travel(p)
            self.g.send(f"M3 S{s}")
            self.g.send(f"G4 P{self.c.dot_s:.2f}")
            self.g.send("M5")
        self._travel((0.0, 0.0))
        self.g.wait_idle()

    def pump(self, seconds, flow=1.0):
        self.g.send(f"M3 S{self._s(flow)}")
        self.g.send(f"G4 P{seconds:.2f}")
        self.g.send("M5")
        self.g.wait_idle()

    def motor_test(self, distance=20.0, speeds=(5.0, 20.0, 50.0), axes="xy", say=print, wait=None):
        """Check the stepper motors without syrup: each axis goes +distance, back, -distance, back,
        at each speed (mm/s), then both axes together along a diagonal. Ends at the centre.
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
                self.g.send(f"G1 {self._xy(p)} F{v * 60:.0f} S0")
            self.g.wait_idle()                   # finish this move before describing the next
        say("Done: the nozzle should be exactly where it started.")
        return len(moves)

    def jog(self, dx, dy):
        self.g.send(f"$J=G91 X{dx:.3f} Y{(-dy if self.c.flip_y else dy):.3f} F{self.c.travel * 60:.0f}")
        self.g.wait_idle()


def square(size):
    import numpy as np
    h = size / 2
    return np.array([[-h, -h], [h, -h], [h, h], [-h, h], [-h, -h]], float)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", default=PORT)
    p.add_argument("--speed", type=float, default=RobotConfig.speed, help="drawing speed, mm/s")
    p.add_argument("--flow", type=float, default=RobotConfig.flow, help="pump setting 0..1")
    p.add_argument("--flip-y", action="store_true", help="the robot's +y is the camera image's up")
    p.add_argument("-v", "--verbose", action="store_true", help="print every G-code line")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="connect and check GRBL's settings")
    s = sub.add_parser("send", help="send G-code or a $ setting, e.g. '$100=160'")
    s.add_argument("line", nargs="+")
    s = sub.add_parser("jog", help="move by DX DY mm")
    s.add_argument("dx", type=float)
    s.add_argument("dy", type=float)
    s = sub.add_parser("pump", help="run the pump for SECONDS")
    s.add_argument("seconds", type=float)
    s = sub.add_parser("motors", help="test the stepper motors: each axis back and forth at rising speeds, pump off")
    s.add_argument("distance", type=float, nargs="?", default=20.0, help="mm each way from the centre (default 20)")
    s.add_argument("--axes", default="xy", choices=["x", "y", "xy"], help="which axes to test (default both)")
    s.add_argument("--speeds", default="5,20,50", help="mm/s, comma-separated (default 5,20,50)")
    s.add_argument("--step", action="store_true", help="wait for Enter before each move")
    s = sub.add_parser("square", help="a square of SIZE mm around the centre")
    s.add_argument("size", type=float, nargs="?", default=60.0)
    s.add_argument("--syrup", action="store_true", help="with the pump on")
    s = sub.add_parser("draw", help="draw a design with the nominal settings, no camera")
    s.add_argument("design")
    sub.add_parser("dots", help="draw the camera calibration dots")
    s = sub.add_parser("pancake", help="draw, photograph and learn (ILC); needs the camera server and calibration")
    s.add_argument("design")
    s.add_argument("--control", choices=["flow", "speed"], default="flow")
    s.add_argument("--no-learn", action="store_true")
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
    if a.cmd == "send":
        for line in g.send(" ".join(a.line)):
            print(line)
        return
    robot = Robot(g, RobotConfig(speed=a.speed, flow=a.flow, flip_y=a.flip_y))
    if a.cmd == "jog":
        robot.jog(a.dx, a.dy)
    elif a.cmd == "pump":
        robot.pump(a.seconds, a.flow)
    elif a.cmd == "motors":
        speeds = [float(v) for v in a.speeds.split(",") if v.strip()]
        robot.motor_test(a.distance, speeds, a.axes, wait=input if a.step else None)
    elif a.cmd == "square":
        if not a.syrup:
            robot.c.flow, robot.c.prime_s = 0.0, 0.0
        robot.draw([square(a.size)], [[a.speed] * 5], control="speed")
    elif a.cmd == "draw":
        from ilc import get_design
        pts = get_design(a.design).resampled()
        robot.draw(pts, [[a.flow] * len(x) for x in pts], control="flow")
    elif a.cmd == "dots":
        from ilc import CALIBRATION_DOTS
        robot.dots(CALIBRATION_DOTS)
    elif a.cmd == "pancake":
        from ilc import ILCSettings
        from ilc.robot_loop import RobotLoop
        nominal = a.flow if a.control == "flow" else a.speed
        lo, hi = (0.05, 1.0) if a.control == "flow" else (0.4 * a.speed, 2.0 * a.speed)
        loop = RobotLoop(ILCSettings(control=a.control, nominal=nominal, lo=lo, hi=hi), server=a.server)
        report = loop.pancake(a.design, lambda pts, cmd: robot.draw(pts, cmd, control=a.control),
                              learn=not a.no_learn)
        print(report["stats"])
    print("Done.")


if __name__ == "__main__":
    main()
