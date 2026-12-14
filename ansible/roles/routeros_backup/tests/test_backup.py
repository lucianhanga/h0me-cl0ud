from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class SwitchBackupRecoveryTest(unittest.TestCase):
    def test_private_backup_directory_and_modes(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/routeros_backup/defaults/main.yml").read_text())
        self.assertEqual("{{ h0me_cloud_private_root }}/switch-backups", defaults["routeros_backup_directory"])
        self.assertEqual("{{ h0me_cloud_private_root }}/known-hosts/routeros", defaults["routeros_backup_known_hosts"])
        self.assertEqual("{{ h0me_cloud_ssh_private_key }}", defaults["routeros_backup_ssh_private_key"])
        all_variables = (ANSIBLE / "inventory/group_vars/all.yml").read_text()
        self.assertIn("H0ME_CLOUD_PRIVATE_ROOT", all_variables)
        self.assertIn("H0ME_CLOUD_SSH_PRIVATE_KEY", all_variables)
        self.assertNotIn(".superpowers", str(defaults))
        switches = yaml.safe_load((ANSIBLE / "inventory/group_vars/switches.yml").read_text())
        self.assertEqual("{{ h0me_cloud_private_root }}/certificates/ca-v2.crt", switches["routeros_api_ca_path"])
        tasks = (ANSIBLE / "roles/routeros_backup/tasks/main.yml").read_text()
        self.assertIn('mode: "0700"', tasks)
        self.assertIn('mode: "0600"', tasks)

    def test_default_recovery_is_non_destructive_import_dry_run(self):
        tasks = (ANSIBLE / "roles/routeros_backup/tasks/main.yml").read_text()
        self.assertIn("'/import file-name='", tasks)
        self.assertIn(" verbose=yes dry-run'", tasks)
        self.assertIn("routeros_backup_dry_run.rc != 0", tasks)
        self.assertIn("routeros_backup_dry_run.stderr | trim != ''", tasks)
        self.assertIn("'No syntax errors found in the import file'", tasks)
        self.assertIn("routeros_backup_dry_run.stdout | trim | split('\\n') | last !=", tasks)
        self.assertNotIn("'No syntax errors found' not in routeros_backup_dry_run.stdout", tasks)
        self.assertNotIn(":parse", tasks)
        for forbidden in ["reset-configuration", "/system/reboot", "backup/load", "skip-backup"]:
            self.assertNotIn(forbidden, tasks)

    def test_backup_password_uses_stdin_and_hex_only(self):
        tasks = yaml.safe_load((ANSIBLE / "roles/routeros_backup/tasks/main.yml").read_text())
        create = next(task for task in tasks[1]["block"] if task["name"] == "Create an AES-encrypted binary backup")
        self.assertIn("password={{ routeros_backup_password }}", create["ansible.builtin.command"]["stdin"])
        self.assertNotIn("routeros_backup_password", str(create["ansible.builtin.command"]["argv"]))
        self.assertIn("routeros_backup_password is match('^[0-9a-f]+$')", tasks[0]["ansible.builtin.assert"]["that"])

    def test_switch_side_cleanup_is_verified_before_success(self):
        tasks = (ANSIBLE / "roles/routeros_backup/tasks/main.yml").read_text()
        self.assertIn("/file/print where name=", tasks)
        self.assertIn("routeros_backup_cleanup.rc != 0", tasks)
        self.assertIn("routeros_backup_cleanup.stdout | trim != ''", tasks)
        self.assertIn("routeros_backup_cleanup.stderr | trim != ''", tasks)
        self.assertNotIn("failed_when: false", tasks)
        self.assertGreater(tasks.index("Report the private backup result"), tasks.index("Verify switch-side temporary files are absent"))

    def test_secrets_and_private_output_are_hidden(self):
        tasks = (ANSIBLE / "roles/routeros_backup/tasks/main.yml").read_text()
        self.assertIn("H0ME_SWITCH_BACKUP_PASSWORD", tasks)
        self.assertIn("no_log: true", tasks)
        self.assertNotIn("show-sensitive", tasks)

    def test_planned_switches_are_not_backed_up(self):
        playbook = (ANSIBLE / "playbooks/switch-backup.yml").read_text()
        self.assertIn('when: deployment_status == "current"', playbook)
        self.assertNotIn("planned", playbook)

    def test_binary_restore_prompts_for_the_password(self):
        docs = (ROOT / "docs/switch-backup-recovery.md").read_text()
        self.assertIn("/system/backup/load name=<name>.backup\n", docs)
        self.assertNotIn("/system/backup/load name=<name>.backup password=", docs)


if __name__ == "__main__":
    unittest.main()
