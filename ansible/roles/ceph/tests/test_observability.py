from pathlib import Path
import unittest

import yaml
from jinja2 import Environment


ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / "ansible/roles/ceph"


class CephObservabilityTest(unittest.TestCase):
    def setUp(self):
        self.defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.main = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
        path = ROLE / "tasks/observability.yml"
        self.observability = yaml.safe_load(path.read_text()) if path.exists() else []
        self.observability_text = path.read_text() if path.exists() else ""

    def test_exporter_is_disabled_by_default_and_opted_in_only_on_ceph01(self):
        self.assertIs(self.defaults.get("ceph_observability_enabled"), False)
        self.assertEqual(self.defaults.get("ceph_observability_port"), 9283)
        self.assertEqual(self.defaults.get("ceph_observability_scrape_interval"), 15)
        self.assertIs(self.defaults.get("ceph_observability_cache"), False)
        self.assertEqual(self.defaults.get("ceph_observability_stale_cache_strategy"), "fail")

        host = yaml.safe_load((ROOT / "ansible/inventory/host_vars/ceph-01.yml").read_text())
        self.assertIs(host.get("ceph_observability_enabled"), True)
        self.assertEqual(host.get("ceph_observability_address"), "192.168.10.13")
        self.assertEqual(host.get("ceph_observability_port"), 9283)

        include = next((task for task in self.main if task.get("name") == "Configure Ceph MGR metrics"), {})
        self.assertEqual(include.get("ansible.builtin.include_tasks"), "observability.yml")
        self.assertEqual(include.get("when"), [
            "ceph_observability_enabled | bool",
            'inventory_hostname == "ceph-01"',
        ])

    def test_mgr_configuration_is_read_before_changes_and_read_back(self):
        text = self.observability_text
        self.assertIn("ceph mgr module ls --format json", text)
        self.assertIn("ceph mgr module enable prometheus", text)
        self.assertIn("ceph config get mgr", text)
        self.assertIn("ceph config set mgr", text)
        for setting in ["server_addr", "server_port", "scrape_interval", "cache", "stale_cache_strategy"]:
            self.assertIn(setting, str(self.defaults["ceph_observability_desired_settings"]))
        self.assertIn("mgr/prometheus/{{ item.name }}", text)
        self.assertLess(text.index("ceph config get mgr"), text.index("ceph config set mgr"))
        self.assertIn("ceph_observability_restart", text)
        self.assertIn("ceph mgr module disable prometheus", text)
        self.assertIn("ceph_observability_restart | bool", text)
        self.assertIn("Require the effective MGR metrics settings", text)
        self.assertLess(text.index("ceph config set mgr"), text.index("ceph mgr module enable prometheus"))
        self.assertIn("ceph_observability_module_enable.skipped", text)
        self.assertNotIn("not ceph_observability_module_enable.skipped", text)

    def test_zipped_settings_use_desired_values_and_normalize_numbers(self):
        apply_task = next(task for task in self.observability if task.get("name") == "Apply changed MGR Prometheus settings")
        apply_condition = apply_task["when"]
        self.assertIn("item[1].value", apply_condition)
        self.assertIn("item[0].stdout", apply_condition)
        self.assertIn("is number", apply_condition)
        self.assertIn("is boolean", apply_condition)
        self.assertIn("| float", apply_condition)
        self.assertIn("| bool", apply_condition)
        self.assertNotIn("item.value", apply_condition)
        self.assertIn("item[1].name", apply_task["ansible.builtin.command"])
        self.assertIn("item[1].value", apply_task["ansible.builtin.command"])

        readback_task = next(task for task in self.observability if task.get("name") == "Require the effective MGR metrics settings")
        readback_condition = next(condition for condition in readback_task["ansible.builtin.assert"]["that"] if "item[1].value" in condition)
        self.assertIn("item[1].value", readback_condition)
        self.assertIn("item[0].stdout", readback_condition)
        self.assertIn("is number", readback_condition)
        self.assertIn("is boolean", readback_condition)
        self.assertIn("| float", readback_condition)
        self.assertIn("| bool", readback_condition)
        self.assertNotIn("ceph_observability_effective_settings.results[item.0]", readback_condition)

    def test_missing_false_setting_is_written_before_enablement(self):
        apply_task = next(task for task in self.observability if task.get("name") == "Apply changed MGR Prometheus settings")
        condition = apply_task["when"]
        self.assertIn("item[0].rc", condition)
        self.assertIn('item[0].stdout | trim == ""', condition)
        environment = Environment()
        environment.filters["bool"] = lambda value: value if isinstance(value, bool) else str(value).lower() in {"true", "yes", "on", "1"}
        template = environment.from_string("{% if " + condition + " %}write{% else %}skip{% endif %}")
        missing = template.render(item=[{"rc": 1, "stdout": ""}, {"name": "cache", "value": False}])
        present = template.render(item=[{"rc": 0, "stdout": "false"}, {"name": "cache", "value": False}])
        self.assertEqual(missing, "write")
        self.assertEqual(present, "skip")
        self.assertLess(self.observability_text.index("ceph config set mgr"), self.observability_text.index("ceph mgr module enable prometheus"))

    def test_no_duplicate_monitoring_or_host_restart_is_used(self):
        for prohibited in ["--skip-dashboard", "module enable dashboard", "ceph orch apply prometheus", "systemctl reboot", "shutdown"]:
            self.assertNotIn(prohibited, self.observability_text)
        self.assertNotIn("reboot", self.observability_text.lower())


if __name__ == "__main__":
    unittest.main()
