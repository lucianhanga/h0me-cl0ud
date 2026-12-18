from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"
ROLE = ANSIBLE / "roles" / "common"
UNSUPPORTED_CONDITION = "not common_openipmi_supported | bool"


def task_named(tasks, name):
    return next((task for task in tasks if task.get("name") == name), {})


class CommonServiceTest(unittest.TestCase):
    def setUp(self):
        self.defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())

    def test_openipmi_management_is_disabled_only_by_explicit_host_opt_out(self):
        self.assertIs(self.defaults.get("common_openipmi_supported"), True)

        for hostname in ["mgmt-01", "cmp-01", "ceph-01", "ceph-02", "ceph-03"]:
            with self.subTest(hostname=hostname):
                variables = yaml.safe_load((ANSIBLE / f"inventory/host_vars/{hostname}.yml").read_text())
                self.assertIs(variables.get("common_openipmi_supported"), False)

    def test_unsupported_openipmi_is_masked_even_when_the_unit_is_not_installed(self):
        mask = task_named(self.tasks, "Mask unsupported openipmi service")

        self.assertEqual(mask.get("ansible.builtin.systemd"), {
            "name": "openipmi.service",
            "masked": True,
        })
        self.assertEqual(mask.get("when"), UNSUPPORTED_CONDITION)

    def test_installed_unsupported_openipmi_is_stopped_and_its_failure_is_cleared(self):
        stop = task_named(self.tasks, "Stop unsupported openipmi service")
        read = task_named(self.tasks, "Read unsupported openipmi failure")
        reset = task_named(self.tasks, "Clear the unsupported openipmi failure")

        self.assertEqual(stop.get("ansible.builtin.systemd"), {
            "name": "openipmi.service",
            "state": "stopped",
            "masked": True,
        })
        self.assertEqual(stop.get("when"), [
            UNSUPPORTED_CONDITION,
            "'openipmi.service' in ansible_facts.services",
        ])
        self.assertEqual(read.get("ansible.builtin.command"), (
            "systemctl show openipmi.service --property=ActiveState --property=Result"
        ))
        self.assertIs(read.get("changed_when"), False)
        self.assertEqual(read.get("when"), [
            UNSUPPORTED_CONDITION,
            "'openipmi.service' in ansible_facts.services",
        ])
        self.assertEqual(reset.get("ansible.builtin.command"), "systemctl reset-failed openipmi.service")
        self.assertIs(reset.get("changed_when"), False)
        self.assertEqual(reset.get("when"), [
            UNSUPPORTED_CONDITION,
            "'openipmi.service' in ansible_facts.services",
            "'ActiveState=failed' in common_openipmi_failure.stdout_lines",
        ])

    def test_audit_role_defaults_do_not_override_host_hardware_review(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks/audit.yml").read_text())
        common_play = next(play for play in playbook if play.get("name") == "Audit common host and monitoring features")
        include = task_named(common_play["tasks"], "Run the common feature audit")

        self.assertNotIn("vars_files", common_play)
        self.assertEqual(include.get("ansible.builtin.include_role"), {
            "name": "common",
            "tasks_from": "audit",
        })

    def test_audit_verifies_unsupported_openipmi_is_inactive_masked_and_not_failed(self):
        audit = yaml.safe_load((ROLE / "tasks/audit.yml").read_text())
        read = task_named(audit, "Read unsupported openipmi service state")
        check = task_named(audit, "Check unsupported openipmi service state")
        assertions = check.get("ansible.builtin.assert", {}).get("that", [])

        self.assertEqual(read.get("ansible.builtin.command"), (
            "systemctl show openipmi.service --property=ActiveState "
            "--property=SubState --property=UnitFileState --property=Result"
        ))
        self.assertIs(read.get("changed_when"), False)
        self.assertEqual(read.get("when"), UNSUPPORTED_CONDITION)
        self.assertIn("'ActiveState=inactive' in common_openipmi_state.stdout_lines", assertions)
        self.assertIn("'UnitFileState=masked' in common_openipmi_state.stdout_lines", assertions)
        self.assertIn("'Result=success' in common_openipmi_state.stdout_lines", assertions)
        self.assertEqual(check.get("when"), UNSUPPORTED_CONDITION)


if __name__ == "__main__":
    unittest.main()
