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
        self.audit_tasks = yaml.safe_load(self.audit)

    def render_scrape(self, hostvars, current, planned=None):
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
            groups={
                "current": current,
                "planned": planned or [],
                "ceph": list(hostvars),
                "management": [],
                "compute": [],
            },
            hostvars=hostvars,
        )
        return yaml.safe_load(rendered)

    def manager_vars(self, address, enabled=True):
        return {
            "ansible_host": "192.168.1.204",
            "node_exporter_port": 9100,
            "ceph_observability_enabled": enabled,
            "ceph_observability_address": address,
            "ceph_observability_port": 9283,
            "region": "de-muc-1",
            "availability_zone": "de-muc-1a",
        }

    def audit_task(self, name):
        task = next((task for task in self.audit_tasks if task.get("name") == name), None)
        self.assertIsNotNone(task, f"Missing audit task: {name}")
        return task

    def test_scrape_renders_each_enabled_current_manager_with_exact_inventory_labels(self):
        hostvars = {
            "ceph-01": self.manager_vars("192.168.10.13"),
            "ceph-02": self.manager_vars("192.168.10.14"),
            "ceph-03": self.manager_vars("192.168.10.15"),
            "ceph-04": self.manager_vars("192.168.10.16", enabled=False),
            "ceph-05": self.manager_vars("192.168.10.17"),
        }
        config = self.render_scrape(
            hostvars,
            current=["ceph-01", "ceph-02", "ceph-03", "ceph-04"],
            planned=["ceph-05"],
        )
        ceph_jobs = [job for job in config["scrape_configs"] if job["job_name"] == "ceph"]
        self.assertEqual(len(ceph_jobs), 1)
        self.assertIs(ceph_jobs[0]["honor_labels"], True)
        self.assertEqual(ceph_jobs[0]["static_configs"], [
            {
                "targets": ["192.168.10.13:9283"],
                "labels": {
                    "hostname": "ceph-01",
                    "role": "ceph",
                    "region": "de-muc-1",
                    "availability_zone": "de-muc-1a",
                },
            },
            {
                "targets": ["192.168.10.14:9283"],
                "labels": {
                    "hostname": "ceph-02",
                    "role": "ceph",
                    "region": "de-muc-1",
                    "availability_zone": "de-muc-1a",
                },
            },
            {
                "targets": ["192.168.10.15:9283"],
                "labels": {
                    "hostname": "ceph-03",
                    "role": "ceph",
                    "region": "de-muc-1",
                    "availability_zone": "de-muc-1a",
                },
            },
        ])

    def test_scrape_omits_the_ceph_job_without_an_enabled_current_manager(self):
        hostvars = {
            "ceph-01": self.manager_vars("192.168.10.13", enabled=False),
            "ceph-05": self.manager_vars("192.168.10.17"),
        }
        config = self.render_scrape(hostvars, current=["ceph-01"], planned=["ceph-05"])
        self.assertNotIn("ceph", [job["job_name"] for job in config["scrape_configs"]])

    def test_all_current_inventory_managers_use_their_vlan10_addresses(self):
        group_vars = yaml.safe_load((ROOT / "ansible/inventory/group_vars/ceph.yml").read_text())
        expected = {
            "ceph-01": "192.168.10.13",
            "ceph-02": "192.168.10.14",
            "ceph-03": "192.168.10.15",
        }
        for hostname, address in expected.items():
            with self.subTest(hostname=hostname):
                host_vars = yaml.safe_load((ROOT / f"ansible/inventory/host_vars/{hostname}.yml").read_text())
                effective = group_vars | host_vars
                self.assertIs(effective.get("ceph_observability_enabled"), True)
                self.assertEqual(effective.get("ceph_observability_address"), address)
                self.assertEqual(effective.get("ceph_observability_port"), 9283)

    def test_cross_role_endpoints_are_inventory_shared(self):
        shared = yaml.safe_load((ROOT / "ansible/inventory/group_vars/all.yml").read_text())
        self.assertEqual(shared["node_exporter_port"], 9100)
        self.assertEqual(shared["alertmanager_listen_address"], "127.0.0.1")
        self.assertEqual(shared["alertmanager_port"], 9093)
        self.assertEqual(shared["prometheus_listen_address"], "127.0.0.1")
        self.assertEqual(shared["prometheus_port"], 9090)

    def test_audit_requires_every_configured_target_without_changing_node_checks(self):
        target_assertions = self.audit_task("Require every configured Ceph target")["ansible.builtin.assert"]["that"]
        self.assertIn("prometheus_ceph_targets | length == prometheus_ceph_hosts | length", target_assertions)
        self.assertIn("(prometheus_ceph_targets | map(attribute='labels.hostname') | sort) == (prometheus_ceph_hosts | sort)", target_assertions)
        self.assertIn("(prometheus_ceph_targets | selectattr('health', 'equalto', 'up') | list | length) == (prometheus_ceph_hosts | length)", target_assertions)
        self.assertIn("selectattr('labels.job', 'equalto', 'ceph')", self.audit)
        self.assertIn("up%7Bjob%3D%22ceph%22%7D", self.audit)
        self.assertIn("prometheus_node_targets | length == groups['current'] | length", self.audit)
        self.assertIn("Check that every current host has one healthy target", self.audit)

    def test_audit_skips_ceph_checks_safely_when_no_manager_is_enabled(self):
        task_names = [
            "Select the Ceph targets",
            "Require every configured Ceph target",
            "Query live Ceph scrape health",
            "Require a healthy live Ceph scrape",
            "Query live Ceph core health",
            "Require current core Ceph health data",
            "Query fresh active Ceph core health",
            "Require fresh active Ceph core health",
            "Check that every Ceph alert rule is loaded",
        ]
        for name in task_names:
            with self.subTest(name=name):
                self.assertEqual(
                    self.audit_task(name).get("when"),
                    "prometheus_ceph_hosts | default([]) | length > 0",
                )

    def test_audit_requires_one_fresh_active_core_health_sample(self):
        live_assertions = self.audit_task("Require a healthy live Ceph scrape")["ansible.builtin.assert"]["that"]
        self.assertIn("prometheus_ceph_samples.json.data.result | length == prometheus_ceph_hosts | length", live_assertions)
        self.assertIn("(prometheus_ceph_samples.json.data.result | map(attribute='value') | map('last') | unique | list) == ['1']", live_assertions)

        core_assertions = self.audit_task("Require current core Ceph health data")["ansible.builtin.assert"]["that"]
        self.assertIn("prometheus_ceph_core_health.json.data.result | length > 0", core_assertions)
        self.assertIn("ceph_health_status%7Bjob%3D%22ceph%22%7D", self.audit)

        freshness_task = self.audit_task("Query fresh active Ceph core health")
        self.assertEqual(
            freshness_task["vars"]["prometheus_ceph_freshness_query"],
            'ceph_health_status{job="ceph"} and on(hostname, instance) (up{job="ceph"} == 1 and time() - timestamp(up{job="ceph"}) < 60)',
        )
        freshness_assertions = self.audit_task("Require fresh active Ceph core health")["ansible.builtin.assert"]["that"]
        self.assertIn("prometheus_ceph_freshness.json.data.result | length > 0", freshness_assertions)


if __name__ == "__main__":
    unittest.main()
