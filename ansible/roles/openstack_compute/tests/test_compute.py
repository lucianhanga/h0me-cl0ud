from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OpenstackComputeTest(unittest.TestCase):
    def test_playbook_targets_current_compute_serially(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks" / "openstack-compute.yml").read_text())
        self.assertEqual(playbook[0]["hosts"], "compute:&current")
        self.assertEqual(playbook[0]["serial"], 1)
        self.assertEqual(playbook[0]["roles"], ["openstack_compute_assessment", "openstack_compute"])

    def test_role_runs_only_required_kolla_stages(self):
        tasks = (ANSIBLE / "roles" / "openstack_compute" / "tasks" / "main.yml").read_text()
        actions = ["setup", "bootstrap", "prechecks", "deploy", "check"]
        positions = [tasks.index(f'"{{{{ openstack_compute_wrapper }}}}", "{action}"') for action in actions]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("H0ME_OPENSTACK_TARGET: \"{{ inventory_hostname }}\"", tasks)
        self.assertIn("ansible_connection: local", tasks)
        self.assertIn("ansible_become: false", tasks)
        self.assertIn("no_log: true", tasks)
        self.assertNotIn("post-deploy", tasks)
        self.assertNotIn("init-runonce", tasks)
        self.assertNotIn("openstack server", tasks)


if __name__ == "__main__":
    unittest.main()
