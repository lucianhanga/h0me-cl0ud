from pathlib import Path
import unittest

import yaml
from jinja2 import Environment


ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / "ansible/roles/prometheus"


class CephScrapeTest(unittest.TestCase):
    def setUp(self):
        self.template = (ROLE / "templates/prometheus.yml.j2").read_text()
        self.audit = (ROLE / "tasks/audit.yml").read_text()

    def test_ceph_job_uses_the_reviewed_mgr_endpoint_and_inventory_labels(self):
        self.assertIn("{% if hostvars['ceph-01']['ceph_observability_enabled'] and 'ceph-01' in groups['current'] %}", self.template)
        self.assertIn("job_name: ceph", self.template)
        self.assertIn("honor_labels: true", self.template)
        self.assertIn('"{{ hostvars[\'ceph-01\'][\'ceph_observability_address\'] }}:{{ hostvars[\'ceph-01\'][\'ceph_observability_port\'] }}"', self.template)
        self.assertIn('hostname: "ceph-01"', self.template)
        self.assertIn('role: ceph', self.template)
        self.assertIn('region: "{{ hostvars[\'ceph-01\'][\'region\'] }}"', self.template)
        self.assertIn('availability_zone: "{{ hostvars[\'ceph-01\'][\'availability_zone\'] }}"', self.template)

    def test_scrape_renders_only_for_enabled_current_ceph01(self):
        for enabled, current, expected in [(True, True, 1), (False, True, 0), (True, False, 0)]:
            with self.subTest(enabled=enabled, current=current):
                environment = Environment()
                environment.filters["bool"] = lambda value: value
                rendered = environment.from_string(self.template).render(
                    prometheus_scrape_interval="15s",
                    prometheus_evaluation_interval="15s",
                    prometheus_listen_address="127.0.0.1",
                    prometheus_port=9090,
                    alertmanager_listen_address="127.0.0.1",
                    alertmanager_port=9093,
                    inventory_hostname="mgmt-01",
                    region="de-muc-1",
                    availability_zone="de-muc-1a",
                    groups={"current": ["ceph-01"] if current else [], "management": [], "compute": []},
                    hostvars={"ceph-01": {
                        "ansible_host": "192.168.1.204",
                        "node_exporter_port": 9100,
                        "ceph_observability_enabled": enabled,
                        "ceph_observability_address": "192.168.10.13",
                        "ceph_observability_port": 9283,
                        "region": "de-muc-1",
                        "availability_zone": "de-muc-1a",
                    }},
                )
                self.assertEqual(rendered.count("job_name: ceph"), expected)
                yaml.safe_load(rendered)

    def test_cross_role_endpoints_are_inventory_shared(self):
        shared = yaml.safe_load((ROOT / "ansible/inventory/group_vars/all.yml").read_text())
        self.assertEqual(shared["node_exporter_port"], 9100)
        self.assertEqual(shared["alertmanager_listen_address"], "127.0.0.1")
        self.assertEqual(shared["alertmanager_port"], 9093)
        self.assertEqual(shared["prometheus_listen_address"], "127.0.0.1")
        self.assertEqual(shared["prometheus_port"], 9090)

    def test_audit_requires_one_healthy_ceph_target_without_changing_node_checks(self):
        self.assertIn("selectattr('labels.job', 'equalto', 'ceph')", self.audit)
        self.assertIn("prometheus_ceph_targets | length == 1", self.audit)
        self.assertIn("prometheus_ceph_targets[0].health == \"up\"", self.audit)
        self.assertIn("up%7Bjob%3D%22ceph%22%7D", self.audit)
        self.assertIn("prometheus_node_targets | length == groups['current'] | length", self.audit)
        self.assertIn("Check that every current host has one healthy target", self.audit)
        self.assertIn("ceph_health_status%7Bjob%3D%22ceph%22%7D", self.audit)
        self.assertIn("h0me_ceph%3Atelemetry_fresh", self.audit)


if __name__ == "__main__":
    unittest.main()
