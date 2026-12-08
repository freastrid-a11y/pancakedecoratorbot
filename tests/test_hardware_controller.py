"""Offline regression tests, including GRBL laser-mode PWM gating. No USB needed."""
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pancake_hardware_test import Grbl, GrblError, Robot, configure_bench, main, parser, validate


GOOD = {30: 1000, 31: 0, 32: 1, 100: 80, 101: 80}


class FakeSerial:
    """A deliberately limited modal-state model, not a substitute for hardware testing."""
    def __init__(self, reject=None):
        self.queue = [b"Grbl 1.1h ['$' for help]\r\n"]
        self.lines = []
        self.buf = b""
        self.mode = "G0"                 # real GRBL startup mode
        self.enabled = False
        self.s = 0
        self.xy = [0.0, 0.0]
        self.pumped_dwells = []
        self.moves = []
        self.settings = dict(GOOD)
        self.reject = reject
        self.closed = False
        self.realtime = []

    @property
    def output(self):
        permitted = self.settings[32] == 0 or self.mode in ("G1", "G2", "G3")
        return self.s if self.enabled and permitted else 0

    def write(self, data):
        if data == b"?":
            self.queue.append(b"<Idle|MPos:0,0,0|FS:0,0>\r\n")
            return
        if data == b"!\x18":
            self.realtime.append(data)
            self.mode, self.enabled, self.s = "G0", False, 0
            return
        self.buf += data
        while b"\n" in self.buf:
            raw, self.buf = self.buf.split(b"\n", 1)
            line = raw.decode().strip()
            if not line:
                continue
            self.lines.append(line)
            if self.reject and self.reject in line:
                self.queue.append(b"error:20\r\n")
                continue
            if line == "$$":
                self.queue.extend(f"${k}={v}\r\n".encode() for k, v in self.settings.items())
            elif line == "$G":
                self.queue.append(b"[GC:G0 G54 G17 G21 G90 G94 M5 M9 T0 F0 S0]\r\n")
            elif re.fullmatch(r"\$\d+=[-+\d.eE]+", line):
                key, value = line[1:].split("=")
                self.settings[int(key)] = float(value)
            else:
                tokens = dict(re.findall(r"([A-Z])([-+\d.]+)", line))
                g = tokens.get("G")
                if g in ("0", "1", "2", "3"):
                    self.mode = "G" + g
                if "S" in tokens:
                    self.s = int(float(tokens["S"]))
                if tokens.get("M") == "3":
                    self.enabled = True
                if tokens.get("M") == "5":
                    self.enabled = False
                if g == "92":
                    self.xy = [0.0, 0.0]
                elif "X" in tokens or "Y" in tokens:
                    self.xy = [float(tokens.get("X", self.xy[0])), float(tokens.get("Y", self.xy[1]))]
                    self.moves.append((tuple(self.xy), self.output, float(tokens.get("F", 0))))
                if g == "4":
                    self.pumped_dwells.append((float(tokens.get("P", 0)), self.output))
            self.queue.append(b"ok\r\n")

    def readline(self):
        return self.queue.pop(0) if self.queue else b""

    def reset_input_buffer(self):
        self.queue.clear()

    def flush(self):
        pass

    def close(self):
        self.closed = True


def rig():
    ser = FakeSerial()
    g = Grbl(ser=ser, log=lambda _: None)
    return ser, g, Robot(g, g.settings())


class ControllerTests(unittest.TestCase):
    def test_bench_configuration_preserves_machine_specific_settings(self):
        ser = FakeSerial()
        ser.settings.update({1: 255, 3: 3, 20: 1, 21: 1, 22: 1, 100: 160, 101: 160,
                             110: 3000, 111: 3000, 120: 300, 121: 300})
        g = Grbl(ser=ser, log=lambda _: None)
        after = configure_bench(g)
        for key, value in {1: 25, 110: 300, 111: 300, 120: 2.5, 121: 2.5}.items():
            self.assertEqual(after[key], value)
        for key, value in {3: 3, 20: 1, 21: 1, 22: 1, 100: 160, 101: 160,
                           30: 1000, 31: 0, 32: 1}.items():
            self.assertEqual(after[key], value)
        self.assertEqual(ser.moves, [])
        self.assertFalse(ser.enabled)
        self.assertEqual(set(ser.lines), {"$$", "$1=25", "$110=300", "$111=300", "$120=2.5", "$121=2.5"})

    def test_explicit_steps_scale_is_optional_and_read_back(self):
        ser = FakeSerial()
        g = Grbl(ser=ser, log=lambda _: None)
        result = configure_bench(g, 160)
        self.assertEqual((result[100], result[101]), (160, 160))
        self.assertEqual(ser.moves, [])

    def test_bench_configuration_refuses_a_readback_mismatch(self):
        ser = FakeSerial()
        g = Grbl(ser=ser, log=lambda _: None)
        original = g.settings()
        with patch.object(g, "settings", side_effect=[original, original]):
            with self.assertRaisesRegex(GrblError, "Readback mismatch"):
                configure_bench(g)

    def test_bench_configuration_refuses_alarm_before_writes(self):
        ser = FakeSerial()
        g = Grbl(ser=ser, log=lambda _: None)
        with patch.object(g, "status", return_value="Alarm"):
            with self.assertRaises(GrblError):
                configure_bench(g)
        self.assertEqual(ser.lines, [])

    def test_cancelled_configuration_does_not_open_serial(self):
        with patch("builtins.input", return_value="NO"), patch("pancake_hardware_test.Grbl") as connect:
            self.assertEqual(main(["--port", "COM4", "configure-bench"]), 2)
        connect.assert_not_called()

    def test_configure_cli_logs_changes_and_closes_the_port(self):
        import tempfile
        ser = FakeSerial()
        g = Grbl(ser=ser, log=lambda _: None)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bench.log"
            with patch("builtins.input", return_value="OFF"), patch("pancake_hardware_test.Grbl", return_value=g):
                self.assertEqual(main(["--port", "COM4", "--log", str(path), "configure-bench"]), 0)
            self.assertIn("SETTING $120=2.5", path.read_text())
        self.assertTrue(ser.closed)
        self.assertEqual(ser.moves, [])

    def test_connect_and_read_settings(self):
        ser, g, _ = rig()
        self.assertEqual(g.settings(), GOOD)
        self.assertEqual(g.status(), "Idle")
        g.close()
        self.assertTrue(ser.closed)

    def test_original_pump_sequence_has_no_output_after_reset(self):
        ser, g, _ = rig()
        g.send("M3 S1000")
        g.send("G4 P1")
        self.assertEqual(ser.pumped_dwells[-1], (1, 0))

    def test_fixed_pump_operates_while_stationary(self):
        ser, _, robot = rig()
        robot.pump(1, 0.75)
        self.assertIn((1, 750), ser.pumped_dwells)
        self.assertEqual(ser.moves, [])
        self.assertEqual(ser.output, 0)

    def test_fixed_pump_works_in_spindle_mode_too(self):
        ser, _, robot = rig()
        ser.settings[32] = 0
        robot.settings[32] = 0
        robot.pump(1, 1)
        self.assertIn((1, 1000), ser.pumped_dwells)

    def test_pump_uses_actual_s_max(self):
        ser, _, robot = rig()
        ser.settings[30] = 2000
        robot.settings[30] = 2000
        robot.pump(1, 0.5)
        self.assertIn((1, 1000), ser.pumped_dwells)

    def test_nonzero_minimum_pwm_refused(self):
        ser, _, robot = rig()
        robot.settings[31] = 100
        before = len(ser.lines)
        with self.assertRaises(GrblError):
            robot.pump(1, 1)
        self.assertEqual(len(ser.lines), before)

    def test_single_y_axis_and_return(self):
        ser, _, robot = rig()
        robot.motors(2, [2], axes="y")
        self.assertEqual([p for p, _, _ in ser.moves], [(0, 2), (0, 0), (0, -2), (0, 0)])
        self.assertTrue(all(output == 0 for _, output, _ in ser.moves))
        self.assertTrue(all(feed == 120 for _, _, feed in ser.moves))

    def test_x_axis_never_commands_other_logical_axes(self):
        ser, _, robot = rig()
        robot.motors(2, [2], axes="x")
        self.assertTrue(all(y == 0 for (x, y), _, _ in ser.moves))
        self.assertFalse(any("A" in line or "Z" in line for line in ser.lines))

    def test_jog_remains_at_requested_endpoint_with_pump_off(self):
        ser, _, robot = rig()
        robot.jog(-2, 3, 2)
        self.assertEqual(ser.xy, [-2, 3])
        self.assertEqual(ser.moves, [((-2, 3), 0, 120)])

    def test_repeated_axis_cycles_return_to_origin(self):
        ser, _, robot = rig()
        robot.motors(2, [1, 2], axes="xy", cycles=3)
        self.assertEqual(len(ser.moves), 48)
        self.assertEqual(ser.xy, [0, 0])

    def test_square_stays_in_bounds_and_all_travel_has_feed(self):
        ser, _, robot = rig()
        robot.square(10, 2)
        self.assertEqual(ser.xy, [0, 0])
        self.assertTrue(all(abs(x) <= 5 and abs(y) <= 5 for (x, y), _, _ in ser.moves))
        self.assertTrue(all(pwm == 0 and feed == 120 for _, pwm, feed in ser.moves))
        self.assertFalse(any(line.startswith("G0 ") for line in ser.lines))

    def test_combined_line_stops_pump_before_return(self):
        ser, _, robot = rig()
        robot.line(10, "x", 2, 0.5, 0.1)
        self.assertIn((0.1, 500), ser.pumped_dwells)
        self.assertEqual(ser.moves, [((10, 0), 500, 120), ((0, 0), 0, 120)])
        self.assertEqual(ser.output, 0)

    def test_error_is_not_reported_as_completion(self):
        ser, g, robot = rig()
        ser.reject = "G1 X"
        with self.assertRaises(GrblError):
            robot.motors(2, [2])
        g.abort()
        self.assertEqual(ser.realtime, [b"!\x18"])
        self.assertEqual(ser.output, 0)

    def test_wait_idle_detects_alarm(self):
        _, g, _ = rig()
        with patch.object(g, "status", return_value="Alarm"):
            with self.assertRaises(GrblError):
                g.wait_idle()

    def test_input_rejected_before_serial_open(self):
        cases = [
            ["motors", "-2"], ["motors", "2", "--speeds", "nan"],
            ["motors", "2", "--speeds", ""], ["motors", "2", "--cycles", "0"],
            ["pump", "1", "--flow", "1.1"], ["pump", "inf"],
            ["square", "nan"], ["line", "10", "--speed", "0"],
            ["line", "10", "--prime", "-1"], ["send", "$32=1\nM3 S1000"],
            ["jog", "0", "0"], ["jog", "nan", "0"],
            ["motors", "0.000001"], ["square", "10", "--speed", "0.000001"],
            ["jog", "0.000001", "0"],
            ["configure-bench", "--steps-per-mm", "nan"],
            ["configure-bench", "--steps-per-mm", "0"],
            ["configure-bench", "--steps-per-mm", "-160"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                with self.assertRaises(ValueError):
                    validate(parser().parse_args(argv))

    def test_check_sends_no_motion_or_output_commands(self):
        import tempfile
        ser = FakeSerial()
        g = Grbl(ser=ser, log=lambda _: None)
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pancake_hardware_test.Grbl", return_value=g):
                result = main(["--port", "FAKE", "--log", str(Path(tmp) / "check.log"), "check"])
        self.assertEqual(result, 0)
        self.assertEqual(ser.lines, ["$$", "$G"])

    def test_ctrl_c_requests_abort_and_closes_port(self):
        import tempfile
        ser = FakeSerial()
        g = Grbl(ser=ser, log=lambda _: None)
        def interrupt_running_pump(robot, seconds, flow):
            robot.pump_on(flow, 2)
            self.assertGreater(ser.output, 0)
            raise KeyboardInterrupt
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pancake_hardware_test.Grbl", return_value=g), patch.object(Robot, "pump", interrupt_running_pump):
                result = main(["--port", "FAKE", "--log", str(Path(tmp) / "abort.log"), "pump", "1"])
        self.assertEqual(result, 130)
        self.assertTrue(ser.closed)
        self.assertEqual(ser.realtime, [b"!\x18"])
        self.assertEqual(ser.output, 0)

    def test_failed_command_requests_abort_and_closes_port(self):
        import tempfile
        ser = FakeSerial()
        g = Grbl(ser=ser, log=lambda _: None)
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pancake_hardware_test.Grbl", return_value=g), patch.object(Robot, "motors", side_effect=GrblError("lost reply")):
                result = main(["--port", "FAKE", "--log", str(Path(tmp) / "failed.log"), "motors", "2"])
        self.assertEqual(result, 1)
        self.assertTrue(ser.closed)
        self.assertEqual(ser.realtime, [b"!\x18"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
