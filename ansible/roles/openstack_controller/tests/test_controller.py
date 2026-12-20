from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OpenstackControllerTest(unittest.TestCase):
    def test_focused_playbook_matches_current_management_onboarding(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks" / "openstack.yml").read_text())
        self.assertEqual(len(playbook), 1)
        self.assertEqual(playbook[0]["hosts"], "management:&current")
        self.assertEqual(playbook[0]["serial"], 1)
        self.assertEqual(playbook[0]["roles"], ["openstack_prerequisites", "openstack_controller"])

    def test_role_orchestrates_kolla_in_order_with_per_host_targeting(self):
        tasks = (ANSIBLE / "roles" / "openstack_controller" / "tasks" / "main.yml").read_text()
        actions = ["setup", "bootstrap", "prechecks", "deploy", "post-deploy"]
        positions = [tasks.index(f'"{{{{ openstack_controller_wrapper }}}}", "{action}"') for action in actions]
        self.assertEqual(positions, sorted(positions))
        self.assertLess(tasks.index("Restrict OVN"), tasks.index('"{{ openstack_controller_wrapper }}", "check"'))
        self.assertIn("H0ME_OPENSTACK_TARGET: \"{{ inventory_hostname }}\"", tasks)
        self.assertIn("delegate_to: localhost", tasks)
        self.assertIn("become: false", tasks)
        self.assertIn("ansible_connection: local", tasks)
        self.assertIn("ansible_become: false", tasks)
        self.assertIn("ansible_user: \"{{ lookup('env', 'USER') }}\"", tasks)
        self.assertIn("no_log: true", tasks)
        self.assertNotIn("mgmt-02", tasks)

    def test_ovn_listeners_are_management_only_and_ovs_manager_stays_unset(self):
        tasks = (ANSIBLE / "roles" / "openstack_controller" / "tasks" / "main.yml").read_text()
        tasks += (ANSIBLE / "roles" / "openstack_controller" / "defaults" / "main.yml").read_text()
        for expected in [
            "get-connection",
            "set-connection",
            "ptcp:{{ item.port }}:{{ openstack_controller_management_address }}",
            "ovn_nb_db",
            "ovn_sb_db",
            "openstack_controller_management_address",
            "get-manager",
            "stdout | trim == ''",
        ]:
            self.assertIn(expected, tasks)
        self.assertIn("not ansible_check_mode", tasks)


if __name__ == "__main__":
    unittest.main()
