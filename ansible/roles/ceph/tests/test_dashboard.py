from pathlib import Path
import unittest

import yaml
from jinja2 import Environment


ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / "ansible/roles/ceph"


class CephDashboardTest(unittest.TestCase):
    def setUp(self):
        self.defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.main = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
        path = ROLE / "tasks/dashboard.yml"
        self.dashboard = yaml.safe_load(path.read_text()) if path.exists() else []
        self.dashboard_text = path.read_text() if path.exists() else ""
        credentials_path = ROLE / "tasks/dashboard_credentials.yml"
        self.credentials = yaml.safe_load(credentials_path.read_text()) if credentials_path.exists() else []
        self.credentials_text = credentials_path.read_text() if credentials_path.exists() else ""

    def dashboard_task(self, name):
        task = next((task for task in self.dashboard if task.get("name") == name), None)
        self.assertIsNotNone(task, f"Missing dashboard task: {name}")
        return task

    def credential_task(self, name):
        task = next((task for task in self.credentials if task.get("name") == name), None)
        self.assertIsNotNone(task, f"Missing dashboard credential task: {name}")
        return task

    def render_condition(self, condition, **variables):
        environment = Environment()
        environment.filters["bool"] = lambda value: value if isinstance(value, bool) else str(value).lower() in {"true", "yes", "on", "1"}
        if isinstance(condition, list):
            condition = " and ".join(f"({entry})" for entry in condition)
        template = environment.from_string("{% if " + condition + " %}write{% else %}skip{% endif %}")
        return template.render(**variables)

    def test_dashboard_is_disabled_by_default_and_only_ceph01_opts_in(self):
        self.assertIs(self.defaults.get("ceph_dashboard_enabled"), False)
        self.assertEqual(self.defaults.get("ceph_dashboard_address"), "192.168.10.13")
        self.assertEqual(self.defaults.get("ceph_dashboard_port"), 8443)
        for hostname in ["ceph-01", "ceph-02", "ceph-03"]:
            host = yaml.safe_load((ROOT / f"ansible/inventory/host_vars/{hostname}.yml").read_text())
            self.assertIs(host.get("ceph_dashboard_enabled", False), hostname == "ceph-01")

        include = next((task for task in self.main if task.get("name") == "Configure Ceph dashboard"), {})
        self.assertEqual(include.get("ansible.builtin.include_tasks"), "dashboard.yml")
        self.assertEqual(include.get("when"), [
            "ceph_dashboard_enabled | bool",
            'inventory_hostname == "ceph-01"',
        ])

    def test_shared_settings_require_tls_standby_errors_and_exact_port(self):
        self.assertEqual(self.defaults.get("ceph_dashboard_desired_settings"), [
            {"name": "server_addr", "value": "{{ ceph_dashboard_address }}"},
            {"name": "server_port", "value": "{{ ceph_dashboard_port }}"},
            {"name": "ssl", "value": True},
            {"name": "standby_behaviour", "value": "error"},
            {"name": "standby_error_status_code", "value": 503},
        ])
        self.assertEqual(self.defaults.get("ceph_dashboard_desired_audit_settings"), [
            {"name": "enabled", "get": "get-audit-api-enabled", "set": "set-audit-api-enabled", "value": True},
            {"name": "log_payload", "get": "get-audit-api-log-payload", "set": "set-audit-api-log-payload", "value": False},
        ])

    def test_discovers_and_maps_every_mgr_to_its_exact_vlan10_address(self):
        discovery = self.dashboard_task("Read MGR daemons for dashboard listeners")
        self.assertEqual(
            discovery["ansible.builtin.command"],
            "{{ ceph_cephadm_path }} shell -- ceph orch ps --daemon-type mgr --format json",
        )
        self.assertIs(discovery["changed_when"], False)

        build = self.dashboard_task("Build per-daemon MGR dashboard listener settings")
        expression = build["ansible.builtin.set_fact"]["ceph_dashboard_mgr_daemon_settings"]
        environment = Environment()
        environment.filters["split"] = lambda value, separator: value.split(separator)
        hostvars = {
            "ceph-01": {"storage_vlans": {10: "192.168.10.13/24"}},
            "ceph-02": {"storage_vlans": {10: "192.168.10.14/24"}},
            "ceph-03": {"storage_vlans": {10: "192.168.10.15/24"}},
        }
        for hostname, daemon_id, address in [
            ("ceph-01", "ceph-01.brblpu", "192.168.10.13"),
            ("ceph-02", "ceph-02.csnsgc", "192.168.10.14"),
            ("ceph-03", "ceph-03.mexzst", "192.168.10.15"),
        ]:
            with self.subTest(hostname=hostname):
                rendered = environment.from_string(expression).render(
                    ceph_dashboard_mgr_daemon_settings=[],
                    item={"hostname": hostname, "daemon_id": daemon_id},
                    hostvars=hostvars,
                )
                self.assertEqual(yaml.safe_load(rendered), [{
                    "name": f"mgr/dashboard/{daemon_id}/server_addr",
                    "value": address,
                    "hostname": hostname,
                }])

    def test_mapping_fails_closed_for_unknown_or_inconsistent_mgrs(self):
        exact = self.dashboard_task("Require exact running MGRs for dashboard listeners")
        conditions = exact["ansible.builtin.assert"]["that"]
        self.assertIn("ceph_dashboard_mgr_daemons.stdout | from_json | length == ceph_control_plane_counts.mgr", conditions)
        self.assertIn("(ceph_dashboard_mgr_daemons.stdout | from_json | json_query('[].hostname') | sort) == (ceph_control_plane_hosts | sort)", conditions)
        self.assertIn("ceph_dashboard_mgr_daemons.stdout | from_json | json_query('[].daemon_id') | unique | length == ceph_control_plane_counts.mgr", conditions)
        self.assertIn("ceph_dashboard_mgr_daemons.stdout | from_json | json_query('[].status_desc') | unique | list == ['running']", conditions)

        reviewed = self.dashboard_task("Require reviewed management addresses for dashboard listeners")
        conditions = reviewed["ansible.builtin.assert"]["that"]
        self.assertIn("item.daemon_id | default('') | length > 0", conditions)
        self.assertIn("item.hostname in ceph_control_plane_hosts", conditions)
        self.assertIn("item.hostname in groups['current']", conditions)
        self.assertIn("hostvars[item.hostname]['storage_vlans'][10] | default('') | length > 0", conditions)

    def test_global_and_per_daemon_failed_empty_or_different_reads_force_writes(self):
        global_apply = self.dashboard_task("Apply changed MGR dashboard settings")
        condition = global_apply["when"]
        for fragment in ["item[0].rc", 'item[0].stdout | trim == ""', "is boolean", "is number", "| bool", "| float", "item[1].value"]:
            self.assertIn(fragment, condition)
        for name, current, desired, expected in [
            ("failed", {"rc": 1, "stdout": "read failed"}, {"name": "ssl", "value": True}, "write"),
            ("empty false", {"rc": 0, "stdout": ""}, {"name": "ssl", "value": False}, "write"),
            ("converged number", {"rc": 0, "stdout": "8443.0\n"}, {"name": "server_port", "value": 8443}, "skip"),
            ("different string", {"rc": 0, "stdout": "redirect"}, {"name": "standby_behaviour", "value": "error"}, "write"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.render_condition(condition, item=[current, desired]), expected)

        listener_read = self.dashboard_task("Read current per-daemon MGR dashboard listener addresses")
        self.assertIs(listener_read["changed_when"], False)
        self.assertIs(listener_read["failed_when"], False)
        listener_apply = self.dashboard_task("Apply changed per-daemon MGR dashboard listener addresses")
        desired = {"name": "mgr/dashboard/ceph-02.csnsgc/server_addr", "value": "192.168.10.14"}
        for name, current, expected in [
            ("failed", {"rc": 1, "stdout": "read failed"}, "write"),
            ("empty", {"rc": 0, "stdout": ""}, "write"),
            ("different", {"rc": 0, "stdout": "192.168.10.13"}, "write"),
            ("converged", {"rc": 0, "stdout": "192.168.10.14\n"}, "skip"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.render_condition(listener_apply["when"], item=[current, desired]), expected)

    def test_settings_precede_enablement_and_module_commands_follow_it(self):
        text = self.dashboard_text
        self.assertIn("ceph mgr module enable dashboard", text)
        enable = text.index("ceph mgr module enable dashboard")
        self.assertLess(text.index("ceph config set mgr"), enable)
        for required in [
            "ceph dashboard create-self-signed-cert",
            "ceph config-key get mgr/dashboard/crt",
            "ceph config-key get mgr/dashboard/key",
            "get-audit-api-enabled",
            "get-audit-api-log-payload",
            "set-audit-api-enabled",
            "set-audit-api-log-payload",
        ]:
            with self.subTest(required=required):
                source = str(self.defaults) + text
                self.assertIn(required, source)
                if required in text:
                    self.assertGreater(text.index(required), enable)
        self.assertLess(text.index("Read current MGR dashboard settings"), text.index("Apply changed MGR dashboard settings"))
        self.assertLess(text.index("Read current dashboard audit settings"), text.index("Apply changed dashboard audit settings"))

    def test_certificate_is_generated_only_when_certificate_or_key_is_absent(self):
        certificate = self.dashboard_task("Read dashboard TLS certificate")
        private_key = self.dashboard_task("Read dashboard TLS private key")
        create = self.dashboard_task("Create self-signed dashboard certificate")
        for task in [certificate, private_key, create]:
            self.assertIs(task.get("no_log"), True)
        self.assertIs(certificate["failed_when"], False)
        self.assertIs(private_key["failed_when"], False)
        for name, cert, key, expected in [
            ("both absent", {"rc": 1, "stdout": ""}, {"rc": 1, "stdout": ""}, "write"),
            ("key absent", {"rc": 0, "stdout": "certificate"}, {"rc": 0, "stdout": ""}, "write"),
            ("certificate read failed", {"rc": 1, "stdout": "error"}, {"rc": 0, "stdout": "key"}, "write"),
            ("both present", {"rc": 0, "stdout": "certificate"}, {"rc": 0, "stdout": "key"}, "skip"),
        ]:
            with self.subTest(name=name):
                rendered = self.render_condition(
                    create["when"],
                    ceph_dashboard_certificate=cert,
                    ceph_dashboard_private_key=key,
                )
                self.assertEqual(rendered, expected)

    def test_audit_failed_empty_and_false_reads_are_handled_and_read_back(self):
        read = self.dashboard_task("Read current dashboard audit settings")
        readback_command = self.dashboard_task("Read back effective dashboard audit settings")["ansible.builtin.command"]
        for command in [read["ansible.builtin.command"], readback_command]:
            self.assertIn("item['get']", command)
            self.assertNotIn("item.get", command)
        self.assertIs(read["failed_when"], False)
        apply = self.dashboard_task("Apply changed dashboard audit settings")
        desired = {"name": "log_payload", "set": "set-audit-api-log-payload", "value": False}
        for name, current, expected in [
            ("failed", {"rc": 1, "stdout": "read failed"}, "write"),
            ("empty", {"rc": 0, "stdout": ""}, "write"),
            ("different", {"rc": 0, "stdout": "true"}, "write"),
            ("converged false", {"rc": 0, "stdout": "false\n"}, "skip"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.render_condition(apply["when"], item=[current, desired]), expected)
        readback = self.dashboard_task("Require effective dashboard audit settings")
        self.assertIn("item[0].rc | int == 0", readback["ansible.builtin.assert"]["that"])
        self.assertIn("item[0].stdout | trim | length > 0", readback["ansible.builtin.assert"]["that"])

    def test_only_dashboard_module_restarts_for_changes_and_all_settings_are_read_back(self):
        restart = self.dashboard_task("Record whether the dashboard module needs a restart")
        expression = restart["ansible.builtin.set_fact"]["ceph_dashboard_restart"]
        for register in [
            "ceph_dashboard_settings.results",
            "ceph_dashboard_listener_settings.results",
            "ceph_dashboard_audit_changes.results",
            "ceph_dashboard_certificate_create.changed",
        ]:
            self.assertIn(register, expression)
        environment = Environment()
        template = environment.from_string(expression)
        for name, skipped, listener_changed, expected in [
            ("initial enable", False, True, "False"),
            ("converged", True, False, "False"),
            ("listener changed", True, True, "True"),
        ]:
            with self.subTest(name=name):
                rendered = template.render(
                    ceph_dashboard_module_enable={"skipped": skipped},
                    ceph_dashboard_settings={"results": [{"changed": False}]},
                    ceph_dashboard_listener_settings={"results": [{"changed": listener_changed}]},
                    ceph_dashboard_audit_changes={"results": [{"changed": False}]},
                    ceph_dashboard_certificate_create={"skipped": True, "changed": False},
                )
                self.assertEqual(rendered, expected)
        self.assertIn("ceph mgr module disable dashboard", self.dashboard_text)
        self.assertNotIn("module disable prometheus", self.dashboard_text)
        self.assertNotIn("module enable prometheus", self.dashboard_text)
        for name in [
            "Require effective MGR dashboard settings",
            "Require effective per-daemon MGR dashboard listener addresses",
            "Require effective dashboard audit settings",
            "Require dashboard TLS certificate and key",
        ]:
            self.dashboard_task(name)

    def test_password_is_generated_once_in_the_persistent_private_archive(self):
        self.assertEqual(self.defaults.get("ceph_dashboard_admin_user"), "admin")
        self.assertEqual(
            self.defaults.get("ceph_dashboard_admin_password_file"),
            "{{ h0me_cloud_private_root }}/credentials/ceph-dashboard-admin-password",
        )
        self.assertEqual(
            self.defaults.get("ceph_dashboard_remote_admin_password_file"),
            "{{ ceph_config_directory }}/ceph-dashboard-admin-password",
        )

        directory = self.credential_task("Create the private dashboard credentials directory")
        self.assertEqual(directory["ansible.builtin.file"]["path"], "{{ ceph_dashboard_admin_password_file | dirname }}")
        self.assertEqual(directory["ansible.builtin.file"]["mode"], "0700")
        self.assertEqual(directory["delegate_to"], "localhost")
        self.assertIs(directory["become"], False)
        self.assertIs(directory.get("vars", {}).get("ansible_become"), False)

        generate = self.credential_task("Generate and protect the dashboard admin password")
        copy = generate["ansible.builtin.copy"]
        self.assertEqual(copy["dest"], "{{ ceph_dashboard_admin_password_file }}")
        self.assertEqual(copy["mode"], "0600")
        self.assertIn("lookup('ansible.builtin.password', ceph_dashboard_admin_password_file, length=32)", copy["content"])
        self.assertNotIn("'length=32'", copy["content"])
        self.assertEqual(generate["delegate_to"], "localhost")
        self.assertIs(generate["become"], False)
        self.assertIs(generate.get("vars", {}).get("ansible_become"), False)
        self.assertIs(generate["no_log"], True)

        remote = self.credential_task("Copy the protected dashboard admin password to ceph-01")
        self.assertEqual(remote["ansible.builtin.copy"]["src"], "{{ ceph_dashboard_admin_password_file }}")
        self.assertEqual(remote["ansible.builtin.copy"]["dest"], "{{ ceph_dashboard_remote_admin_password_file }}")
        self.assertEqual(remote["ansible.builtin.copy"]["owner"], "root")
        self.assertEqual(remote["ansible.builtin.copy"]["group"], "root")
        self.assertEqual(remote["ansible.builtin.copy"]["mode"], "0600")
        self.assertIs(remote["no_log"], True)

    def test_admin_is_created_only_when_absent_and_never_reset_on_read_errors(self):
        show = self.credential_task("Read the dashboard admin account")
        self.assertEqual(
            show["ansible.builtin.command"],
            "{{ ceph_cephadm_path }} shell -- ceph dashboard ac-user-show {{ ceph_dashboard_admin_user }}",
        )
        self.assertIs(show["changed_when"], False)
        self.assertIs(show["failed_when"], False)
        self.assertIs(show["no_log"], True)

        create = self.credential_task("Create the dashboard admin account when absent")
        self.assertEqual(
            create["ansible.builtin.command"],
            "{{ ceph_cephadm_path }} shell --mount {{ ceph_dashboard_remote_admin_password_file }}:{{ ceph_dashboard_remote_admin_password_file }} -- ceph dashboard set-login-credentials {{ ceph_dashboard_admin_user }} -i {{ ceph_dashboard_remote_admin_password_file }}",
        )
        self.assertIs(create["no_log"], True)
        for name, account, expected in [
            ("absent", {"rc": 1, "stdout": "", "stderr": "Error ENOENT: User 'admin' does not exist"}, "write"),
            ("existing", {"rc": 0, "stdout": "{}", "stderr": ""}, "skip"),
            ("read failure", {"rc": 2, "stdout": "", "stderr": "connection refused"}, "skip"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.render_condition(create["when"], ceph_dashboard_admin_account=account), expected)
        self.assertLess(self.credentials_text.index("ac-user-show"), self.credentials_text.index("set-login-credentials"))
        for prohibited in ["ac-user-set-password", "ac-user-update", "set-password"]:
            self.assertNotIn(prohibited, self.credentials_text)

    def test_password_precedes_enablement_and_account_is_finalized_after(self):
        prepare = self.dashboard_task("Prepare protected dashboard credentials")
        finalize = self.dashboard_task("Finalize protected dashboard credentials")
        self.assertEqual(prepare["ansible.builtin.include_tasks"], "dashboard_credentials.yml")
        self.assertEqual(finalize["ansible.builtin.include_tasks"], "dashboard_credentials.yml")
        self.assertIs(prepare["vars"]["ceph_dashboard_credentials_prepare"], True)
        self.assertIs(finalize["vars"]["ceph_dashboard_credentials_prepare"], False)
        enable = self.dashboard_text.index("ceph mgr module enable dashboard")
        self.assertLess(self.dashboard_text.index("Prepare protected dashboard credentials"), enable)
        self.assertGreater(self.dashboard_text.index("Finalize protected dashboard credentials"), enable)
        for name in [
            "Create the private dashboard credentials directory",
            "Generate and protect the dashboard admin password",
            "Copy the protected dashboard admin password to ceph-01",
        ]:
            self.assertEqual(self.credential_task(name)["when"], "ceph_dashboard_credentials_prepare | bool")
        for name in [
            "Read the dashboard admin account",
            "Create the dashboard admin account when absent",
            "Read back the dashboard admin account",
            "Require the dashboard admin account",
        ]:
            condition = self.credential_task(name)["when"]
            self.assertIn("not ceph_dashboard_credentials_prepare | bool", condition if isinstance(condition, list) else [condition])

        readback = self.credential_task("Read back the dashboard admin account")
        self.assertIn("ac-user-show {{ ceph_dashboard_admin_user }}", readback["ansible.builtin.command"])
        self.assertIs(readback["changed_when"], False)
        self.assertIs(readback["no_log"], True)
        require = self.credential_task("Require the dashboard admin account")
        self.assertIn("ceph_dashboard_admin_account_readback.rc | int == 0", require["ansible.builtin.assert"]["that"])

    def test_credentials_are_never_printed_or_copied_into_the_repository(self):
        self.assertNotIn(str(ROOT), self.credentials_text)
        for task in self.credentials:
            command = str(task.get("ansible.builtin.command", ""))
            for prohibited in ["cat ", "echo ", "printf ", "lookup('ansible.builtin.password'"]:
                self.assertNotIn(prohibited, command)
        source = str(self.defaults) + self.dashboard_text + self.credentials_text
        for prohibited in ["ceph orch apply prometheus", "systemctl reboot", "shutdown", "firewall", "rbd ", "osd pool"]:
            self.assertNotIn(prohibited, source)

    def test_no_unreviewed_listener_credentials_monitoring_or_destructive_operation(self):
        source = str(self.defaults) + self.dashboard_text
        for prohibited in [
            "0.0.0.0",
            "192.168.1.",
            "set-login-credentials",
            "ac-user-",
            "ceph orch apply prometheus",
            "systemctl reboot",
            "shutdown",
            "firewall",
            "rbd ",
            "osd pool",
        ]:
            self.assertNotIn(prohibited, source)
        self.assertNotIn("reboot", self.dashboard_text.lower())


if __name__ == "__main__":
    unittest.main()
