import json
from pathlib import Path
import unittest

from ansible.roles.grafana.tests.test_dashboard_content import content_panels


ROOT = Path(__file__).resolve().parents[4]
DASHBOARD = ROOT / "ansible" / "roles" / "grafana" / "files" / "ups-health.json"
SELECTORS = 'hostname=~"$hostname",region=~"$region",availability_zone=~"$availability_zone"'


class UpsDashboardTest(unittest.TestCase):
    def setUp(self):
        self.dashboard = json.loads(DASHBOARD.read_text())

    def test_dashboard_is_provisioned_with_essential_current_and_history_views(self):
        self.assertEqual(self.dashboard["uid"], "h0me-ups-health")
        self.assertEqual(self.dashboard["title"], "UPS power health")
        self.assertFalse(self.dashboard["editable"])

        titles = {panel["title"] for panel in content_panels(self.dashboard)}
        self.assertEqual(titles, {
            "Utility power",
            "On battery",
            "Low battery",
            "Battery charge",
            "Estimated runtime",
            "UPS load",
            "Real power",
            "Collection age",
            "Voltage history",
            "Frequency history",
            "Power state history",
        })
        runtime = next(panel for panel in content_panels(self.dashboard) if panel["title"] == "Estimated runtime")
        self.assertIn("estimate", runtime["description"].lower())

    def test_current_and_battery_sections_have_readable_width(self):
        for section_title in ["Current power status", "Battery and load"]:
            section = next(row for row in self.dashboard["panels"] if row.get("title") == section_title)
            for panel in section["panels"]:
                self.assertGreaterEqual(panel["gridPos"]["w"], 6, panel["title"])

    def test_queries_use_inventory_selectors_and_no_sensitive_identifiers(self):
        serialized = json.dumps(self.dashboard)
        self.assertNotIn("serial", serialized.lower())
        self.assertNotIn("credential", serialized.lower())

        for panel in content_panels(self.dashboard):
            for target in panel["targets"]:
                self.assertEqual(target["datasource"]["uid"], "prometheus")
                self.assertIn(SELECTORS, target["expr"])

        variables = self.dashboard["templating"]["list"]
        self.assertEqual([variable["name"] for variable in variables], ["hostname", "region", "availability_zone"])

    def test_status_tiles_have_explicit_text_as_well_as_color(self):
        for title in ["Utility power", "On battery", "Low battery"]:
            panel = next(panel for panel in content_panels(self.dashboard) if panel["title"] == title)
            mappings = panel["fieldConfig"]["defaults"]["mappings"]
            options = mappings[0]["options"]
            self.assertTrue(options["0"]["text"])
            self.assertTrue(options["1"]["text"])

    def test_grafana_role_provisions_and_audits_the_dashboard(self):
        tasks = (ROOT / "ansible" / "roles" / "grafana" / "tasks" / "main.yml").read_text()
        audit = (ROOT / "ansible" / "roles" / "grafana" / "tasks" / "audit.yml").read_text()
        self.assertIn("ups-health.json", tasks)
        self.assertIn("/api/dashboards/uid/h0me-ups-health", audit)


if __name__ == "__main__":
    unittest.main()
