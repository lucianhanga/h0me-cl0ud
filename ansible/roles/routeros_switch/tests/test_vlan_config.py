from pathlib import Path
import unittest

import yaml


ANSIBLE = Path(__file__).resolve().parents[3]
ROOT = ANSIBLE.parent


def load_yaml(relative_path):
    return yaml.safe_load((ROOT / relative_path).read_text())


class RouterOSSwitchConfigTest(unittest.TestCase):
    def test_switch_is_outside_bare_metal_current_group(self):
        inventory = load_yaml("ansible/inventory/hosts.yml")["all"]["children"]
        self.assertIn("sw-01", inventory["switches"]["hosts"])
        self.assertNotIn("sw-01", inventory["current"]["hosts"])

    def test_pinned_routeros_dependencies(self):
        collections = load_yaml("ansible/requirements.yml")["collections"]
        self.assertEqual(collections[0]["name"], "community.routeros")
        self.assertEqual(collections[0]["version"], "3.23.0")
        requirements = (ANSIBLE / "requirements.txt").read_text().strip()
        self.assertIn("librouteros==3.2.1", requirements)

    def test_vlan_ids_and_management_address(self):
        vlans = load_yaml("ansible/inventory/group_vars/switches.yml")["routeros_vlans"]
        self.assertEqual([vlan["id"] for vlan in vlans], [10, 20, 30, 40, 50])
        self.assertEqual(len({vlan["id"] for vlan in vlans}), len(vlans))
        management = load_yaml("ansible/inventory/group_vars/switches.yml")["routeros_management_address"]
        self.assertEqual(management, "192.168.10.2/24")
        for vlan in vlans[1:]:
            self.assertNotIn("address", vlan)

    def test_exact_role_membership(self):
        vlans = {vlan["id"]: vlan for vlan in load_yaml("ansible/inventory/group_vars/switches.yml")["routeros_vlans"]}
        management_ports = "bridge,ether2,ether3,ether4,ether5,ether6,ether7,ether8,ether9,ether10,ether11,ether12,ether13,ether14,ether15,ether16,ether17,ether18,ether19,ether20,ether21,ether22,ether23"
        compute_ports = "ether9,ether10,ether11,ether12,ether13,ether14,ether15,ether16"
        ceph_ports = "ether17,ether18,ether19,ether20,ether21,ether22,ether23"
        self.assertEqual(vlans[10]["tagged"], management_ports)
        self.assertEqual(vlans[10]["untagged"], "ether24")
        self.assertEqual(vlans[20]["tagged"], f"ether2,{compute_ports}")
        self.assertEqual(vlans[30]["tagged"], f"ether2,{compute_ports},{ceph_ports}")
        self.assertEqual(vlans[40]["tagged"], ceph_ports)
        self.assertEqual(vlans[50]["tagged"], compute_ports)

    def test_all_unassigned_interfaces_are_disabled(self):
        disabled = load_yaml("ansible/inventory/group_vars/switches.yml")["routeros_disabled_interfaces"]
        expected = [f"ether{number}" for number in range(3, 24) if number not in (9, 17, 18, 19)] + ["sfp-sfpplus1", "sfp-sfpplus2"]
        self.assertEqual(disabled, expected)

    def test_oob_port_is_independent_of_the_vlan_bridge(self):
        defaults = load_yaml("ansible/roles/routeros_switch/defaults/main.yml")
        self.assertEqual(defaults["routeros_switch_oob_interface"], "ether1")
        self.assertEqual(defaults["routeros_switch_oob_address"], "192.168.88.1/24")
        bridge_ports = load_yaml("ansible/inventory/group_vars/switches.yml")["routeros_bridge_ports"]
        self.assertNotIn("ether1", [port["interface"] for port in bridge_ports])

    def test_filtering_is_enabled_after_all_prerequisites(self):
        tasks = (ANSIBLE / "roles/routeros_switch/tasks/main.yml").read_text()
        enable_position = tasks.index("Configure the bridge with staged VLAN filtering")
        self.assertLess(tasks.index("Configure bridge VLAN membership"), enable_position)
        self.assertLess(tasks.index("Configure the management VLAN interface"), enable_position)
        self.assertLess(tasks.index("Configure replacement management addressing"), enable_position)

    def test_active_port_set_matches_current_assignments(self):
        active = load_yaml("ansible/inventory/group_vars/switches.yml")["routeros_bridge_ports"]
        self.assertEqual([port["interface"] for port in active], ["ether2", "ether9", "ether17", "ether18", "ether19", "ether24"])

    def test_api_supports_explicit_tunnel_endpoint_safely(self):
        defaults = load_yaml("ansible/roles/routeros_switch/defaults/main.yml")
        self.assertEqual(defaults["routeros_switch_api_port"], 8729)
        self.assertTrue(defaults["routeros_switch_api_validate_cert_hostname"])
        tasks = (ANSIBLE / "roles/routeros_switch/tasks/main.yml").read_text()
        self.assertIn('port: "{{ routeros_switch_api_port }}"', tasks)
        self.assertIn('validate_cert_hostname: "{{ routeros_switch_api_validate_cert_hostname }}"', tasks)

    def test_filtering_is_guarded_by_default(self):
        defaults = load_yaml("ansible/roles/routeros_switch/defaults/main.yml")
        self.assertFalse(defaults["routeros_switch_enable_vlan_filtering"])
        self.assertFalse(defaults["routeros_switch_serial_recovery_validated"])
        self.assertFalse(defaults["routeros_switch_recovery_risk_accepted"])
        tasks = (ANSIBLE / "roles/routeros_switch/tasks/main.yml").read_text()
        self.assertIn("routeros_switch_recovery_risk_accepted", tasks)
        self.assertIn("routeros_switch_serial_recovery_validated", tasks)


if __name__ == "__main__":
    unittest.main()
