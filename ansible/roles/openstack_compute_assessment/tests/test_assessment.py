from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OpenstackComputeAssessmentTest(unittest.TestCase):
    def test_targets_only_current_compute_hosts(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks" / "openstack-compute-assessment.yml").read_text())
        self.assertEqual(len(playbook), 1)
        self.assertEqual(playbook[0]["hosts"], "compute:&current")
        self.assertEqual(playbook[0]["roles"], ["openstack_compute_assessment"])

    def test_requires_capacity_kvm_time_and_reviewed_networking(self):
        tasks = (ANSIBLE / "roles" / "openstack_compute_assessment" / "tasks" / "main.yml").read_text()
        for expected in [
            "ansible_distribution == 'Ubuntu'",
            "ansible_distribution_version == '24.04'",
            "ansible_processor_vcpus >= 4",
            "ansible_memtotal_mb >= 8192",
            "80 * 1024 * 1024 * 1024",
            "/dev/kvm",
            "/sys/module/kvm",
            "NTPSynchronized",
            "compute_interface",
            "compute_vlans",
            "host_wifi_interface",
            "default via 192.168.1.1 dev",
            "/usr/bin/docker",
            "/usr/bin/podman",
        ]:
            self.assertIn(expected, tasks)

    def test_assessment_has_no_mutation_or_sensitive_inventory(self):
        tasks = (ANSIBLE / "roles" / "openstack_compute_assessment" / "tasks" / "main.yml").read_text()
        for prohibited in [
            "ansible.builtin.apt:",
            "ansible.builtin.package:",
            "ip link",
            "netplan",
            "ovs-vsctl",
            "iptables",
            "nft ",
            "sysctl",
            "ceph",
            "openstack server",
            "get_url:",
            "ansible.builtin.copy:",
            "ansible.builtin.template:",
            "lsblk",
            "serial",
            "MAC",
        ]:
            self.assertNotIn(prohibited, tasks)
        self.assertIn("changed_when: false", tasks)


if __name__ == "__main__":
    unittest.main()
