from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OpenstackPrerequisitesTest(unittest.TestCase):
    def test_targets_only_the_current_management_controller(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks" / "openstack-prerequisites.yml").read_text())
        self.assertEqual(len(playbook), 1)
        self.assertEqual(playbook[0]["hosts"], "management:&current")
        self.assertEqual(playbook[0]["roles"], ["openstack_prerequisites"])

    def test_capacity_operating_system_and_network_evidence_is_required(self):
        tasks = (ANSIBLE / "roles" / "openstack_prerequisites" / "tasks" / "main.yml").read_text()
        for expected in [
            "ansible_distribution == 'Ubuntu'",
            "ansible_distribution_version == '24.04'",
            "ansible_processor_vcpus >= 4",
            "ansible_memtotal_mb >= 8192",
            "40 * 1024 * 1024 * 1024",
            "NTPSynchronized",
            "wired_management_interface",
            "wired_management_vlan_id",
            "wired_management_address",
            "host_wifi_interface",
        ]:
            self.assertIn(expected, tasks)

    def test_only_an_unnumbered_dummy_interface_is_created_idempotently(self):
        tasks = (ANSIBLE / "roles" / "openstack_prerequisites" / "tasks" / "main.yml").read_text()
        self.assertIn("ip -json link show dev kolla-external", tasks)
        self.assertIn("ip link add dev kolla-external type dummy", tasks)
        self.assertIn("ip link set dev kolla-external up", tasks)
        self.assertIn("openstack_prerequisites_external.rc != 0", tasks)
        self.assertIn("from_json", tasks)
        self.assertIn("ip -br -4 address show dev kolla-external", tasks)
        for prohibited in [
            "netplan",
            "enp2s0 type",
            "wlp3s0 type",
            "docker",
            "ceph",
            "firewall",
            "nova-compute",
            "init-runonce",
        ]:
            self.assertNotIn(prohibited, tasks)


if __name__ == "__main__":
    unittest.main()
