from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OpenstackNetworkNodeTest(unittest.TestCase):
    def test_targets_current_management_and_reviewed_overlay(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks" / "openstack-network-node.yml").read_text())
        self.assertEqual(playbook[0]["hosts"], "management:&current")
        self.assertEqual(playbook[0]["roles"], ["openstack_network_node"])
        host_vars = yaml.safe_load((ANSIBLE / "inventory" / "host_vars" / "mgmt-01.yml").read_text())
        self.assertEqual(host_vars["openstack_overlay_interface"], "enp2s0")
        self.assertEqual(host_vars["openstack_overlay_vlan_id"], 20)
        self.assertEqual(host_vars["openstack_overlay_address"], "192.168.20.11/24")
        self.assertEqual(host_vars["openstack_storage_interface"], "enp2s0")
        self.assertEqual(host_vars["openstack_storage_vlan_id"], 30)
        self.assertEqual(host_vars["openstack_storage_address"], "192.168.30.11/24")

    def test_netplan_and_handlers_preserve_existing_networking(self):
        tasks = (ANSIBLE / "roles" / "openstack_network_node" / "tasks" / "main.yml").read_text()
        handlers = (ANSIBLE / "roles" / "openstack_network_node" / "handlers" / "main.yml").read_text()
        template = (ANSIBLE / "roles" / "openstack_network_node" / "templates" / "h0me-openstack-overlay.yaml.j2").read_text()
        for expected in [
            "/etc/netplan/61-h0me-openstack-overlay.yaml",
            'mode: "0600"',
            "netplan generate",
            "openstack_overlay_address",
            "host_wifi_interface",
            "default via 192.168.1.1 dev",
        ]:
            self.assertIn(expected, tasks)
        self.assertIn("networkctl reload", handlers)
        self.assertIn("networkctl reconfigure {{ openstack_overlay_interface }}", handlers)
        self.assertNotIn("netplan apply", tasks + handlers)
        self.assertNotIn("wlp", template)
        self.assertNotIn("gateway", template)
        self.assertIn("id: {{ openstack_overlay_vlan_id }}", template)
        self.assertIn("link: {{ openstack_overlay_interface }}", template)
        self.assertIn("id: {{ openstack_storage_vlan_id }}", template)
        self.assertIn("link: {{ openstack_storage_interface }}", template)
        self.assertIn("openstack_storage_address", tasks)

    def test_switch_tags_management_storage_vlan(self):
        variables = yaml.safe_load((ANSIBLE / "inventory" / "group_vars" / "switches.yml").read_text())
        storage = next(vlan for vlan in variables["routeros_vlans"] if vlan["id"] == 30)
        self.assertIn("ether2", storage["tagged"])
        self.assertIn("ether9", storage["tagged"])


if __name__ == "__main__":
    unittest.main()
