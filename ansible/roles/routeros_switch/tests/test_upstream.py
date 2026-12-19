from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / "ansible" / "roles" / "routeros_switch"


class SwitchUpstreamTest(unittest.TestCase):
    def test_static_upstream_uses_the_existing_management_vlan(self):
        defaults = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text())
        self.assertEqual(defaults["routeros_switch_upstream_address"], "192.168.1.209/24")
        self.assertEqual(defaults["routeros_switch_upstream_gateway"], "192.168.1.1")
        self.assertEqual(defaults["routeros_switch_upstream_dns_servers"], ["192.168.1.1"])
        self.assertEqual(defaults["routeros_switch_management_vlan_name"], "vlan10")
        self.assertFalse(defaults["routeros_switch_require_offline"])
        self.assertEqual(defaults["routeros_switch_retired_management_addresses"], [])

    def test_playbook_uses_secured_ssh_and_idempotent_changes(self):
        playbook = yaml.safe_load((ROOT / "ansible" / "playbooks" / "switch-upstream.yml").read_text())
        play = playbook[0]
        self.assertEqual(play["hosts"], "switches")
        self.assertEqual(play["vars"]["ansible_connection"], "local")

        tasks = yaml.safe_load((ROLE / "tasks" / "upstream.yml").read_text())
        text = (ROLE / "tasks" / "upstream.yml").read_text()
        for expected in ["path: ip address", "path: ip route", "path: ip dns", "routeros_api_ca_path", "validate_certs: true"]:
            self.assertIn(expected, text)
        for prohibited in ["reboot", "shutdown", "reset", "show-sensitive"]:
            self.assertNotIn(prohibited, text)
        self.assertTrue(any("when" in task or True in task for task in tasks if isinstance(task, dict)))

    def test_audit_preserves_management_and_oob_addresses(self):
        text = (ROLE / "tasks" / "upstream.yml").read_text()
        self.assertIn("192.168.10.2/24", text)
        self.assertIn("192.168.88.1/24", text)
        self.assertIn("routeros_switch_management_vlan_name", text)
        self.assertNotIn("interface=ether24", text)


if __name__ == "__main__":
    unittest.main()
