from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / "ansible" / "roles" / "nut"


class NutDiscoveryTest(unittest.TestCase):
    def render(self, path):
        defaults = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text())
        content = path.read_text()
        for key, value in defaults.items():
            content = content.replace("{{ " + key + " }}", str(value))
        return content

    def test_management_site_installs_nut_without_shutdown_monitoring(self):
        site = yaml.safe_load((ROOT / "ansible" / "playbooks" / "site.yml").read_text())
        management_play = next(play for play in site if play.get("name") == "Configure UPS discovery on management hosts")
        self.assertEqual(management_play["hosts"], "management:&current")
        self.assertIn("nut", management_play["roles"])

        tasks = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())
        monitor = next(task for task in tasks if task["name"] == "Keep shutdown monitoring disabled during discovery")
        self.assertFalse(monitor["ansible.builtin.service"]["enabled"])
        self.assertEqual(monitor["ansible.builtin.service"]["state"], "stopped")

    def test_dedicated_management_playbook_applies_only_the_nut_role(self):
        playbook = yaml.safe_load((ROOT / "ansible" / "playbooks" / "ups.yml").read_text())
        self.assertEqual(len(playbook), 1)
        self.assertEqual(playbook[0]["hosts"], "management:&current")
        self.assertEqual(playbook[0]["roles"], ["nut"])

    def test_eaton_discovery_configuration_uses_the_detected_usb_identity(self):
        defaults = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text())
        self.assertEqual(defaults["nut_ups_name"], "eaton")
        self.assertEqual(defaults["nut_ups_model"], "Eaton 5E700UD")
        self.assertEqual(defaults["nut_ups_vendor_id"], "0463")
        self.assertEqual(defaults["nut_ups_product_id"], "ffff")

        configuration = self.render(ROLE / "templates" / "ups.conf.j2")
        self.assertIn("driver = usbhid-ups", configuration)
        self.assertIn("port = auto", configuration)
        self.assertIn("vendorid = 0463", configuration)
        self.assertIn("productid = ffff", configuration)

    def test_nut_server_is_loopback_only_and_standalone_mode_keeps_monitor_disabled(self):
        upsd = self.render(ROLE / "templates" / "upsd.conf.j2")
        nut = (ROLE / "templates" / "nut.conf.j2").read_text()
        self.assertIn("LISTEN 127.0.0.1 3493", upsd)
        self.assertNotIn("0.0.0.0", upsd)
        self.assertEqual(nut.strip(), "MODE=standalone")

    def test_exact_eaton_usb_rule_is_managed_and_applied_by_ansible(self):
        rule = self.render(ROLE / "templates" / "nut-eaton.rules.j2")
        self.assertIn('SUBSYSTEM=="usb"', rule)
        self.assertIn('ATTR{idVendor}=="0463"', rule)
        self.assertIn('ATTR{idProduct}=="ffff"', rule)
        self.assertIn('GROUP="nut"', rule)

        handlers = self.render(ROLE / "handlers" / "main.yml")
        self.assertIn("udevadm control --reload", handlers)
        self.assertIn("udevadm trigger", handlers)
        self.assertIn("--attr-match=idVendor=0463", handlers)
        self.assertIn("--attr-match=idProduct=ffff", handlers)

    def test_audit_uses_only_read_and_list_queries(self):
        audit = self.render(ROLE / "tasks" / "audit.yml")
        self.assertIn("upsc eaton@127.0.0.1", audit)
        self.assertIn("upsrw -l eaton@127.0.0.1", audit)
        self.assertIn("upscmd -l eaton@127.0.0.1", audit)
        for prohibited in ["load.off", "shutdown.return", "shutdown.stop", "test.battery", "beeper.enable"]:
            self.assertNotIn(prohibited, audit)


if __name__ == "__main__":
    unittest.main()
