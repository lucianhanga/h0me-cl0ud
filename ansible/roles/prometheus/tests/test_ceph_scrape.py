from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / "ansible/roles/prometheus"


class CephScrapeTest(unittest.TestCase):
    def setUp(self):
        self.template = (ROLE / "templates/prometheus.yml.j2").read_text()
        self.audit = (ROLE / "tasks/audit.yml").read_text()

    def test_ceph_job_uses_the_reviewed_mgr_endpoint_and_inventory_labels(self):
        self.assertIn("{% if hostvars['ceph-01']['ceph_observability_enabled'] %}", self.template)
        self.assertIn("job_name: ceph", self.template)
        self.assertIn("honor_labels: true", self.template)
        self.assertIn('"{{ hostvars[\'ceph-01\'][\'ceph_observability_address\'] }}:{{ hostvars[\'ceph-01\'][\'ceph_observability_port\'] }}"', self.template)
        self.assertIn('hostname: "ceph-01"', self.template)
        self.assertIn('role: ceph', self.template)
        self.assertIn('region: "{{ hostvars[\'ceph-01\'][\'region\'] }}"', self.template)
        self.assertIn('availability_zone: "{{ hostvars[\'ceph-01\'][\'availability_zone\'] }}"', self.template)

    def test_audit_requires_one_healthy_ceph_target_without_changing_node_checks(self):
        self.assertIn("selectattr('labels.job', 'equalto', 'ceph')", self.audit)
        self.assertIn("prometheus_ceph_targets | length == 1", self.audit)
        self.assertIn("prometheus_ceph_targets[0].health == \"up\"", self.audit)
        self.assertIn("up%7Bjob%3D%22ceph%22%7D", self.audit)
        self.assertIn("prometheus_node_targets | length == groups['current'] | length", self.audit)
        self.assertIn("Check that every current host has one healthy target", self.audit)


if __name__ == "__main__":
    unittest.main()
