import copy
import importlib.util
from pathlib import Path
import unittest

import yaml
from jinja2 import Environment


ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / "ansible/roles/ceph"


class CephObjectStorageTest(unittest.TestCase):
    def setUp(self):
        self.defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.tasks_path = ROLE / "tasks/object_storage.yml"
        self.tasks_text = self.tasks_path.read_text() if self.tasks_path.exists() else ""
        self.tasks = yaml.safe_load(self.tasks_text) if self.tasks_text else []

    def task(self, name):
        def search(tasks):
            for task in tasks:
                if task.get("name") == name:
                    return task
                for block in ["block", "rescue", "always"]:
                    found = search(task.get(block, []))
                    if found:
                        return found
            return None
        found = search(self.tasks)
        self.assertIsNotNone(found, f"Missing object-storage task: {name}")
        return found

    def load_validator(self):
        path = ROLE / "files/validate_rgw_placement.py"
        self.assertTrue(path.exists())
        spec = importlib.util.spec_from_file_location("validate_rgw_placement", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def placement_document(self):
        return {
            "zonegroup": {
                "default_placement": "default-placement",
                "placement_targets": [{
                    "name": "default-placement",
                    "storage_classes": ["STANDARD", "STANDARD_IA"],
                }],
            },
            "zone": {
                "placement_pools": [{
                    "key": "default-placement",
                    "val": {
                        "index_pool": "h0me-rgw-buckets-index",
                        "data_extra_pool": "h0me-rgw-buckets-non-ec",
                        "storage_classes": {
                            "STANDARD": {"data_pool": "h0me-rgw-buckets-hot"},
                            "STANDARD_IA": {"data_pool": "h0me-rgw-buckets-cold"},
                        },
                    },
                }],
            },
        }

    def render_service(self):
        path = ROLE / "templates/rgw-service.yml.j2"
        self.assertTrue(path.exists())
        environment = Environment()
        environment.globals["lookup"] = lambda _kind, path: "PRIVATE KEY\n" if path.endswith(".key") else "CERTIFICATE\n"
        variables = dict(self.defaults)
        variables.update(
            ceph_object_storage_tls_key_file="/private/rgw.key",
            ceph_object_storage_tls_certificate_file="/private/rgw.crt",
        )
        rendered = environment.from_string(path.read_text()).render(**variables)
        return yaml.safe_load(rendered)

    def test_placement_validator_accepts_exact_hot_and_cold_mapping(self):
        validator = self.load_validator()
        document = self.placement_document()
        self.assertEqual(validator.validate(document), None)

        cases = []
        wrong_hot = self.placement_document()
        wrong_hot["zone"]["placement_pools"][0]["val"]["storage_classes"]["STANDARD"]["data_pool"] = "h0me-rgw-buckets-cold"
        cases.append(wrong_hot)
        missing_cold = self.placement_document()
        del missing_cold["zonegroup"]["placement_targets"][0]["storage_classes"][1]
        cases.append(missing_cold)
        wrong_index = self.placement_document()
        wrong_index["zone"]["placement_pools"][0]["val"]["index_pool"] = "default.rgw.buckets.index"
        cases.append(wrong_index)
        wrong_default = self.placement_document()
        wrong_default["zonegroup"]["default_placement"] = "other"
        cases.append(wrong_default)
        for document in cases:
            with self.subTest(document=document):
                with self.assertRaises(ValueError):
                    validator.validate(document)

    def test_placement_precedes_service_and_no_owner_lifecycle_is_managed(self):
        self.assertIn("radosgw-admin realm get-default", self.tasks_text)
        self.assertIn("radosgw-admin realm create --rgw-realm {{ ceph_object_storage_realm }} --default", self.tasks_text)
        self.assertEqual(self.defaults["ceph_object_storage_realm"], "default")
        self.assertLess(self.tasks_text.index("radosgw-admin realm create"), self.tasks_text.index("radosgw-admin zonegroup create"))
        create_realm = self.task("Create the default local RGW realm")
        self.assertIn("No default realm is set", str(create_realm["when"]))
        self.assertIn("ceph_object_storage_realm_initial.stdout | trim in ['No default realm is set', '']", create_realm["when"])
        conflict = self.task("Require no conflicting default RGW realm")["ansible.builtin.assert"]["that"]
        self.assertIn("'default realm: ' + (ceph_object_storage_realm_declared.stdout | from_json | json_query('id'))", conflict[0])
        self.assertIn("radosgw-admin realm get --rgw-realm", self.tasks_text)
        self.assertIn("radosgw-admin realm default --rgw-realm", self.tasks_text)
        self.assertIn("radosgw-admin zonegroup get", self.tasks_text)
        self.assertIn("radosgw-admin zone get", self.tasks_text)
        self.assertIn("zonegroup placement", self.tasks_text)
        self.assertIn("zone placement", self.tasks_text)
        self.assertIn("validate_rgw_placement.py", self.tasks_text)
        self.assertLess(self.tasks_text.index("zone placement"), self.tasks_text.index("ceph orch apply"))
        self.assertLess(self.tasks_text.index("validate_rgw_placement.py"), self.tasks_text.index("ceph orch apply"))
        self.assertIn("radosgw-admin period get --format json", self.tasks_text)
        self.assertIn("radosgw-admin period update --commit", self.tasks_text)
        self.assertIn("ceph_object_storage_period_zone_ids", self.tasks_text)
        self.assertLess(self.tasks_text.index("Require exact effective RGW placement"), self.tasks_text.index("radosgw-admin period update --commit"))
        self.assertLess(self.tasks_text.index("radosgw-admin period update --commit"), self.tasks_text.index("Read the current RGW service specification"))
        for name in ["Create the default single-site RGW zonegroup", "Create the default single-site RGW zone", "Set the RGW zonegroup as master", "Set the RGW zone as master"]:
            self.assertIn("--master", self.task(name)["ansible.builtin.command"])
        zone_master_condition = self.task("Set the RGW zone as master")["when"]
        self.assertIn("master_zone", zone_master_condition)
        self.assertIn("json_query('id')", zone_master_condition)
        for forbidden in ["PutBucketLifecycleConfiguration", "DeleteBucketLifecycle", "wildcard_enabled", "rgw_frontend_http_port"]:
            self.assertNotIn(forbidden, self.tasks_text)
        main = (ROLE / "tasks/main.yml").read_text()
        self.assertIn("include_tasks: object_storage.yml", main)
        self.assertIn("ceph_object_storage_enabled | bool", main)
        self.assertIn('inventory_hostname == "ceph-01"', main)
        self.assertIn("not ansible_check_mode", main)

    def test_service_spec_is_exact_current_host_management_only_https(self):
        document = self.render_service()
        self.assertEqual(document["service_type"], "rgw")
        self.assertEqual(document["service_id"], "h0me")
        self.assertEqual(document["service_name"], "rgw.h0me")
        self.assertEqual(document["placement"]["hosts"], ["ceph-01", "ceph-02", "ceph-03"])
        self.assertEqual(document["networks"], ["192.168.10.0/24"])
        spec = document["spec"]
        self.assertEqual(spec["rgw_frontend_port"], 9443)
        self.assertEqual(spec["rgw_realm"], "default")
        self.assertEqual(spec["rgw_zonegroup"], "default")
        self.assertEqual(spec["rgw_zone"], "default")
        self.assertIs(spec["ssl"], True)
        self.assertIs(spec["only_bind_port_on_networks"], True)
        self.assertNotIn("rgw_frontend_http_port", spec)
        self.assertNotIn("wildcard_enabled", spec)
        self.assertLess(spec["rgw_frontend_ssl_certificate"].index("PRIVATE KEY"), spec["rgw_frontend_ssl_certificate"].index("CERTIFICATE"))

    def test_tls_is_generated_once_with_exact_sans_and_private_modes(self):
        for name in ["Read local RGW TLS private key", "Read local RGW TLS certificate", "Generate the RGW TLS keypair"]:
            self.assertIs(self.task(name).get("no_log"), True, name)
        generate = self.task("Generate the RGW TLS keypair")
        environment = Environment()
        environment.filters["split"] = lambda value, separator: value.split(separator)
        hostvars = {
            hostname: {"storage_vlans": {10: address}}
            for hostname, address in {
                "ceph-01": "192.168.10.13/24",
                "ceph-02": "192.168.10.14/24",
                "ceph-03": "192.168.10.15/24",
            }.items()
        }
        command = environment.from_string(generate["ansible.builtin.command"]).render(
            **self.defaults,
            hostvars=hostvars,
        )
        for san in ["DNS:localhost", "IP:127.0.0.1", "IP:192.168.10.13", "IP:192.168.10.14", "IP:192.168.10.15"]:
            self.assertIn(san, command)
        self.assertIn("ceph_object_storage_tls_key_stat.stat.exists", str(generate["when"]))
        self.assertIn("ceph_object_storage_tls_certificate_stat.stat.exists", str(generate["when"]))
        pair = self.task("Require a complete RGW TLS keypair or a completely absent pair")["ansible.builtin.assert"]["that"]
        self.assertEqual(len(pair), 1)
        self.assertIn("==", pair[0])
        self.assertEqual(self.task("Protect the RGW TLS private key")["ansible.builtin.file"]["mode"], "0600")
        self.assertEqual(self.task("Write the protected RGW service specification")["ansible.builtin.template"]["mode"], "0600")
        self.assertIs(self.task("Write the protected RGW service specification").get("no_log"), True)
        apply_command = self.task("Apply the RGW service specification")["ansible.builtin.command"]
        self.assertIn("--mount {{ ceph_object_storage_remote_spec_file }}:{{ ceph_object_storage_remote_spec_file }}", apply_command)
        self.assertEqual(self.task("Remove the temporary RGW service specification")["ansible.builtin.file"]["state"], "absent")

    def test_converged_service_comparison_ignores_runtime_fields_but_detects_drift(self):
        validator = self.load_validator()
        desired = self.render_service()
        current = [copy.deepcopy(desired)]
        current[0]["status"] = {"running": 3}
        current[0]["spec"]["rgw_exit_timeout_secs"] = 120
        current[0]["spec"].pop("generate_cert", None)
        current[0]["spec"]["rgw_frontend_ssl_certificate"] = current[0]["spec"]["rgw_frontend_ssl_certificate"].replace("\n", "")
        self.assertEqual(validator.service_differences(current, desired), [])

        changed = copy.deepcopy(current)
        changed[0]["spec"]["rgw_frontend_port"] = 9444
        changed[0]["placement"]["hosts"] = ["ceph-01"]
        self.assertEqual(validator.service_differences(changed, desired), ["placement.hosts", "spec.rgw_frontend_port"])
        unexpected = copy.deepcopy(current)
        unexpected[0]["spec"]["wildcard_enabled"] = True
        unexpected[0]["spec"]["rgw_frontend_http_port"] = 8080
        self.assertEqual(validator.service_differences(unexpected, desired), ["spec.rgw_frontend_http_port", "spec.wildcard_enabled"])
        self.assertEqual(validator.service_differences([], desired), ["service"])
        self.assertEqual(validator.service_differences("\nNo services reported\n", desired), ["service"])
        with self.assertRaises(ValueError):
            validator.service_differences("not json", desired)
        self.assertIn("--service-diff", self.tasks_text)
        self.assertIn("ceph_object_storage_service_diff.rc | int == 2", self.tasks_text)

    def test_period_commits_any_placement_change_and_validates_committed_mapping(self):
        commit = self.task("Commit the local RGW period when the zone is absent")
        self.assertIn("ceph_object_storage_placement_changed | bool", str(commit["when"]))
        self.assertIn("Require committed zonegroup classes and exact local zone placement", self.tasks_text)
        self.assertIn('zone: "{{ ceph_object_storage_zone_final.stdout | from_json }}"', self.tasks_text)
        self.assertIn("ceph_object_storage_period_final", self.tasks_text)
        self.assertIn("validate_rgw_placement.py", self.tasks_text)

    def test_runtime_audit_requires_exact_services_listeners_and_verified_https(self):
        validator = self.load_validator()
        document = {
            "services": [{
                "service_type": "rgw", "service_name": "rgw.h0me", "service_id": "h0me",
                "placement": {"hosts": ["ceph-01", "ceph-02", "ceph-03"]},
                "networks": ["192.168.10.0/24"],
                "spec": {
                    "rgw_realm": "default", "rgw_zonegroup": "default", "rgw_zone": "default",
                    "rgw_frontend_port": 9443, "ssl": True, "only_bind_port_on_networks": True,
                    "rgw_frontend_ssl_certificate": "protected", "rgw_exit_timeout_secs": 120,
                },
            }],
            "daemons": [
                {"hostname": hostname, "ip": address, "ports": [9443], "service_name": "rgw.h0me", "status_desc": "running"}
                for hostname, address in [("ceph-01", "192.168.10.13"), ("ceph-02", "192.168.10.14"), ("ceph-03", "192.168.10.15")]
            ],
        }
        self.assertIsNone(validator.validate_runtime(document))
        wrong = copy.deepcopy(document)
        wrong["daemons"][0]["ip"] = "192.168.1.204"
        with self.assertRaises(ValueError):
            validator.validate_runtime(wrong)
        extra = copy.deepcopy(document)
        extra["services"].append({"service_name": "rgw.unsafe"})
        with self.assertRaises(ValueError):
            validator.validate_runtime(extra)

        for required in ["ceph orch ls --service_type rgw", "--runtime", "ca_path", "https://"]:
            self.assertIn(required, (ROOT / "ansible/roles/prometheus/tasks/audit.yml").read_text())
        self.assertIn("ceph orch ls --service_type rgw", self.tasks_text)
        self.assertIn("ceph_object_storage_daemons.stdout | from_json | length == ceph_object_storage_hosts | length", self.tasks_text)
        self.assertIn("default.rgw.control", self.tasks_text)
        self.assertIn("default.rgw.meta", self.tasks_text)
        self.assertIn("default.rgw.log", self.tasks_text)
        self.assertIn("difference", self.tasks_text)
        self.assertIn("Install the public RGW CA certificate", self.tasks_text)

    def test_object_dashboard_has_named_fresh_pools_and_rgw_inventory(self):
        import json
        path = ROOT / "ansible/roles/grafana/files/ceph-health.json"
        dashboard = json.loads(path.read_text())
        panels = dashboard["panels"]
        expected_titles = {
            "RGW daemon inventory",
            "Hot object pool stored",
            "Cold object pool stored",
            "Hot object pool quota",
            "Cold object pool quota",
            "Hot object quota used",
            "Cold object quota used",
        }
        selected = {panel["title"]: panel for panel in panels if panel.get("title") in expected_titles}
        self.assertEqual(set(selected), expected_titles)
        for panel in selected.values():
            self.assertIn("time() - timestamp(up", panel["targets"][0]["expr"])
        for title in ["Hot object pool stored", "Cold object pool stored", "Hot object pool quota", "Cold object pool quota", "Hot object quota used", "Cold object quota used"]:
            self.assertEqual(selected[title]["targets"][0]["legendFormat"], "{{name}}")
        self.assertEqual(selected["RGW daemon inventory"]["targets"][0]["legendFormat"], "{{ceph_daemon}}")
        self.assertIn("25 GiB", selected["Hot object pool quota"]["description"])
        self.assertIn("250 GiB", selected["Cold object pool quota"]["description"])
        for panel in selected.values():
            position = panel["gridPos"]
            for other in panels:
                if other is panel or "gridPos" not in other:
                    continue
                other_position = other["gridPos"]
                overlaps = (
                    position["x"] < other_position["x"] + other_position["w"] and
                    position["x"] + position["w"] > other_position["x"] and
                    position["y"] < other_position["y"] + other_position["h"] and
                    position["y"] + position["h"] > other_position["y"]
                )
                self.assertFalse(overlaps, f"{panel['title']} overlaps {other.get('title')}")

    def test_localhost_tasks_disable_inventory_become(self):
        def walk(tasks):
            for task in tasks:
                yield task
                for block in ["block", "rescue", "always"]:
                    yield from walk(task.get(block, []))
        credential_path = ROLE / "tasks/rgw_credentials.yml"
        credential_tasks = yaml.safe_load(credential_path.read_text()) if credential_path.exists() else []
        for task in list(walk(self.tasks)) + credential_tasks:
            if task.get("delegate_to") == "localhost":
                with self.subTest(task=task.get("name")):
                    self.assertIs(task.get("become"), False)
                    self.assertIs(task.get("vars", {}).get("ansible_become"), False)

    def test_owner_credentials_are_generated_once_and_saved_without_secret_output(self):
        path = ROLE / "tasks/rgw_credentials.yml"
        self.assertTrue(path.exists())
        text = path.read_text()
        tasks = yaml.safe_load(text)
        self.assertLess(text.index("radosgw-admin user info"), text.index("radosgw-admin user create"))
        for forbidden in ["radosgw-admin user modify", "radosgw-admin key create", "--access-key", "--secret-key"]:
            self.assertNotIn(forbidden, text)
        for task in tasks:
            if any(marker in str(task.get("ansible.builtin.command", "")) for marker in ["radosgw-admin user", "radosgw-admin key"]):
                self.assertIs(task.get("no_log"), True, task["name"])
        save = next(task for task in tasks if task.get("name") == "Save the protected RGW owner credentials")
        self.assertEqual(save["ansible.builtin.copy"]["dest"], "{{ ceph_object_storage_credentials_file }}")
        self.assertEqual(save["ansible.builtin.copy"]["mode"], "0600")
        self.assertEqual(save["delegate_to"], "localhost")
        self.assertIs(save.get("no_log"), True)
        self.assertIn("access_key", str(save))
        self.assertIn("secret_key", str(save))
        self.assertIn("ceph_object_storage_s3_keys | length == 1", text)
        self.assertIn("selectattr('access_key', 'defined')", text)
        self.assertIn("selectattr('secret_key', 'defined')", text)
        self.assertNotIn("selectattr('type', 'equalto', 's3')", text)
        self.assertLess(self.tasks_text.index("Require Ceph health after object storage"), self.tasks_text.index("include_tasks: rgw_credentials.yml"))

    def test_service_readback_requires_three_exact_running_daemons_and_health(self):
        wait = self.task("Wait for the exact running RGW daemon set")
        self.assertIn("ceph orch ps --daemon-type rgw --format json", wait["ansible.builtin.command"])
        self.assertIn("ceph_object_storage_hosts", wait["until"])
        self.assertIn("status_desc", wait["until"])
        self.assertIn("ceph_object_storage_port", self.tasks_text)
        self.assertEqual(self.defaults["ceph_object_storage_port"], 9443)
        self.assertEqual(self.defaults["ceph_object_storage_network"], "192.168.10.0/24")
        self.assertIn("HEALTH_OK", self.tasks_text)
        self.assertIn("ceph osd pool ls detail --format json", self.tasks_text)


if __name__ == "__main__":
    unittest.main()
