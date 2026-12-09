from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]


def load_yaml(relative_path):
    return yaml.safe_load((ROOT / relative_path).read_text())


class WiredManagementConfigTest(unittest.TestCase):
    def test_host_assignment(self):
        variables = load_yaml("ansible/inventory/host_vars/mgmt-01.yml")
        self.assertEqual(variables["wired_management_interface"], "enp2s0")
        self.assertEqual(variables["wired_management_vlan_id"], 10)
        self.assertEqual(variables["wired_management_address"], "192.168.1.210/24")

    def test_netplan_preserves_wifi_routing(self):
        variables = load_yaml("ansible/inventory/host_vars/mgmt-01.yml")
        template = (ROOT / "ansible/roles/wired_management/templates/h0me-wired.yaml.j2").read_text()
        self.assertIn("accept-ra: false", template)
        self.assertIn("id: {{ wired_management_vlan_id }}", template)
        self.assertIn("link: {{ wired_management_interface }}", template)
        self.assertIn("to: \"{{ wired_management_switch_address }}/32\"", template)
        self.assertNotIn("0.0.0.0/0", template)
        self.assertNotIn("nameservers:", template)
        self.assertNotIn("wlp3s0", template)

    def test_playbook_targets_only_current_management_hosts(self):
        playbook = (ROOT / "ansible/playbooks/wired-management.yml").read_text()
        self.assertIn("hosts: management:&current", playbook)
        self.assertNotIn("planned", playbook)


if __name__ == "__main__":
    unittest.main()
