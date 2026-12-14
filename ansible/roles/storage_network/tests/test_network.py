from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]


class StorageNetworkConfigTest(unittest.TestCase):
    def test_storage_vlan_assignments(self):
        variables = yaml.safe_load((ROOT / "ansible/inventory/host_vars/ceph-01.yml").read_text())
        self.assertEqual(variables["storage_interface"], "enp2s0")
        self.assertEqual(variables["storage_switch_address"], "192.168.10.2")
        expected = {
            10: "192.168.10.13/24",
            30: "192.168.30.212/24",
            40: "192.168.40.212/24",
        }
        self.assertEqual(variables["storage_vlans"], expected)

    def test_second_storage_host_vlan_assignments(self):
        variables = yaml.safe_load((ROOT / "ansible/inventory/host_vars/ceph-02.yml").read_text())
        self.assertEqual(variables["storage_interface"], "enp1s0")
        self.assertEqual(variables["storage_switch_address"], "192.168.10.2")
        self.assertEqual(variables["storage_vlans"], {
            10: "192.168.10.14/24",
            30: "192.168.30.213/24",
            40: "192.168.40.213/24",
        })

    def test_netplan_preserves_wifi_default_route(self):
        template = (ROOT / "ansible/roles/storage_network/templates/h0me-storage.yaml.j2").read_text()
        self.assertIn("accept-ra: false", template)
        self.assertNotIn("routes:", template)
        self.assertNotIn("0.0.0.0/0", template)
        self.assertNotIn("nameservers:", template)
        self.assertNotIn("wlp3s0", template)
        self.assertNotIn("wlp2s0", template)

    def test_wifi_default_route_assertion_uses_host_interface(self):
        tasks = (ROOT / "ansible/roles/storage_network/tasks/main.yml").read_text()
        self.assertIn("'default via 192.168.1.1 dev ' + storage_wifi_interface in storage_network_default_route.stdout", tasks)
        self.assertNotIn("{{ storage_wifi_interface }}", tasks)
        self.assertNotIn("default via 192.168.1.1 dev wlp3s0", tasks)
        for hostname, interface in (("ceph-01", "wlp3s0"), ("ceph-02", "wlp2s0")):
            with self.subTest(hostname=hostname):
                variables = yaml.safe_load((ROOT / f"ansible/inventory/host_vars/{hostname}.yml").read_text())
                self.assertEqual(variables["storage_wifi_interface"], interface)

    def test_playbook_targets_only_current_ceph_hosts(self):
        playbook = (ROOT / "ansible/playbooks/storage-network.yml").read_text()
        self.assertIn("hosts: ceph:&current", playbook)
        self.assertNotIn("planned", playbook)


if __name__ == "__main__":
    unittest.main()
