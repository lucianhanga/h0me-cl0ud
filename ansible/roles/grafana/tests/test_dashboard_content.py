import json
from pathlib import Path
import unittest


FILES = Path(__file__).resolve().parents[1] / "files"
DASHBOARD_FILES = (
    "backup-health.json",
    "bare-metal-hosts.json",
    "bare-metal-resources.json",
    "ceph-health.json",
    "cloud-health.json",
    "node-exporter-full.json",
    "ups-health.json",
)
EXPECTED_SECTIONS = {
    "backup-health.json": [
        "Current recovery points",
        "Backup attempts",
        "Age and result history",
    ],
    "bare-metal-hosts.json": [
        "Current host status",
        "Resource utilization",
        "Availability and reboot history",
    ],
    "bare-metal-resources.json": [
        "CPU and memory pressure",
        "Disk and network behavior",
        "Hardware, services, and update health",
    ],
    "ceph-health.json": [
        "Cluster status",
        "Capacity and object storage",
        "Latency, recovery, and daemon inventory",
    ],
    "ups-health.json": [
        "Current power status",
        "Battery and load",
        "Power history",
    ],
    "node-exporter-full.json": [
        "Quick CPU, memory, and disk",
        "Basic CPU, memory, network, and disk",
        "CPU, memory, network, and disk details",
        "Memory information",
        "Memory virtual-memory statistics",
        "System time synchronization",
        "System processes",
        "System miscellaneous metrics",
        "Hardware sensors and miscellaneous metrics",
        "Systemd services",
        "Storage disk activity",
        "Storage filesystems",
        "Network traffic",
        "Network socket statistics",
        "Network protocol statistics",
        "Node exporter health",
    ],
}


def rows(dashboard):
    return [panel for panel in dashboard.get("panels", []) if panel.get("type") == "row"]


def content_panels(dashboard):
    found = []

    def visit(panels):
        for panel in panels:
            if panel.get("type") != "row":
                found.append(panel)
            visit(panel.get("panels", []))

    visit(dashboard.get("panels", []))
    return found


class DashboardContentTest(unittest.TestCase):
    def setUp(self):
        self.dashboards = {
            name: json.loads((FILES / name).read_text())
            for name in DASHBOARD_FILES
        }

    def test_every_dashboard_has_a_comprehensive_description(self):
        for name, dashboard in self.dashboards.items():
            with self.subTest(dashboard=name):
                description = dashboard.get("description", "").strip()
                self.assertGreaterEqual(len(description), 80)

    def test_every_content_panel_has_a_unique_title_and_useful_information(self):
        for name, dashboard in self.dashboards.items():
            panels = content_panels(dashboard)
            titles = [panel.get("title", "").strip() for panel in panels]
            self.assertEqual(len(titles), len(set(titles)), name)
            for panel in panels:
                with self.subTest(dashboard=name, panel=panel.get("title")):
                    self.assertTrue(panel.get("title", "").strip())
                    description = panel.get("description", "").strip()
                    self.assertGreaterEqual(len(description), 40)
                    self.assertNotEqual(description.casefold(), panel["title"].strip().casefold())

    def test_custom_dashboards_have_clear_section_progressions(self):
        for name, expected in EXPECTED_SECTIONS.items():
            with self.subTest(dashboard=name):
                self.assertEqual([row.get("title") for row in rows(self.dashboards[name])], expected)

    def test_node_exporter_identity_and_content_remain_present(self):
        dashboard = self.dashboards["node-exporter-full.json"]
        self.assertEqual(dashboard["uid"], "h0me-node-exporter-full")
        self.assertEqual(len(content_panels(dashboard)), 122)


if __name__ == "__main__":
    unittest.main()
