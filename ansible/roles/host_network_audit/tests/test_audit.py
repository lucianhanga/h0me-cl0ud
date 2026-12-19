from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OfflineNetworkAuditTest(unittest.TestCase):
    def test_targets_only_current_hosts_and_switches(self):
        playbook = (ANSIBLE / "playbooks/network-audit.yml").read_text()
        self.assertIn("hosts: current", playbook)
        self.assertIn("hosts: switches", playbook)
        self.assertNotIn("hosts: all", playbook)
        self.assertNotIn("planned", playbook)

    def test_audit_is_read_only(self):
        paths = [
            ANSIBLE / "playbooks/network-audit.yml",
            ANSIBLE / "roles/host_network_audit/tasks/main.yml",
            ANSIBLE / "roles/routeros_switch/tasks/audit.yml",
        ]
        content = "\n".join(path.read_text() for path in paths)
        for forbidden in ["api_modify", "netplan apply", "networkctl reload", "networkctl reconfigure", "ip link set", "ip route add", "ip route del"]:
            self.assertNotIn(forbidden, content)

    def test_switch_upstream_route_requirement_is_explicit(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/routeros_switch/defaults/main.yml").read_text())
        self.assertFalse(defaults["routeros_switch_require_offline"])
        tasks = (ANSIBLE / "roles/routeros_switch/tasks/audit.yml").read_text()
        self.assertIn("routeros_switch_require_offline", tasks)
        self.assertIn("0.0.0.0/0", tasks)
        self.assertIn("include_dynamic: true", tasks)

    def test_switch_audit_rejects_unexpected_vlan_rows(self):
        tasks = (ANSIBLE / "roles/routeros_switch/tasks/audit.yml").read_text()
        self.assertIn("selectattr('dynamic', 'equalto', false)", tasks)
        self.assertIn("static_vlans | length == routeros_vlans | length", tasks)

    def test_switch_audit_binds_management_and_preserves_oob(self):
        tasks = (ANSIBLE / "roles/routeros_switch/tasks/audit.yml").read_text()
        self.assertIn("routeros_switch_management_vlan_name", tasks)
        self.assertIn("routeros_switch_audit_ports.result | selectattr('interface', 'equalto', routeros_switch_oob_interface)", tasks)

    def test_host_prefix_lengths_are_checked(self):
        tasks = (ANSIBLE / "roles/host_network_audit/tasks/main.yml").read_text()
        self.assertGreaterEqual(tasks.count("prefixlen"), 6)

    def test_planned_switches_are_not_audited(self):
        playbook = (ANSIBLE / "playbooks/network-audit.yml").read_text()
        self.assertIn('when: deployment_status == "current"', playbook)

    def test_current_host_interfaces_and_storage_peers(self):
        tasks = (ANSIBLE / "roles/host_network_audit/tasks/main.yml").read_text()
        self.assertIn("routes[0].dev == host_wifi_interface", tasks)
        self.assertNotIn('inventory_hostname == "cmp-01" else', tasks)
        self.assertIn('when: inventory_hostname in groups["ceph"]', tasks)
        self.assertNotIn('inventory_hostname == "ceph-01"', tasks)
        self.assertIn("192.168.10.14", tasks)
        self.assertIn("192.168.30.213", tasks)
        self.assertIn("192.168.10.15", tasks)
        self.assertIn("192.168.30.214", tasks)
        expected_interfaces = {
            "mgmt-01": "wlp3s0",
            "cmp-01": "wlp2s0",
            "ceph-01": "wlp3s0",
            "ceph-02": "wlp2s0",
            "ceph-03": "wlp2s0",
        }
        for hostname, interface in expected_interfaces.items():
            with self.subTest(hostname=hostname):
                path = ANSIBLE / f"inventory/host_vars/{hostname}.yml"
                variables = yaml.safe_load(path.read_text()) if path.exists() else {}
                self.assertEqual(variables.get("host_wifi_interface"), interface)

    def test_negative_checks_reject_unauthorized_interfaces(self):
        tasks = (ANSIBLE / "roles/host_network_audit/tasks/main.yml").read_text()
        self.assertIn("enp2s0.30", tasks)
        self.assertIn("enp1s0.40", tasks)
        self.assertNotIn("ping -I", tasks)


if __name__ == "__main__":
    unittest.main()
