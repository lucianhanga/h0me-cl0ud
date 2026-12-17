import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "ansible" / "roles" / "nut" / "files" / "h0me-ups-metrics"
SAMPLE = """Init SSL without certificate database
battery.charge: 100
battery.runtime: 10822
ups.load: 0
ups.power.nominal: 700
input.voltage: 230.0
output.voltage: 233.0
output.frequency: 49.7
ups.status: OL CHRG
ups.serial: must-not-be-exported
device.serial: also-private
"""


class UpsMetricsTest(unittest.TestCase):
    def setUp(self):
        loader = importlib.machinery.SourceFileLoader("h0me_ups_metrics", str(SCRIPT))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        self.module = importlib.util.module_from_spec(spec)
        loader.exec_module(self.module)

    def test_whitelisted_metrics_and_states_are_rendered_without_identifiers(self):
        values = self.module.parse_nut_output(SAMPLE)
        rendered = self.module.render_metrics(values, timestamp=1700000000)

        expected = [
            "h0me_ups_battery_charge_percent 100",
            "h0me_ups_battery_runtime_seconds 10822",
            "h0me_ups_load_percent 0",
            "h0me_ups_power_nominal_volt_amperes 700",
            "h0me_ups_input_voltage_volts 230",
            "h0me_ups_output_voltage_volts 233",
            "h0me_ups_output_frequency_hertz 49.7",
            "h0me_ups_line_power 1",
            "h0me_ups_on_battery 0",
            "h0me_ups_low_battery 0",
            "h0me_ups_charging 1",
            "h0me_ups_discharging 0",
            "h0me_ups_replace_battery 0",
            "h0me_ups_overload 0",
            "h0me_ups_off 0",
            "h0me_ups_bypass 0",
            "h0me_ups_collection_success 1",
            "h0me_ups_last_success_timestamp_seconds 1700000000",
        ]
        for line in expected:
            self.assertIn(line + "\n", rendered)
        self.assertNotIn("must-not-be-exported", rendered)
        self.assertNotIn("also-private", rendered)
        self.assertNotIn("serial", rendered)

    def test_battery_and_unsupported_values_follow_the_actual_status(self):
        values = self.module.parse_nut_output("ups.status: OB DISCHRG LB RB OVER\nups.load: 87\n")
        rendered = self.module.render_metrics(values, timestamp=1700000001)

        self.assertIn("h0me_ups_line_power 0\n", rendered)
        self.assertIn("h0me_ups_on_battery 1\n", rendered)
        self.assertIn("h0me_ups_low_battery 1\n", rendered)
        self.assertIn("h0me_ups_discharging 1\n", rendered)
        self.assertIn("h0me_ups_replace_battery 1\n", rendered)
        self.assertIn("h0me_ups_overload 1\n", rendered)
        self.assertNotIn("battery_charge_percent", rendered)
        self.assertNotIn("battery_runtime_seconds", rendered)

    def test_missing_status_and_invalid_numbers_are_rejected(self):
        with self.assertRaises(ValueError):
            self.module.render_metrics({}, timestamp=1700000000)
        with self.assertRaises(ValueError):
            self.module.render_metrics({"ups.status": "OL", "ups.load": "not-a-number"}, timestamp=1700000000)

    def test_success_is_atomic_and_failure_preserves_the_previous_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "ups.prom"
            output.write_text("previous-good-data\n")
            self.module.write_metrics(SAMPLE, root, timestamp=1700000000)
            self.assertIn("h0me_ups_collection_success 1\n", output.read_text())
            self.assertFalse(list(root.glob(".ups.prom.*")))

            with self.assertRaises(ValueError):
                self.module.write_metrics("ups.load: invalid\n", root, timestamp=1700000002)
            self.assertIn("h0me_ups_collection_success 1\n", output.read_text())

    def test_real_process_collection_uses_no_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = root / "fixture.py"
            fixture.write_text("print('ups.status: OL\\nbattery.charge: 99\\n')")
            output = self.module.collect([sys.executable, str(fixture)], root, timestamp=1700000000)

            self.assertIn("h0me_ups_battery_charge_percent 99\n", output.read_text())
            self.assertNotIn("shell", inspect_source(self.module.collect))


def inspect_source(function):
    import inspect
    return inspect.getsource(function)


if __name__ == "__main__":
    unittest.main()
