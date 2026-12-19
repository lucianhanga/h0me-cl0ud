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
    "CephObjectPoolQuotaHigh",
    "CephRGWMetricsMissing",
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
        self.assertIn("ceph_osd_metadata", template)
        self.assertIn("ceph_pool_quota_bytes", template)
        self.assertIn("ceph_rgw_metadata", template)
        self.assertIn("max by (name)", template)
        self.assertIn("max by (pool_id, name)", template)
        self.assertIn("max by (pool_id, hostname,region,availability_zone)", template)
        self.assertIn("time() - timestamp(up", template)
        self.assertIn("ceph_version", template)
        self.assertIn("http://localhost:3000/d/h0me-ceph-health/ceph-health", template)
        self.assertNotIn("ceph_control_plane_counts.mon == 1", template)
        self.assertNotIn("hostname: ceph-01", template)

    def test_capacity_does_not_sum_duplicate_active_manager_samples(self):
        template = (PROMETHEUS / "templates/host-alerts.yml.j2").read_text()
        self.assertIn("max by (hostname,role,region,availability_zone) (ceph_cluster_total_used_raw_bytes)", template)
        self.assertIn("max by (hostname,role,region,availability_zone) (ceph_cluster_total_bytes)", template)
        self.assertNotIn("sum(ceph_cluster_total_used_raw_bytes)", template)
        self.assertNotIn("sum(ceph_cluster_total_bytes)", template)

    def test_synthetic_tests_cover_failover_and_total_core_health_loss(self):
        path = PROMETHEUS / "files/ceph-alerts.test.yml"
        tests = yaml.safe_load(path.read_text()) if path.exists() else {}
        names = {test["name"] for test in tests.get("tests", [])}
        self.assertEqual(len(names), len(ALERTS) + 6)
        self.assertIn("CephObjectPoolQuotaHigh waits fifteen minutes and recovers", names)
        self.assertIn("CephRGWMetricsMissing identifies one absent daemon and recovers", names)
        self.assertIn("CephRGWMetricsMissing stays quiet without a fresh manager", names)
        self.assertIn("CephMetricsMissing detects an empty successful scrape", names)
        self.assertIn("Ceph telemetry freshness rejects failed and stale scrapes", names)
        self.assertIn("Ceph manager failover keeps core metrics while identifying a failed target", names)
        self.assertIn("CephMetricsMissing fires when no manager supplies core health", names)
        self.assertEqual(tests.get("evaluation_interval"), "15s")
        for name in names:
            self.assertTrue(name)

    def test_prometheus_role_installs_and_runs_ceph_tests(self):
        tasks = yaml.safe_load((PROMETHEUS / "tasks/main.yml").read_text())
        audit = (PROMETHEUS / "tasks/audit.yml").read_text()
        self.assertIn("ceph-alerts.test.yml", str(tasks))
        self.assertIn("promtool test rules /etc/prometheus/tests/ceph-alerts.test.yml", audit)
        self.assertTrue(any(task.get("ansible.builtin.meta") == "flush_handlers" for task in tasks))
        text = (PROMETHEUS / "tasks/main.yml").read_text()
        self.assertIn("Restart Prometheus when rules are newer than its runtime configuration", text)
        self.assertIn("lastConfigTime", text)
        self.assertIn("to_datetime", text)
        self.assertIn("format='%Y-%m-%dT%H:%M:%SZ'", text)
        for alert in ALERTS:
            self.assertIn(alert, audit)

    def test_audit_deduplicates_rgw_samples_and_checks_source_freshness(self):
        audit = (PROMETHEUS / "tasks/audit.yml").read_text()
        self.assertIn("map(attribute='metric.hostname') | unique | sort", audit)
        self.assertIn("map(attribute='metric.ceph_daemon') | unique", audit)
        self.assertIn("max by (pool_id, hostname,region,availability_zone)", audit)
        self.assertIn("max by (ceph_daemon,hostname)", audit)
        self.assertIn("{{ playbook_dir }}/../roles/ceph/files/validate_rgw_placement.py", audit)
        self.assertNotIn("role_path", audit)

    def test_declared_version_is_shared_between_ceph_and_prometheus(self):
        group_vars_path = ROOT / "ansible/inventory/group_vars/all.yml"
        group_vars = yaml.safe_load(group_vars_path.read_text()) if group_vars_path.exists() else {}
        defaults = yaml.safe_load((ROOT / "ansible/roles/ceph/defaults/main.yml").read_text())
        self.assertEqual(group_vars.get("ceph_version"), "20.2.5")
        self.assertNotIn("ceph_version", defaults)
        self.assertIn("{{ ceph_version | replace('.', '[.]') }}", (PROMETHEUS / "templates/host-alerts.yml.j2").read_text())

    def test_rules_render_once_for_any_enabled_current_manager(self):
        template = (PROMETHEUS / "templates/host-alerts.yml.j2").read_text()
        hostvars = {
            hostname: {
                "ceph_observability_enabled": enabled,
                "region": "de-muc-1",
                "availability_zone": "de-muc-1a",
            }
            for hostname, enabled in {
                "ceph-01": True,
                "ceph-02": True,
                "ceph-03": True,
                "ceph-04": False,
                "ceph-05": True,
            }.items()
        }
        for current, planned, expected in [
            (["ceph-01", "ceph-02", "ceph-03", "ceph-04"], ["ceph-05"], 7),
            (["ceph-02"], ["ceph-05"], 7),
            (["ceph-04"], ["ceph-05"], 0),
        ]:
            with self.subTest(current=current, planned=planned):
                environment = Environment()
                environment.filters["bool"] = lambda value: value
                rendered = environment.from_string(template).render(
                    ceph_version="20.2.5",
                    groups={
                        "current": current,
                        "planned": planned,
                        "ceph": list(hostvars),
                        "management": [],
                        "compute": [],
                    },
                    hostvars=hostvars,
                )
                self.assertEqual(rendered.count("- alert: Ceph"), expected)
                yaml.safe_load(rendered)

        hostvars["ceph-01"]["ceph_object_storage_enabled"] = True
        rendered = environment.from_string(template).render(
            ceph_version="20.2.5",
            groups={"current": ["ceph-01", "ceph-02", "ceph-03"], "planned": [], "ceph": list(hostvars), "management": [], "compute": []},
            hostvars=hostvars,
        )
        self.assertEqual(rendered.count("- alert: Ceph"), 11)
        self.assertEqual(rendered.count("- alert: CephRGWMetricsMissing"), 3)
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
