from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"
ROLE = ANSIBLE / "roles" / "openstack_vm_network"


class OpenstackVmNetworkTest(unittest.TestCase):
    def test_focused_playbook_targets_current_management(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks" / "openstack-vm-resources.yml").read_text())
        self.assertEqual(playbook[0]["hosts"], "management:&current")
        self.assertEqual(playbook[0]["serial"], 1)
        self.assertEqual(playbook[0]["roles"][0], "openstack_vm_network")

    def test_external_veth_is_persistent_and_management_only(self):
        script = (ROLE / "templates" / "h0me-openstack-external-network.j2").read_text()
        service = (ROLE / "templates" / "h0me-openstack-external.service.j2").read_text()
        for expected in [
            "type veth peer name kolla-nat",
            "192.168.100.1/28",
            "br-ex",
            "kolla-external",
            "openvswitch_vswitchd",
            "RemainAfterExit=yes",
        ]:
            self.assertIn(expected, script + service)
        self.assertNotRegex(script, r"add-port br-ex.*wlp")
        self.assertNotIn("enp2s0 ", script)

    def test_nat_and_forwarding_are_scoped_to_the_external_subnet(self):
        script = (ROLE / "templates" / "h0me-openstack-external-network.j2").read_text()
        sysctl = (ROLE / "templates" / "90-h0me-openstack-forward.conf.j2").read_text()
        for expected in [
            "H0ME_OS_EXT",
            "192.168.100.0/28",
            "MASQUERADE",
            "ESTABLISHED,RELATED",
            "{{ host_wifi_interface }}",
        ]:
            self.assertIn(expected, script)
        self.assertNotIn("0.0.0.0/0", script)
        self.assertIn("net.ipv4.ip_forward=1", sysctl)
        self.assertNotIn("net.ipv4.conf.all.forwarding", sysctl)


if __name__ == "__main__":
    unittest.main()
