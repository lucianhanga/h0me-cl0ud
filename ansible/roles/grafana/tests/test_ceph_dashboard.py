import json
from pathlib import Path
import unittest

from ansible.roles.grafana.tests.test_dashboard_content import content_panels


ROOT = Path(__file__).resolve().parents[4]
DASHBOARD = ROOT / "ansible/roles/grafana/files/ceph-health.json"


class CephDashboardTest(unittest.TestCase):
    def setUp(self):
        self.dashboard = json.loads(DASHBOARD.read_text()) if DASHBOARD.exists() else {}

    def test_dashboard_has_expected_identity_and_inventory_selectors(self):
        self.assertEqual(self.dashboard.get("uid"), "h0me-ceph-health")
        self.assertEqual(self.dashboard.get("title"), "Ceph health")
        self.assertIs(self.dashboard.get("editable"), False)
        variables = self.dashboard.get("templating", {}).get("list", [])
        self.assertEqual([variable["name"] for variable in variables], ["hostname", "region", "availability_zone"])

    def test_dashboard_covers_health_quorum_osds_capacity_latency_and_recovery(self):
        expected = {
            "Cluster health",
            "Telemetry freshness",
            "MON quorum",
            "OSDs up",
            "OSDs in",
            "OSDs down",
            "OSDs out",
            "Raw capacity",
            "Raw used",
            "Pool capacity",
            "OSD apply latency",
            "OSD commit latency",
            "Recovering PGs",
            "Health check history",
            "RGW daemon inventory",
            "Hot object pool stored",
            "Cold object pool stored",
            "Hot object pool quota",
            "Cold object pool quota",
            "Hot object quota used",
            "Cold object quota used",
        }
        titles = {panel["title"] for panel in content_panels(self.dashboard)}
        self.assertEqual(titles, expected)

        serialized = json.dumps(self.dashboard)
        for unsupported in ["ceph_osd_out", "ceph_osd_op_r_latency", "ceph_osd_op_w_latency"]:
            self.assertNotIn(unsupported, serialized)
        for variable in self.dashboard["templating"]["list"]:
            self.assertIn("label_values(ceph_health_status,", variable["definition"])
            self.assertIn("label_values(ceph_health_status,", variable["query"]["query"])
        for prohibited in ["serial_number", "keyring", "credential", "wwn", "mac_address"]:
            self.assertNotIn(prohibited, serialized.lower())

        self.assertIn("min by (hostname,region,availability_zone) (ceph_mon_quorum_status", serialized)
        for panel in content_panels(self.dashboard):
            if panel["type"] == "stat":
                self.assertEqual(panel["options"].get("noValue"), "NO FRESH CEPH DATA")
            if panel["title"] in {"Raw capacity", "Raw used", "Pool capacity"}:
                self.assertEqual(panel["fieldConfig"]["defaults"]["color"], {"mode": "fixed", "fixedColor": "blue"})
            for target in panel.get("targets", []):
                datasource = target.get("datasource", panel["datasource"])
                self.assertEqual(datasource["uid"], "prometheus")
                self.assertIn('hostname=~"$hostname"', target["expr"])
                self.assertIn('region=~"$region"', target["expr"])
                self.assertIn('availability_zone=~"$availability_zone"', target["expr"])
                self.assertIn("time() - timestamp(up{job=", target["expr"])

    def test_cluster_status_badges_have_readable_width(self):
        section = next(row for row in self.dashboard["panels"] if row.get("title") == "Cluster status")
        expected_widths = {
            "Cluster health": 8,
            "Telemetry freshness": 8,
            "MON quorum": 8,
            "OSDs up": 6,
            "OSDs in": 6,
            "OSDs down": 6,
            "OSDs out": 6,
        }
        self.assertEqual({panel["title"]: panel["gridPos"]["w"] for panel in section["panels"]}, expected_widths)

    def test_pool_capacity_displays_pool_names(self):
        panel = next(panel for panel in content_panels(self.dashboard) if panel["title"] == "Pool capacity")
        self.assertEqual(panel["options"]["textMode"], "value_and_name")
        self.assertEqual(panel["targets"][0]["legendFormat"], "{{name}}")

    def test_dashboard_is_provisioned_and_audited(self):
        tasks = (ROOT / "ansible/roles/grafana/tasks/main.yml").read_text()
        audit = (ROOT / "ansible/roles/grafana/tasks/audit.yml").read_text()
        self.assertIn("ceph-health.json", tasks)
        self.assertIn("/api/dashboards/uid/h0me-ceph-health", audit)


if __name__ == "__main__":
    unittest.main()
