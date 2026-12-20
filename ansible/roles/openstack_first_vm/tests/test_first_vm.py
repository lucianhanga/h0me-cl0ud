from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OpenstackFirstVmTest(unittest.TestCase):
    def test_playbook_targets_management_and_local_acceptance(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks" / "openstack-first-vm.yml").read_text())
        self.assertEqual(playbook[0]["hosts"], "management:&current")
        self.assertEqual(playbook[0]["serial"], 1)
        self.assertEqual(playbook[0]["roles"], ["openstack_first_vm"])
        tasks = (ANSIBLE / "roles" / "openstack_first_vm" / "tasks" / "main.yml").read_text()
        self.assertIn("openstack-first-vm.rb", tasks)
        self.assertIn("ansible_connection: local", tasks)
        self.assertIn("ansible_become: false", tasks)
        self.assertNotIn("vm-reboot", tasks)
        self.assertNotIn("vm-recover", tasks)
        self.assertNotIn("server delete", tasks)
        self.assertNotIn("shutdown", tasks)


if __name__ == "__main__":
    unittest.main()
