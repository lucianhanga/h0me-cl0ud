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

    def observability_task(self, name):
        task = next((task for task in self.observability if task.get("name") == name), None)
        self.assertIsNotNone(task, f"Missing observability task: {name}")
        return task

    def test_exporter_defaults_and_ceph01_admin_path_are_preserved(self):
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
        apply_task = self.observability_task("Apply changed MGR Prometheus settings")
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

        readback_task = self.observability_task("Require the effective MGR metrics settings")
        readback_condition = next(condition for condition in readback_task["ansible.builtin.assert"]["that"] if "item[1].value" in condition)
        self.assertIn("item[1].value", readback_condition)
        self.assertIn("item[0].stdout", readback_condition)
        self.assertIn("is number", readback_condition)
        self.assertIn("is boolean", readback_condition)
        self.assertIn("| float", readback_condition)
        self.assertIn("| bool", readback_condition)
        self.assertNotIn("ceph_observability_effective_settings.results[item.0]", readback_condition)

    def test_missing_false_setting_is_written_before_enablement(self):
        apply_task = self.observability_task("Apply changed MGR Prometheus settings")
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

    def test_standby_modules_are_enabled_for_mgr_telemetry(self):
        setting = next((setting for setting in self.defaults["ceph_desired_settings"] if setting["name"] == "mgr_standby_modules"), None)
        self.assertEqual(setting, {
            "who": "mgr",
            "get_who": "mgr",
            "name": "mgr_standby_modules",
            "value": True,
        })
        bootstrap = yaml.safe_load((ROLE / "tasks/bootstrap.yml").read_text())
        apply = next(task for task in bootstrap if task.get("name") == "Apply desired Ceph settings")
        self.assertEqual(apply.get("register"), "ceph_applied_settings")

    def test_discovers_and_maps_every_mgr_daemon_to_its_exact_vlan10_address(self):
        discovery = self.observability_task("Read MGR daemons for Prometheus listeners")
        self.assertEqual(
            discovery["ansible.builtin.command"],
            "{{ ceph_cephadm_path }} shell -- ceph orch ps --daemon-type mgr --format json",
        )
        self.assertIs(discovery["changed_when"], False)

        build = self.observability_task("Build per-daemon MGR Prometheus listener settings")
        expression = build["ansible.builtin.set_fact"]["ceph_observability_mgr_daemon_settings"]
        environment = Environment()
        hostvars = {
            "ceph-01": {"ceph_observability_address": "192.168.10.13"},
            "ceph-02": {"ceph_observability_address": "192.168.10.14"},
            "ceph-03": {"ceph_observability_address": "192.168.10.15"},
        }
        for hostname, daemon_id, address in [
            ("ceph-01", "ceph-01.brblpu", "192.168.10.13"),
            ("ceph-02", "ceph-02.csnsgc", "192.168.10.14"),
            ("ceph-03", "ceph-03.mexzst", "192.168.10.15"),
        ]:
            with self.subTest(hostname=hostname):
                rendered = environment.from_string(expression).render(
                    ceph_observability_mgr_daemon_settings=[],
                    item={"hostname": hostname, "daemon_id": daemon_id},
                    hostvars=hostvars,
                )
                self.assertEqual(yaml.safe_load(rendered), [{
                    "name": f"mgr/prometheus/{daemon_id}/server_addr",
                    "value": address,
                    "hostname": hostname,
                }])

    def test_per_daemon_mapping_fails_closed_for_unreviewed_or_inconsistent_hosts(self):
        required = self.observability_task("Require reviewed management addresses for MGR listeners")
        conditions = required["ansible.builtin.assert"]["that"]
        self.assertIn("item.daemon_id | default('') | length > 0", conditions)
        self.assertIn("item.hostname in ceph_control_plane_hosts", conditions)
        self.assertIn("item.hostname in groups['current']", conditions)
        self.assertIn("hostvars[item.hostname]['ceph_observability_enabled'] | default(false) | bool", conditions)
        self.assertIn("hostvars[item.hostname]['ceph_observability_address'] | default('') | length > 0", conditions)
        self.assertIn("hostvars[item.hostname]['ceph_observability_address'] == (hostvars[item.hostname]['storage_vlans'][10] | split('/') | first)", conditions)

        exact = self.observability_task("Require exact running MGRs for Prometheus listeners")
        exact_conditions = exact["ansible.builtin.assert"]["that"]
        self.assertIn("ceph_observability_mgr_daemons.stdout | from_json | length == ceph_control_plane_counts.mgr", exact_conditions)
        self.assertIn("(ceph_observability_mgr_daemons.stdout | from_json | json_query('[].hostname') | sort) == (ceph_control_plane_hosts | sort)", exact_conditions)
        self.assertIn("ceph_observability_mgr_daemons.stdout | from_json | json_query('[].daemon_id') | unique | length == ceph_control_plane_counts.mgr", exact_conditions)
        self.assertIn("ceph_observability_mgr_daemons.stdout | from_json | json_query('[].status_desc') | unique | list == ['running']", exact_conditions)
        self.assertEqual(self.defaults["ceph_observability_desired_settings"][0], {
            "name": "server_addr",
            "value": "{{ ceph_observability_address }}",
        })

    def test_per_daemon_missing_failed_and_different_reads_are_written(self):
        read = self.observability_task("Read current per-daemon MGR Prometheus listener addresses")
        self.assertIs(read["changed_when"], False)
        self.assertIs(read["failed_when"], False)
        self.assertIn("ceph config get mgr {{ item.name }}", read["ansible.builtin.command"])

        apply = self.observability_task("Apply changed per-daemon MGR Prometheus listener addresses")
        self.assertIn("ceph config set mgr {{ item[1].name }} {{ item[1].value }}", apply["ansible.builtin.command"])
        environment = Environment()
        template = environment.from_string("{% if " + apply["when"] + " %}write{% else %}skip{% endif %}")
        desired = {"name": "mgr/prometheus/ceph-02.csnsgc/server_addr", "value": "192.168.10.14"}
        for name, current, expected in [
            ("failed", {"rc": 1, "stdout": "read failed"}, "write"),
            ("missing", {"rc": 0, "stdout": ""}, "write"),
            ("different", {"rc": 0, "stdout": "192.168.10.13"}, "write"),
            ("converged", {"rc": 0, "stdout": "192.168.10.14\n"}, "skip"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(template.render(item=[current, desired]), expected)

        readback = self.observability_task("Require effective per-daemon MGR Prometheus listener addresses")
        self.assertIn("item[0].rc | int == 0", readback["ansible.builtin.assert"]["that"])
        self.assertIn("item[0].stdout | trim | length > 0", readback["ansible.builtin.assert"]["that"])
        self.assertIn("item[0].stdout | trim == item[1].value", readback["ansible.builtin.assert"]["that"])

    def test_per_daemon_changes_trigger_restart_and_converged_settings_are_stable(self):
        restart = self.observability_task("Record whether the MGR module needs a restart")
        expression = restart["ansible.builtin.set_fact"]["ceph_observability_restart"]
        self.assertIn("ceph_observability_settings.results", expression)
        self.assertIn("ceph_observability_listener_settings.results", expression)
        self.assertIn("ceph_applied_settings.results", expression)
        self.assertIn("item.name", expression)
        self.assertIn("mgr_standby_modules", expression)
        environment = Environment()
        template = environment.from_string(expression)
        for name, listener_changed, standby_changed, expected in [
            ("converged", False, False, "False"),
            ("listener changed", True, False, "True"),
            ("standby modules changed", False, True, "True"),
        ]:
            with self.subTest(name=name):
                rendered = template.render(
                    ceph_observability_module_enable={"skipped": True},
                    ceph_observability_settings={"results": [{"changed": False}]},
                    ceph_observability_listener_settings={"results": [{"changed": listener_changed}]},
                    ceph_applied_settings={"results": [{"changed": standby_changed, "item": {"name": "mgr_standby_modules"}}]},
                )
                self.assertEqual(rendered, expected)

        probe = self.observability_task("Read Ceph MGR metrics from every current manager")
        self.assertEqual(probe["loop"], "{{ ceph_observability_mgr_daemon_settings }}")
        self.assertIn("http://{{ item.value }}:{{ ceph_observability_port }}/metrics", probe["ansible.builtin.uri"]["url"])

    def test_no_duplicate_monitoring_or_host_restart_is_used(self):
        for prohibited in ["--skip-dashboard", "module enable dashboard", "ceph orch apply prometheus", "systemctl reboot", "shutdown"]:
            self.assertNotIn(prohibited, self.observability_text)
        self.assertNotIn("reboot", self.observability_text.lower())


if __name__ == "__main__":
    unittest.main()
