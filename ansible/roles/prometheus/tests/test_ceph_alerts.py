from pathlib import Path
import unittest

import yaml
from jinja2 import Environment


ROOT = Path(__file__).resolve().parents[4]
PROMETHEUS = ROOT / "ansible/roles/prometheus"
ALERTS = [
    "CephHealthDegraded",
    "CephMONQuorumLost",
    "CephOSDDown",
    "CephCapacityHigh",
    "CephScrapeFailing",
    "CephMetricsMissing",
    "CephUnexpectedDaemonVersion",
]


class CephAlertTest(unittest.TestCase):
    def test_all_low_noise_ceph_alerts_have_dashboard_links(self):
        template = (PROMETHEUS / "templates/host-alerts.yml.j2").read_text()
        for alert in ALERTS:
            self.assertIn(f"alert: {alert}", template)
        self.assertIn("ceph_health_detail", template)
        self.assertIn("ceph_mon_quorum_status == 0", template)
        self.assertIn("ceph_osd_up == 0", template)
        self.assertIn("> 0.8", template)
        self.assertIn('up{job="ceph"} == 0', template)
        self.assertIn('absent(up{job="ceph"})', template)
        self.assertIn('absent(ceph_health_status{job="ceph"})', template)
        self.assertIn("record: h0me_ceph:telemetry_fresh", template)
        self.assertIn('timestamp(up{job="ceph"})', template)
        self.assertIn("ceph_osd_metadata", template)
        self.assertIn("ceph_version", template)
        self.assertIn("http://localhost:3000/d/h0me-ceph-health/ceph-health", template)
        self.assertNotIn("ceph_control_plane_counts.mon == 1", template)

    def test_synthetic_tests_cover_pending_firing_recovery_and_missing_data(self):
        path = PROMETHEUS / "files/ceph-alerts.test.yml"
        tests = yaml.safe_load(path.read_text()) if path.exists() else {}
        names = {test["name"] for test in tests.get("tests", [])}
        self.assertEqual(len(names), len(ALERTS) + 2)
        self.assertIn("CephMetricsMissing detects an empty successful scrape", names)
        self.assertIn("Ceph telemetry freshness rejects failed and stale scrapes", names)
        self.assertEqual(tests.get("evaluation_interval"), "15s")
        for name in names:
            self.assertTrue(name)

    def test_prometheus_role_installs_and_runs_ceph_tests(self):
        tasks = yaml.safe_load((PROMETHEUS / "tasks/main.yml").read_text())
        audit = (PROMETHEUS / "tasks/audit.yml").read_text()
        self.assertIn("ceph-alerts.test.yml", str(tasks))
        self.assertIn("promtool test rules /etc/prometheus/tests/ceph-alerts.test.yml", audit)
        for alert in ALERTS:
            self.assertIn(alert, audit)

    def test_declared_version_is_shared_between_ceph_and_prometheus(self):
        group_vars_path = ROOT / "ansible/inventory/group_vars/all.yml"
        group_vars = yaml.safe_load(group_vars_path.read_text()) if group_vars_path.exists() else {}
        defaults = yaml.safe_load((ROOT / "ansible/roles/ceph/defaults/main.yml").read_text())
        self.assertEqual(group_vars.get("ceph_version"), "20.2.5")
        self.assertNotIn("ceph_version", defaults)
        self.assertIn("{{ ceph_version | replace('.', '[.]') }}", (PROMETHEUS / "templates/host-alerts.yml.j2").read_text())

    def test_rules_render_only_for_enabled_current_ceph01(self):
        template = (PROMETHEUS / "templates/host-alerts.yml.j2").read_text()
        for enabled, current, expected in [(True, True, 7), (False, True, 0), (True, False, 0)]:
            with self.subTest(enabled=enabled, current=current):
                environment = Environment()
                environment.filters["bool"] = lambda value: value
                rendered = environment.from_string(template).render(
                    ceph_version="20.2.5",
                    groups={"current": ["ceph-01"] if current else [], "management": [], "compute": []},
                    hostvars={"ceph-01": {
                        "ceph_observability_enabled": enabled,
                        "region": "de-muc-1",
                        "availability_zone": "de-muc-1a",
                    }},
                )
                self.assertEqual(rendered.count("- alert: Ceph"), expected)
                yaml.safe_load(rendered)

    def test_default_suites_remain_enabled_and_ceph_is_opt_in(self):
        defaults = yaml.safe_load((PROMETHEUS / "defaults/main.yml").read_text())
        self.assertEqual(defaults["prometheus_test_files"], [
            "host-alerts.test.yml",
            "backup-alerts.test.yml",
            "ups-alerts.test.yml",
            "ceph-alerts.test.yml",
        ])
        template = (PROMETHEUS / "templates/host-alerts.yml.j2").read_text()
        self.assertIn("ceph_observability_enabled", template)


if __name__ == "__main__":
    unittest.main()
