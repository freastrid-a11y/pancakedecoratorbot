#!/usr/bin/env python3
"""Bench tests for an Uno running stock GRBL 1.1, three steppers, and a DC pump.

X1 uses X; X2 uses A with the shield's STEP and DIR jumpers cloning X; Y uses Y.
The two-wire pump needs a separate DC power driver, controlled by Uno D11 PWM.
Read START_HERE_X2.md before applying motor power. This program does not home,
identify your shield, set a DRV8825 current limit, or measure actual position.
Software cannot correct a mixed-coil motor cable on a STEP/DIR driver.
"""
import argparse
from datetime import datetime
import math
from pathlib import Path
import re
import sys
import time


class GrblError(RuntimeError):
    pass


class Logger:
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = path.open("a", encoding="utf-8")
        self.path = path

    def __call__(self, message):
        line = f"{datetime.now().isoformat(timespec='milliseconds')} {message}"
        self.file.write(line + "\n")
        self.file.flush()
        print(message, flush=True)

    def close(self):
        self.file.close()


class Grbl:
    def __init__(self, port=None, *, ser=None, log=print, timeout=10.0):
        self.log = log
        self.timeout = timeout
        if ser is None:
            try:
                import serial
            except ImportError as e:
                raise GrblError("Install dependencies: python -m pip install -r requirements-hardware.txt") from e
            ser = serial.Serial(port, 115200, timeout=0.1, write_timeout=1)
            # A standard Uno resets when the USB port opens. Keep motor/pump startup off.
            time.sleep(2)
        self.ser = ser
        try:
            # Read the Uno's reset banner directly. Sending empty lines here could
            # leave late 'ok' replies that would be mistaken for the next command's ack.
            deadline = time.monotonic() + 4
            while time.monotonic() < deadline:
                line = self._readline()
                if line.startswith("Grbl 1.1"):
                    self.version = line
                    self.log("FIRMWARE " + line)
                    break
            else:
                raise GrblError("No GRBL 1.1 banner. Check the port, firmware, and closed Serial Monitor.")
            self.ser.reset_input_buffer()
        except BaseException:
            self.close()
            raise

    def _readline(self):
        data = self.ser.readline()
        text = data.decode(errors="replace").strip() if data else ""
        if text:
            self.log("< " + text)
        return text

    def send(self, line, timeout=None):
        if not line.strip() or "\n" in line or "\r" in line:
            raise ValueError("Send exactly one nonempty GRBL line at a time.")
        self.log("> " + line)
        self.ser.write((line + "\n").encode("ascii"))
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        reply = []
        while time.monotonic() < deadline:
            r = self._readline()
            if not r:
                continue
            if r == "ok":
                return reply
            if r.startswith(("error:", "ALARM:")):
                raise GrblError(f"{line!r}: {r}")
            if r.startswith("Grbl"):
                raise GrblError("Controller reset unexpectedly; position is no longer trusted.")
            reply.append(r)
        raise GrblError(f"Timed out waiting for acknowledgement of {line!r}.")

    def settings(self):
        values = {}
        for line in self.send("$$"):
            match = re.fullmatch(r"\$(\d+)=([-+\d.eE]+)", line)
            if match:
                values[int(match[1])] = float(match[2])
        return values

    def status(self):
        self.ser.write(b"?")
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            line = self._readline()
            if line.startswith("<"):
                return line[1:].split("|")[0].split(":")[0]
            if line.startswith(("ALARM:", "error:")):
                raise GrblError(line)
            if line.startswith("Grbl"):
                raise GrblError("Controller reset unexpectedly; re-establish the physical reference.")
        raise GrblError("No status report from GRBL.")

    def wait_idle(self, timeout=180):
        # GRBL's normal 'ok' means accepted, not finished. Dwell is a planner barrier.
        self.send("G4 P0", timeout=timeout)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.status()
            if state == "Idle":
                return
            if state not in ("Run", "Jog"):
                raise GrblError(f"Expected completed motion; controller reports {state}.")
            time.sleep(0.05)
        raise GrblError("Timed out waiting for motion to finish.")

    def abort(self):
        # Realtime feed hold followed by soft reset: cancel queued work and stop PWM.
        # Best effort over USB; use the physical power switch for an emergency.
        self.log("ABORT: sending feed hold and soft reset; re-reference before further motion.")
        try:
            self.ser.write(b"!\x18")
            self.ser.flush()
        except Exception as e:
            self.log(f"ABORT could not be delivered: {e}. Switch off motor/pump power.")

    def close(self):
        self.ser.close()


class DryRunGrbl:
    """Print commands without opening USB. This is a command preview, not a physics model."""
    version = "DRY RUN - no USB connection or hardware operation"

    def __init__(self, log=print):
        self.log = log
        self._settings = {1: 25, 30: 1000, 31: 0, 32: 1, 100: 160, 101: 160,
                          110: 300, 111: 300, 120: 2.5, 121: 2.5}

    def send(self, line, timeout=None):
        self.log("> " + line)
        match = re.fullmatch(r"\$(\d+)=([-+\d.eE]+)", line)
        if match:
            self._settings[int(match[1])] = float(match[2])
        return []

    def settings(self):
        self.log("DRY RUN uses illustrative settings; these do not describe your machine.")
        return dict(self._settings)

    def status(self):
        return "Idle"

    def wait_idle(self, timeout=180):
        self.send("G4 P0")

    def abort(self):
        self.log("DRY RUN abort")

    def close(self):
        pass


def finite(value, low, high, name, *, include_low=False):
    value = float(value)
    if not math.isfinite(value) or value > high or (value < low if include_low else value <= low):
        interval = "[" if include_low else "("
        raise ValueError(f"{name} must be finite and in {interval}{low}, {high}].")
    return value


BENCH_SETTINGS = {1: 25, 110: 300, 111: 300, 120: 2.5, 121: 2.5}


def configure_bench(grbl, steps_per_mm=None):
    """Set low bench motion limits; preserve directions, limits and PWM settings.

    Motor/pump battery power must already be disconnected. VREF is a separate
    physical measurement. No position/origin changes or movement are sent here.
    """
    if grbl.status() != "Idle":
        raise GrblError("Configure only from Idle. Diagnose alarms; do not auto-unlock.")
    before = grbl.settings()
    desired = dict(BENCH_SETTINGS)
    if steps_per_mm is not None:
        value = finite(steps_per_mm, 0, 100000, "steps/mm")
        desired.update({100: value, 101: value})
    for key in sorted(desired):
        grbl.log(f"SETTING ${key}: {before.get(key, 'not reported')} -> {desired[key]:g}")
        grbl.send(f"${key}={desired[key]:g}")
    after = grbl.settings()
    for key, value in desired.items():
        actual = after.get(key)
        if actual is None or not math.isclose(actual, value, rel_tol=1e-6, abs_tol=1e-6):
            raise GrblError(f"Readback mismatch for ${key}: expected {value:g}, got {actual}. "
                            "Some settings may already be saved. Keep battery power off and investigate.")
    grbl.log("Bench settings saved and read back. This does not verify wiring, VREF or actual motion.")
    return after


class Robot:
    def __init__(self, grbl, settings):
        self.g = grbl
        self.settings = settings
        for key in (100, 101):
            if key not in settings or not math.isfinite(settings[key]) or settings[key] <= 0:
                raise GrblError(f"Missing/invalid ${key} steps/mm; configure the machine first.")
        if self.g.status() != "Idle":
            raise GrblError("Controller is not Idle. Resolve its state; this kit never auto-unlocks alarms.")
        # Local test frame: origin = nozzle location now; units mm, absolute endpoints.
        for line in ("G21", "G90", "G94", "M5", "G92 X0 Y0"):
            self.g.send(line)

    def pump_scale(self):
        if self.settings.get(31) != 0:
            raise GrblError("Pump tests require $31=0. Set it explicitly with pump power disconnected.")
        maximum = self.settings.get(30, 0)
        if not math.isfinite(maximum) or maximum <= 0:
            raise GrblError("Pump tests require a positive $30 PWM scale, normally 1000.")
        if self.settings.get(32) not in (0, 1):
            raise GrblError("Read/verify $32 before a pump test.")
        return maximum

    def move(self, x, y, speed):
        self.g.send(f"G1 X{x:.3f} Y{y:.3f} F{speed * 60:.3f} S0")

    def motors(self, distance, speeds, axes="xy", cycles=1, wait=None):
        self.g.send("M5")
        for cycle in range(1, cycles + 1):
            for axis in axes:
                for speed in speeds:
                    for sign in (1, -1):
                        message = f"Cycle {cycle}: {axis.upper()} {sign * distance:+g} mm and back at {speed:g} mm/s"
                        if wait:
                            wait(message + ". Press Enter to run, Ctrl+C to cancel: ")
                        else:
                            self.g.log(message)
                        x, y = (sign * distance, 0) if axis == "x" else (0, sign * distance)
                        self.move(x, y, speed)
                        self.move(0, 0, speed)
                        self.g.wait_idle(timeout=max(180, 2 * distance / speed + 30))
        self.g.send("M5")

    def square(self, size, speed):
        self.g.send("M5")
        h = size / 2
        for x, y in ((-h, -h), (h, -h), (h, h), (-h, h), (-h, -h), (0, 0)):
            self.move(x, y, speed)
        self.g.wait_idle(timeout=max(180, 6 * size / speed + 30))
        self.g.send("M5")

    def jog(self, dx, dy, speed):
        self.g.send("M5")
        self.move(dx, dy, speed)
        self.g.wait_idle(timeout=max(180, math.hypot(dx, dy) / speed + 30))
        self.g.send("M5")

    def pump_on(self, flow, speed):
        pwm = int(round(flow * self.pump_scale()))
        # Essential in GRBL laser mode: after reset/G0, M3 alone cannot turn on PWM.
        # G1 with a feed rate but no axis words selects the mode without moving.
        self.g.send(f"G1 F{speed * 60:.3f}")
        self.g.send(f"M3 S{pwm}")

    def pump(self, seconds, flow):
        self.pump_on(flow, speed=2)
        self.g.send(f"G4 P{seconds:.3f}", timeout=max(10, seconds + 5))
        self.g.send("M5")
        self.g.wait_idle()

    def line(self, distance, axis, speed, flow, prime):
        self.pump_on(flow, speed)
        if prime:
            self.g.send(f"G4 P{prime:.3f}")
        x, y = (distance, 0) if axis == "x" else (0, distance)
        pwm = int(round(flow * self.pump_scale()))
        self.g.send(f"G1 X{x:.3f} Y{y:.3f} F{speed * 60:.3f} S{pwm}")
        self.g.send("M5", timeout=max(10, distance / speed + 30))  # synchronized after the drawing move
        self.move(0, 0, speed)             # return with pump off at the same limited speed
        self.g.wait_idle(timeout=max(180, distance / speed + 30))
        self.g.send("M5")


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", help="Arduino port, e.g. COM4 on Windows or /dev/ttyACM0 on Linux")
    p.add_argument("--dry-run", action="store_true", help="preview commands; never open USB")
    p.add_argument("--log", help="optional transcript filename; default logs/<timestamp>.log")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("ports", help="list serial ports without connecting")
    sub.add_parser("check", help="read GRBL settings/state; no settings writes or motor commands")
    s = sub.add_parser("configure-bench", help="save low speed/acceleration limits with battery power OFF")
    s.add_argument("--steps-per-mm", type=float,
                   help="optional explicit X/Y scale; omit to preserve current $100/$101")
    s = sub.add_parser("send", help="send one quoted GRBL line; does not automatically change settings")
    s.add_argument("line")
    s = sub.add_parser("motors", help="back-and-forth movements, pump off")
    s.add_argument("distance", type=float, nargs="?", default=2)
    s.add_argument("--axes", choices=("x", "y", "xy"), default="y")
    s.add_argument("--speeds", default="1", help="mm/s, comma-separated (default 1)")
    s.add_argument("--cycles", type=int, default=1)
    s.add_argument("--step", action="store_true", help="wait for Enter before each out-and-back sequence")
    s = sub.add_parser("jog", help="one relative displacement, pump off; remains at the endpoint")
    s.add_argument("dx", type=float)
    s.add_argument("dy", type=float)
    s.add_argument("--speed", type=float, default=2)
    s = sub.add_parser("square", help="centred square, pump off, returns to the local origin")
    s.add_argument("size", type=float, nargs="?", default=10)
    s.add_argument("--speed", type=float, default=2)
    s = sub.add_parser("pump", help="stationary timed DC-pump test")
    s.add_argument("seconds", type=float, nargs="?", default=1)
    s.add_argument("--flow", type=float, default=1, help="PWM duty fraction 0..1; not a measured flow rate")
    s = sub.add_parser("line", help="pump while moving one straight line, then return with pump off")
    s.add_argument("distance", type=float, nargs="?", default=10)
    s.add_argument("--axis", choices=("x", "y"), default="x")
    s.add_argument("--speed", type=float, default=2)
    s.add_argument("--flow", type=float, default=1)
    s.add_argument("--prime", type=float, default=0, help="optional stationary pre-pump time, seconds")
    return p


def validate(a):
    if a.command == "configure-bench" and a.steps_per_mm is not None:
        finite(a.steps_per_mm, 0, 100000, "steps/mm")
    if a.command == "motors":
        finite(a.distance, 0.1, 100, "distance (mm)", include_low=True)
        a.speeds = [float(v.strip()) for v in a.speeds.split(",") if v.strip()]
        if not a.speeds:
            raise ValueError("Provide at least one speed.")
        for speed in a.speeds:
            finite(speed, 0.1, 50, "speed (mm/s)", include_low=True)
        if not 1 <= a.cycles <= 10:
            raise ValueError("cycles must be from 1 to 10.")
    if a.command in ("square", "line"):
        finite(a.size if a.command == "square" else a.distance, 0.1, 100, "size/distance (mm)", include_low=True)
        finite(a.speed, 0.1, 50, "speed (mm/s)", include_low=True)
    if a.command == "jog":
        for value in (a.dx, a.dy):
            finite(abs(value), 0, 100, "absolute jog displacement (mm)", include_low=True)
        if math.hypot(a.dx, a.dy) < 0.1:
            raise ValueError("A jog must have at least 0.1 mm total displacement.")
        finite(a.speed, 0.1, 50, "speed (mm/s)", include_low=True)
    if a.command in ("pump", "line"):
        finite(a.flow, 0, 1, "PWM fraction", include_low=True)
    if a.command == "pump":
        finite(a.seconds, 0.1, 10, "pump duration (s)", include_low=True)
    if a.command == "line":
        finite(a.prime, 0, 2, "priming duration (s)", include_low=True)
    if a.command == "send" and (not a.line.strip() or "\n" in a.line or "\r" in a.line):
        raise ValueError("send requires exactly one nonempty quoted line.")


def main(argv=None):
    p = parser()
    a = p.parse_args(argv)
    try:
        validate(a)                       # reject bad input before opening/resetting any port
    except ValueError as e:
        p.error(str(e))
    if a.command == "ports":
        try:
            from serial.tools import list_ports
        except ImportError:
            p.error("Install dependencies: python -m pip install -r requirements-hardware.txt")
        for port in list_ports.comports():
            print(f"{port.device}: {port.description}")
        return 0
    if not a.dry_run and not a.port:
        p.error("Specify --port COM4 (your actual port) or use --dry-run.")
    if a.command == "configure-bench" and not a.dry_run:
        print("Disconnect ALL external motor and pump battery power. Keep only Uno USB power connected.")
        print("This saves bench motion settings. It does not change VREF or repair motor wiring.")
        try:
            confirmed = input("Type OFF after external battery power is disconnected: ").strip()
        except (KeyboardInterrupt, EOFError):
            return 2
        if confirmed != "OFF":
            print("Cancelled before opening the serial port.")
            return 2
    path = a.log or str(Path(__file__).resolve().parent / "logs" / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{a.command}.log")
    log = Logger(path)
    g = None
    try:
        log(f"COMMAND {a.command}; port={a.port}; dry_run={a.dry_run}")
        g = DryRunGrbl(log) if a.dry_run else Grbl(a.port, log=log)
        if a.command == "check":
            settings = g.settings()
            for key, value in sorted(settings.items()):
                log(f"SETTING ${key}={value:g}")
            g.send("$G")
            log("STATE " + g.status())
            log("Read-only check finished. Settings read successfully does not validate wiring or calibration.")
        elif a.command == "send":
            g.send(a.line)
        elif a.command == "configure-bench":
            settings = configure_bench(g, a.steps_per_mm)
            for key, value in sorted(settings.items()):
                log(f"SETTING ${key}={value:g}")
        else:
            robot = Robot(g, g.settings())
            log("Local origin = nozzle location when this command starts. No homing or endstop protection is added.")
            if a.command == "motors":
                robot.motors(a.distance, a.speeds, a.axes, a.cycles, input if a.step else None)
            elif a.command == "square":
                robot.square(a.size, a.speed)
            elif a.command == "jog":
                robot.jog(a.dx, a.dy, a.speed)
            elif a.command == "pump":
                robot.pump(a.seconds, a.flow)
            elif a.command == "line":
                robot.line(a.distance, a.axis, a.speed, a.flow, a.prime)
            log("Command finished; inspect/measure the hardware before recording PASS.")
        return 0
    except KeyboardInterrupt:
        log("INTERRUPTED. Re-establish the physical reference before further motion.")
        if g:
            g.abort()
        return 130
    except Exception as e:
        log(f"FAILED: {type(e).__name__}: {e}")
        if g:
            g.abort()
        return 1
    finally:
        if g:
            g.close()
        print(f"Transcript: {log.path}")
        log.close()


if __name__ == "__main__":
    raise SystemExit(main())
