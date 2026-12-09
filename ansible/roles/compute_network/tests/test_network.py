from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]


class ComputeNetworkConfigTest(unittest.TestCase):
    def test_compute_vlan_assignments(self):
        variables = yaml.safe_load((ROOT / "ansible/inventory/host_vars/cmp-01.yml").read_text())
        self.assertEqual(variables["compute_interface"], "enp1s0")
        self.assertEqual(variables["compute_switch_address"], "192.168.1.209")
        expected = {
            10: "192.168.1.211/24",
            20: "192.168.20.211/24",
            30: "192.168.30.211/24",
            50: "192.168.50.211/24",
        }
        self.assertEqual(variables["compute_vlans"], expected)

    def test_netplan_preserves_wifi_default_route(self):
        template = (ROOT / "ansible/roles/compute_network/templates/h0me-compute.yaml.j2").read_text()
        self.assertIn("accept-ra: false", template)
        self.assertIn("to: \"{{ compute_switch_address }}/32\"", template)
        self.assertNotIn("0.0.0.0/0", template)
        self.assertNotIn("nameservers:", template)
        self.assertNotIn("wlp2s0", template)

    def test_playbook_targets_only_current_compute_hosts(self):
        playbook = (ROOT / "ansible/playbooks/compute-network.yml").read_text()
        self.assertIn("hosts: compute:&current", playbook)
        self.assertNotIn("planned", playbook)


if __name__ == "__main__":
    unittest.main()
