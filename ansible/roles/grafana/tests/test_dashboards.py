import json
import math
import re
from pathlib import Path
import unittest

from ansible.roles.grafana.tests.test_dashboard_content import content_panels, rows


FILES = Path(__file__).resolve().parents[1] / "files"
SELECTORS = 'hostname=~"$hostname",region=~"$region",availability_zone=~"$availability_zone"'


class DashboardAvailabilityTest(unittest.TestCase):
    def setUp(self):
        self.bare = json.loads((FILES / "bare-metal-hosts.json").read_text())
        self.cloud = json.loads((FILES / "cloud-health.json").read_text())
        self.full = json.loads((FILES / "node-exporter-full.json").read_text())

    def panel(self, dashboard, title):
        return next((panel for panel in content_panels(dashboard) if panel.get("title") == title), {})

    def target(self, dashboard, title):
        return self.panel(dashboard, title).get("targets", [{}])[0]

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
        matches = [panel for panel in content_panels(self.cloud) if panel.get("title") == "Active alerts"]
        panel = matches[0] if matches else {}
        options = panel.get("options", {})
        states = options.get("stateFilter", {})

        self.assertEqual(len(matches), 1)
        self.assertEqual(panel.get("type"), "alertlist")
        self.assertEqual(panel.get("gridPos"), {"h": 8, "w": 24, "x": 0, "y": 10})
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
        host_row = next(row for row in rows(self.cloud) if row.get("repeat") == "hostname")
        self.assertEqual(host_row["gridPos"], {"h": 1, "w": 24, "x": 0, "y": 19})

    def test_cloud_health_has_slim_sections_and_inventory_complete_host_rows(self):
        section_titles = [row["title"] for row in rows(self.cloud) if row.get("repeat") != "hostname"]
        self.assertEqual(section_titles, [
            "Cloud status",
            "Issues requiring attention",
            "Hosts and managed services",
            "Managed components and declared versions",
        ])

        host_rows = [row for row in rows(self.cloud) if row.get("repeat") == "hostname"]
        self.assertEqual(len(host_rows), 1)
        self.assertTrue(host_rows[0]["collapsed"])
        self.assertEqual({panel["title"] for panel in host_rows[0]["panels"]}, {
            "Host status",
            "Active alerts per host",
            "Managed services active",
            "Failed services",
            "CPU used per host",
            "Memory used per host",
            "Root filesystem used per host",
        })

        variable = next(item for item in self.cloud["templating"]["list"] if item["name"] == "hostname")
        self.assertEqual(variable["type"], "custom")
        choices = [option["value"] for option in variable["options"]]
        self.assertEqual(choices, ["mgmt-01", "cmp-01", "ceph-01", "ceph-02", "ceph-03"])
        self.assertNotIn("label_values", variable.get("definition", ""))
        self.assertEqual(self.panel(self.cloud, "Host status")["options"]["noValue"], "NO DATA")

    def test_cloud_status_badges_have_readable_width(self):
        section = next(row for row in rows(self.cloud) if row.get("title") == "Cloud status")
        self.assertEqual([panel["title"] for panel in section["panels"]], [
            "Hosts UP",
            "Critical alerts",
            "Warning alerts",
            "Current availability",
            "Disks to check",
            "Reboots required",
            "Hosts with updates",
            "Monitoring active",
        ])
        for panel in section["panels"]:
            self.assertGreaterEqual(panel["gridPos"]["w"], 6, panel["title"])

    def test_cloud_health_service_badges_cover_managed_units_and_all_failures(self):
        active = self.target(self.cloud, "Managed services active").get("expr", "")
        for unit in [
            "chrony.service",
            "prometheus-node-exporter.service",
            "ssh.service",
            "smartmontools.service",
            "sysstat.service",
            "unattended-upgrades.service",
            "h0me-host-metrics.timer",
            "prometheus.service",
            "prometheus-alertmanager.service",
            "grafana-server.service",
            "nut-server.service",
            "nut-driver@",
            "h0me-ups-metrics.timer",
            "h0me-monitoring-backup.timer",
            "h0me-monitoring-offsite.timer",
        ]:
            self.assertIn(unit, active)
        self.assertIn('state="active"', active)
        self.assertIn("== 1", active)
        active_panel = self.panel(self.cloud, "Managed services active")
        self.assertEqual(active_panel["options"]["textMode"], "value_and_name")
        self.assertEqual(active_panel["options"]["noValue"], "NO ACTIVE MANAGED UNITS REPORTED")

        failed_panel = self.panel(self.cloud, "Failed services")
        failed = self.target(self.cloud, "Failed services").get("expr", "")
        self.assertIn('state="failed"', failed)
        self.assertIsNone(re.search(r"(?<![a-z_])name=~", failed))
        self.assertEqual(failed_panel["options"]["textMode"], "value_and_name")
        self.assertEqual(failed_panel["options"]["noValue"], "NO FAILED UNITS REPORTED")

    def test_cloud_health_preserves_and_extends_detail_navigation(self):
        links = {link["title"]: link for link in self.cloud["links"]}
        self.assertIn("Bare-metal overview", links)
        self.assertIn("Resource diagnostics", links)
        self.assertIn("Full host details", links)
        self.assertTrue(links["Resource diagnostics"]["includeVars"])
        self.assertTrue(links["Resource diagnostics"]["keepTime"])
        self.assertIn("var-node=$detail_hostname", links["Full host details"]["url"])

    def test_per_host_zero_fallbacks_require_current_telemetry(self):
        for title in ["Active alerts per host", "Failed services"]:
            expression = self.target(self.cloud, title).get("expr", "")
            self.assertIn("sum by (hostname) (h0me_host:availability", expression)
            self.assertIn('up{job="node"', expression)
            self.assertNotIn("vector(0)", expression)

    def test_service_no_data_states_are_neutral_and_failed_zero_is_explicit(self):
        for title in ["Host status", "Managed services active", "Failed services"]:
            panel = self.panel(self.cloud, title)
            self.assertEqual(panel["fieldConfig"]["defaults"]["thresholds"]["steps"][0]["color"], "text")
        failed = self.panel(self.cloud, "Failed services")
        options = failed["fieldConfig"]["defaults"]["mappings"][0]["options"]
        self.assertEqual(options["0"]["text"], "NO FAILED UNITS")

    def test_current_availability_counts_hosts_with_missing_up_series(self):
        expression = self.target(self.cloud, "Current availability")["expr"]
        self.assertEqual(
            expression,
            f'100 * sum(up{{job="node",{SELECTORS}}}) / count(h0me_host:availability{{{SELECTORS}}})',
        )

    def test_stable_dashboard_uids(self):
        self.assertEqual(self.bare["uid"], "h0me-bare-metal-hosts")
        self.assertEqual(self.full["uid"], "h0me-node-exporter-full")


if __name__ == "__main__":
    unittest.main()
