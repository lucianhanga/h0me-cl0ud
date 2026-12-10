from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class SwitchBackupRecoveryTest(unittest.TestCase):
    def test_private_backup_directory_and_modes(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/routeros_backup/defaults/main.yml").read_text())
        self.assertIn(".superpowers/switch-backups", defaults["routeros_backup_directory"])
        tasks = (ANSIBLE / "roles/routeros_backup/tasks/main.yml").read_text()
        self.assertIn('mode: "0700"', tasks)
        self.assertIn('mode: "0600"', tasks)

    def test_default_recovery_is_non_destructive_dry_run(self):
        tasks = (ANSIBLE / "roles/routeros_backup/tasks/main.yml").read_text()
        self.assertIn("dry-run=yes", tasks)
        for forbidden in ["reset-configuration", "/system/reboot", "backup/load", "skip-backup"]:
            self.assertNotIn(forbidden, tasks)

    def test_secrets_and_private_output_are_hidden(self):
        tasks = (ANSIBLE / "roles/routeros_backup/tasks/main.yml").read_text()
        self.assertIn("H0ME_SWITCH_BACKUP_PASSWORD", tasks)
        self.assertIn("no_log: true", tasks)
        self.assertNotIn("show-sensitive", tasks)

    def test_planned_switches_are_not_backed_up(self):
        playbook = (ANSIBLE / "playbooks/switch-backup.yml").read_text()
        self.assertIn('when: deployment_status == "current"', playbook)
        self.assertNotIn("planned", playbook)


if __name__ == "__main__":
    unittest.main()
