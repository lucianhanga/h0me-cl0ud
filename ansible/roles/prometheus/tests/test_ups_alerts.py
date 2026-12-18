from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
PROMETHEUS = ROOT / "ansible" / "roles" / "prometheus"


class UpsAlertTest(unittest.TestCase):
    def test_all_low_noise_ups_alerts_have_dashboard_links(self):
        template = (PROMETHEUS / "templates" / "host-alerts.yml.j2").read_text()
        for alert in [
            "UPSOnBattery",
            "UPSLowBattery",
            "UPSLowRuntime",
            "UPSCommunicationStale",
            "UPSOverload",
            "UPSBatteryReplacement",
            "UPSMetricsMissing",
        ]:
            self.assertIn(f"alert: {alert}", template)
        self.assertIn("h0me_ups_on_battery == 1", template)
        self.assertIn("h0me_ups_low_battery == 1", template)
        self.assertIn("h0me_ups_battery_runtime_seconds < 900", template)
        self.assertIn("h0me_ups_overload == 1", template)
        self.assertIn("h0me_ups_replace_battery == 1", template)
        self.assertIn("h0me_ups_last_success_timestamp_seconds > 90", template)
        self.assertIn("absent(h0me_ups_last_success_timestamp_seconds", template)
        self.assertIn("http://localhost:3000/d/h0me-ups-health/ups-power-health", template)

    def test_synthetic_tests_cover_pending_firing_recovery_and_missing_data(self):
        tests = yaml.safe_load((PROMETHEUS / "files" / "ups-alerts.test.yml").read_text())
        names = {test["name"] for test in tests["tests"]}
        self.assertEqual(len(names), 7)
        for name in names:
            self.assertTrue(name)
        self.assertEqual(tests["evaluation_interval"], "15s")

    def test_prometheus_role_installs_and_runs_ups_tests(self):
        tasks = yaml.safe_load((PROMETHEUS / "tasks" / "main.yml").read_text())
        audit = (PROMETHEUS / "tasks" / "audit.yml").read_text()
        test_task = next(task for task in tasks if task["name"] == "Run the synthetic alert tests")
        self.assertEqual(test_task["ansible.builtin.command"], "promtool test rules /etc/prometheus/tests/{{ item }}")
        self.assertEqual(test_task["loop"], "{{ prometheus_test_files }}")
        self.assertIn("promtool test rules /etc/prometheus/tests/ups-alerts.test.yml", audit)

    def test_focused_ups_play_scopes_tests_without_changing_the_default_suite(self):
        defaults = yaml.safe_load((PROMETHEUS / "defaults" / "main.yml").read_text())
        self.assertEqual(defaults["prometheus_test_files"], [
            "host-alerts.test.yml",
            "backup-alerts.test.yml",
            "ups-alerts.test.yml",
            "ceph-alerts.test.yml",
        ])
        playbook = yaml.safe_load((ROOT / "ansible" / "playbooks" / "ups.yml").read_text())
        prometheus_play = next(play for play in playbook if play.get("name") == "Evaluate UPS power alerts on management hosts")
        self.assertEqual(prometheus_play["vars"]["prometheus_test_files"], ["ups-alerts.test.yml"])

    def test_missing_telemetry_is_scoped_to_the_monitored_management_host(self):
        host_vars = yaml.safe_load((ROOT / "ansible" / "inventory" / "host_vars" / "mgmt-01.yml").read_text())
        self.assertTrue(host_vars["nut_ups_monitoring"])
        template = (PROMETHEUS / "templates" / "host-alerts.yml.j2").read_text()
        self.assertIn("nut_ups_monitoring", template)
        self.assertIn('hostname: "{{ host }}"', template)


if __name__ == "__main__":
    unittest.main()
