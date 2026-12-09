from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]


class StorageNetworkConfigTest(unittest.TestCase):
    def test_storage_vlan_assignments(self):
        variables = yaml.safe_load((ROOT / "ansible/inventory/host_vars/ceph-01.yml").read_text())
        self.assertEqual(variables["storage_interface"], "enp2s0")
        self.assertEqual(variables["storage_switch_address"], "192.168.1.209")
        expected = {
            10: "192.168.1.212/24",
            30: "192.168.30.212/24",
            40: "192.168.40.212/24",
        }
        self.assertEqual(variables["storage_vlans"], expected)

    def test_netplan_preserves_wifi_default_route(self):
        template = (ROOT / "ansible/roles/storage_network/templates/h0me-storage.yaml.j2").read_text()
        self.assertIn("accept-ra: false", template)
        self.assertIn("to: \"{{ storage_switch_address }}/32\"", template)
        self.assertNotIn("0.0.0.0/0", template)
        self.assertNotIn("nameservers:", template)
        self.assertNotIn("wlp3s0", template)

    def test_playbook_targets_only_current_ceph_hosts(self):
        playbook = (ROOT / "ansible/playbooks/storage-network.yml").read_text()
        self.assertIn("hosts: ceph:&current", playbook)
        self.assertNotIn("planned", playbook)


if __name__ == "__main__":
    unittest.main()
