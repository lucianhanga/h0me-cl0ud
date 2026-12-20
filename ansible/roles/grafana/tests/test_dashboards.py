import json
import math
from pathlib import Path
import unittest

from ansible.roles.grafana.tests.test_dashboard_content import content_panels


FILES = Path(__file__).resolve().parents[1] / "files"
SELECTORS = 'hostname=~"$hostname",region=~"$region",availability_zone=~"$availability_zone"'


class DashboardAvailabilityTest(unittest.TestCase):
    def setUp(self):
        self.bare = json.loads((FILES / "bare-metal-hosts.json").read_text())
        self.cloud = json.loads((FILES / "cloud-health.json").read_text())
        self.full = json.loads((FILES / "node-exporter-full.json").read_text())

    def panel(self, dashboard, title):
        return next(panel for panel in content_panels(dashboard) if panel.get("title") == title)

    def target(self, dashboard, title):
        return self.panel(dashboard, title)["targets"][0]

    def test_normalized_availability_history_and_range(self):
        history = self.target(self.bare, "Host availability history")["expr"]
        percentage = self.target(self.bare, "Availability over selected range")["expr"]
        downtime = self.target(self.bare, "Approximate downtime")["expr"]
        self.assertIn("h0me_host:availability", history)
        self.assertEqual(
            percentage,
            f'100 * avg_over_time(h0me_host:availability{{{SELECTORS}}}[$__range])',
        )
        self.assertEqual(
            downtime,
            f'sum_over_time((1 - h0me_host:availability{{{SELECTORS}}})[$__range:15s]) * 15',
        )

    def test_nines_uses_the_same_selected_range(self):
        nines = self.target(self.bare, "Observed nines")["expr"]
        self.assertEqual(
            nines,
            f'-log10(1 - avg_over_time(h0me_host:availability{{{SELECTORS}}}[$__range]))',
        )

    def test_reboots_use_boot_time_changes(self):
        reboots = self.target(self.bare, "Reboots in selected range")["expr"]
        self.assertIn("changes(node_boot_time_seconds", reboots)
        self.assertIn("[$__range]", reboots)
        self.assertIn("by (hostname)", reboots)

    def test_bare_metal_uptime_is_instant_boot_age(self):
        target = self.target(self.bare, "Uptime")
        self.assertEqual(
            target["expr"],
            f'time() - node_boot_time_seconds{{job="node",{SELECTORS}}}',
        )
        self.assertTrue(target["instant"])
        self.assertFalse(target["range"])

    def test_full_host_uptime_is_instant_boot_age(self):
        target = self.target(self.full, "Uptime")
        self.assertEqual(target["expr"], 'time() - node_boot_time_seconds{hostname="$node",job="$job"}')
        self.assertTrue(target["instant"])
        self.assertFalse(target["range"])

    def test_nines_reference_examples(self):
        for observed_seconds, expected in ((86400, 3.16), (30 * 86400, 4.64)):
            availability = 1 - 60 / observed_seconds
            nines = -math.log10(1 - availability)
            self.assertEqual(round(nines, 2), expected)

    def test_cloud_health_lists_evaluated_active_alert_instances(self):
        matches = [panel for panel in self.cloud["panels"] if panel.get("title") == "Active alerts"]
        panel = matches[0] if matches else {}
        options = panel.get("options", {})
        states = options.get("stateFilter", {})

        self.assertEqual(len(matches), 1)
        self.assertEqual(panel.get("type"), "alertlist")
        self.assertEqual(panel.get("gridPos"), {"h": 8, "w": 24, "x": 0, "y": 14})
        self.assertNotIn("datasource", panel)
        self.assertNotIn("datasource", options)
        self.assertEqual(options.get("alertName"), "")
        self.assertEqual(options.get("alertInstanceLabelFilter"), "")
        self.assertEqual(options.get("viewMode"), "list")
        self.assertEqual(options.get("groupMode"), "default")
        self.assertEqual(options.get("maxItems"), 100)
        self.assertEqual(options.get("sortOrder"), 3)
        self.assertFalse(options.get("dashboardAlerts"))
        self.assertFalse(options.get("showInactiveAlerts"))
        self.assertEqual(states, {
            "error": False,
            "firing": True,
            "noData": False,
            "normal": False,
            "pending": True,
            "recovering": False,
        })
        rows = [item for item in self.cloud["panels"] if item.get("type") == "row"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["gridPos"], {"h": 1, "w": 24, "x": 0, "y": 22})

    def test_stable_dashboard_uids(self):
        self.assertEqual(self.bare["uid"], "h0me-bare-metal-hosts")
        self.assertEqual(self.full["uid"], "h0me-node-exporter-full")


if __name__ == "__main__":
    unittest.main()
