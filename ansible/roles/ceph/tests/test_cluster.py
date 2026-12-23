import importlib.util
from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class CephClusterConfigTest(unittest.TestCase):
    def test_release_and_image_are_pinned(self):
        group_vars = yaml.safe_load((ANSIBLE / "inventory/group_vars/all.yml").read_text())
        defaults = yaml.safe_load((ANSIBLE / "roles/ceph/defaults/main.yml").read_text())
        self.assertEqual(group_vars["ceph_version"], "20.2.5")
        self.assertEqual(defaults["ceph_cephadm_checksum"], "sha256:4cc603527d44ad8e753e1ed8a8e65cdcc05584fed74d1407425e0ae17ae13f55")
        self.assertEqual(
            defaults["ceph_image"],
            "quay.io/ceph/ceph:v20.2.5@sha256:4337ac8ac81d40df136e5eac92ca53bb52360a5e039f3d1f7935e729eb5ef42c",
        )
        self.assertNotIn("latest", defaults["ceph_image"])

    def test_playbook_targets_only_current_ceph_hosts(self):
        playbook = (ANSIBLE / "playbooks/ceph.yml").read_text()
        self.assertIn("hosts: ceph:&current", playbook)
        self.assertNotIn("planned", playbook)

    def test_prerequisites_and_secret_safe_ssh_bootstrap(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/ceph/defaults/main.yml").read_text())
        tasks = (ANSIBLE / "roles/ceph/tasks/main.yml").read_text()
        for package in ["podman", "chrony", "lvm2", "smartmontools"]:
            self.assertIn(package, defaults["ceph_required_packages"])
        self.assertIn("checksum: \"{{ ceph_cephadm_checksum }}\"", tasks)
        self.assertIn("ssh-keygen -t ed25519", tasks)
        self.assertEqual(defaults["ceph_ssh_private_key"], "/etc/ceph/cephadm.id_ed25519")
        self.assertIn("ansible.builtin.slurp", tasks)
        self.assertIn("no_log: true", tasks)
        self.assertNotIn("/latest/", tasks)

    def test_constrained_lab_and_disabled_exposure_defaults(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/ceph/defaults/main.yml").read_text())
        self.assertTrue(defaults["ceph_skip_dashboard"])
        self.assertTrue(defaults["ceph_skip_monitoring_stack"])
        self.assertEqual(defaults["ceph_osd_memory_target"], 2147483648)
        self.assertFalse(defaults["ceph_osd_memory_autotune"])
        self.assertEqual(defaults.get("ceph_control_plane_hosts"), ["ceph-01", "ceph-02", "ceph-03"])
        self.assertEqual(defaults["ceph_control_plane_counts"], {"mon": 3, "mgr": 3})
        networks = yaml.safe_load((ANSIBLE / "inventory/group_vars/ceph.yml").read_text())
        self.assertEqual(networks["ceph_expected_default_route"], "default via 192.168.1.1 dev wlp3s0")

    def test_exact_external_device_allowlist(self):
        variables = yaml.safe_load((ANSIBLE / "inventory/host_vars/ceph-01.yml").read_text())
        devices = variables["ceph_osd_devices"]
        self.assertEqual(len(devices), 3)
        expected = [
            ("pci-0000:00:15.0-usb-0:5.1:1.0-scsi-0:0:0:0", "WDC WD10JFCX-68N6GN0", 1000204886016, "hdd"),
            ("pci-0000:00:15.0-usb-0:5.2:1.0-scsi-0:0:0:0", "TOSHIBA MK5061GSY", 500107862016, "hdd"),
            ("pci-0000:00:15.0-usb-0:5.4:1.0-scsi-0:0:0:0", "Samsung SSD 860 QVO 1TB", 1000204886016, "ssd"),
        ]
        for device, (path, model, size, device_class) in zip(devices, expected):
            self.assertEqual(device["path"], f"/dev/disk/by-path/{path}")
            self.assertEqual(device["expected_model"], model)
            self.assertEqual(device["expected_size"], size)
            self.assertEqual(device["expected_class"], device_class)
        self.assertNotIn("/dev/sda", str(devices))
        self.assertEqual(variables["ceph_osd_smartctl_type"], "sat")

    def test_role_preserves_wifi_and_storage_routing(self):
        tasks = (ANSIBLE / "roles/ceph/tasks/main.yml").read_text()
        self.assertNotIn("netplan", tasks)
        self.assertIn("ip route show default", tasks)
        self.assertIn("ceph_expected_default_route", tasks)
        self.assertIn("storage_interface", tasks)
        self.assertIn("storage_vlans", tasks)
        self.assertNotIn("192.168.30.212/24", tasks)
        self.assertNotIn("192.168.40.212/24", tasks)
        self.assertNotIn("enp2s0.30", tasks)
        self.assertNotIn("enp2s0.40", tasks)
        for forbidden in ["ip route add", "ip route delete", "ip route replace"]:
            self.assertNotIn(forbidden, tasks)

    def test_bootstrap_is_opt_in_for_the_initial_host_only(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/ceph/defaults/main.yml").read_text())
        self.assertFalse(defaults["ceph_bootstrap"])
        host = yaml.safe_load((ANSIBLE / "inventory/host_vars/ceph-01.yml").read_text())
        self.assertTrue(host["ceph_bootstrap"])
        main = (ANSIBLE / "roles/ceph/tasks/main.yml").read_text()
        self.assertIn("ceph_bootstrap | bool", main)

    def test_bootstrap_is_guarded_and_secret_safe(self):
        main = (ANSIBLE / "roles/ceph/tasks/main.yml").read_text()
        self.assertIn("include_tasks: bootstrap.yml", main)
        bootstrap = (ANSIBLE / "roles/ceph/tasks/bootstrap.yml").read_text()
        self.assertIn("path: /etc/ceph/ceph.conf", bootstrap)
        self.assertIn("not ceph_existing_config.stat.exists", bootstrap)
        self.assertIn("bootstrap", bootstrap)
        self.assertIn("--single-host-defaults", bootstrap)
        self.assertIn("--skip-dashboard", bootstrap)
        self.assertIn("--skip-monitoring-stack", bootstrap)
        self.assertIn("--ssh-user", bootstrap)
        self.assertIn("no_log: true", bootstrap)

    def test_bootstrap_network_memory_and_health_contract(self):
        bootstrap = (ANSIBLE / "roles/ceph/tasks/bootstrap.yml").read_text()
        networks = yaml.safe_load((ANSIBLE / "inventory/group_vars/ceph.yml").read_text())
        self.assertEqual(networks["ceph_public_network"], "192.168.30.0/24")
        self.assertEqual(networks["ceph_cluster_network"], "192.168.40.0/24")
        defaults = yaml.safe_load((ANSIBLE / "roles/ceph/defaults/main.yml").read_text())
        desired = str(defaults["ceph_desired_settings"])
        self.assertIn("{{ ceph_public_network }}", desired)
        self.assertTrue(all(setting.get("get_who") == "mon" for setting in defaults["ceph_desired_settings"][:5]))
        self.assertIn("{{ ceph_cluster_network }}", desired)
        self.assertIn("{{ ceph_mon_ip }}", bootstrap)
        self.assertIn("osd_memory_target", desired)
        self.assertIn("osd_memory_target_autotune", desired)
        self.assertIn("ceph_osd_memory_target", desired)
        self.assertIn("ceph_osd_memory_autotune", desired)
        self.assertIn("ceph status --format json", bootstrap)
        self.assertIn("ceph mon dump --format json", bootstrap)
        self.assertIn("ceph orch apply {{ item.item }} --placement '{{ ceph_control_plane_hosts | join(' ') }}'", bootstrap)
        self.assertNotIn("ceph orch apply {{ item.item }} {{ ceph_control_plane_counts[item.item] }}", bootstrap)
        self.assertIn("- mon\n    - mgr", bootstrap)
        self.assertIn("ceph version", bootstrap)
        self.assertIn("ceph_version", bootstrap)
        self.assertIn("ceph_control_plane_counts.mon", bootstrap)
        self.assertIn("ceph_control_plane_counts[item.item]", bootstrap)
        self.assertIn("ceph_control_placements", bootstrap)
        self.assertIn("ceph_control_placement_readback", bootstrap)
        self.assertIn("placement.hosts", bootstrap)
        self.assertIn("ceph mgr dump --format json", bootstrap)
        self.assertIn("json_query('health.status') == 'HEALTH_OK'", bootstrap)
        self.assertIn("json_query('quorum') | length == ceph_control_plane_counts.mon", bootstrap)
        self.assertIn("json_query('active_name')", bootstrap)
        self.assertIn("json_query('standbys') | length == 2", bootstrap)
        self.assertIn("json_query('[].status_desc') | unique | list == ['running']", bootstrap)
        self.assertIn("item.value | string | lower", bootstrap)

    def test_control_plane_uses_exact_reviewed_current_hosts(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/ceph/defaults/main.yml").read_text())
        inventory = yaml.safe_load((ANSIBLE / "inventory/hosts.yml").read_text())["all"]["children"]
        reviewed = ["ceph-01", "ceph-02", "ceph-03"]
        current_ceph = set(inventory["ceph"]["hosts"]) & set(inventory["current"]["hosts"])
        self.assertEqual(defaults.get("ceph_control_plane_hosts"), reviewed)
        self.assertEqual(current_ceph, set(reviewed))

        join = (ANSIBLE / "roles/ceph/tasks/join.yml").read_text()
        self.assertNotIn("_admin", join)
        bootstrap = yaml.safe_load((ANSIBLE / "roles/ceph/tasks/bootstrap.yml").read_text())
        apply_tasks = [
            task for task in bootstrap
            if "ceph orch apply" in str(task.get("ansible.builtin.command", ""))
        ]
        self.assertEqual(len(apply_tasks), 1)
        command = apply_tasks[0]["ansible.builtin.command"]
        self.assertIn("{{ ceph_control_plane_hosts | join(' ') }}", command)
        self.assertNotIn("*", command)
        self.assertNotIn("all-available-host", command)

        assertions = str([
            task["ansible.builtin.assert"]["that"]
            for task in bootstrap if "ansible.builtin.assert" in task
        ])
        self.assertIn("groups['ceph'] | intersect(groups['current']) | sort", assertions)
        self.assertIn("json_query('mons[].name') | sort", assertions)
        self.assertIn("json_query('[].hostname') | sort", assertions)
        self.assertIn("json_query('active_name') | length > 0", assertions)
        self.assertIn("json_query('standbys') | length == 2", assertions)

        daemon_read = next(task for task in bootstrap if task["name"] == "Read MON and MGR daemons")
        self.assertIn("ceph_control_daemons.stdout", daemon_read["until"])
        self.assertIn("ceph_control_plane_counts[item]", daemon_read["until"])
        self.assertNotIn("item.stdout", daemon_read["until"])
        self.assertNotIn("item.item", daemon_read["until"])

    def test_device_class_pool_policy(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/ceph/defaults/main.yml").read_text())
        ceph01 = yaml.safe_load((ANSIBLE / "inventory/host_vars/ceph-01.yml").read_text())
        ceph02 = yaml.safe_load((ANSIBLE / "inventory/host_vars/ceph-02.yml").read_text())
        self.assertIn("ceph_manage_pools", defaults)
        self.assertFalse(defaults["ceph_manage_pools"])
        self.assertTrue(ceph01["ceph_manage_pools"])
        self.assertFalse(ceph02.get("ceph_manage_pools", False))
        common = {"pg_num": 8, "size": 2, "min_size": 1, "pg_autoscale_mode": "off"}
        self.assertEqual(ceph01["ceph_pools"], [
            {"name": "h0me-ssd", "device_class": "ssd", **common, "application": "rbd"},
            {"name": "h0me-hdd", "device_class": "hdd", **common, "application": "rbd"},
            {"name": "h0me-openstack-images", "device_class": "ssd", **common, "application": "rbd"},
            {"name": "h0me-openstack-volumes", "device_class": "ssd", **common, "application": "rbd"},
            {"name": "h0me-openstack-vms", "device_class": "ssd", **common, "application": "rbd"},
            {"name": ".rgw.root", "device_class": "ssd", **common, "application": "rgw"},
            {"name": "h0me-rgw-control", "device_class": "ssd", **common, "application": "rgw"},
            {"name": "h0me-rgw-meta", "device_class": "ssd", **common, "application": "rgw"},
            {"name": "h0me-rgw-log", "device_class": "ssd", **common, "application": "rgw"},
            {"name": "h0me-rgw-buckets-index", "device_class": "ssd", **common, "application": "rgw"},
            {"name": "h0me-rgw-buckets-non-ec", "device_class": "ssd", **common, "application": "rgw"},
            {"name": "h0me-rgw-buckets-hot", "device_class": "ssd", **common, "application": "rgw", "quota_max_bytes": 26843545600},
            {"name": "h0me-rgw-buckets-cold", "device_class": "hdd", **common, "application": "rgw", "quota_max_bytes": 268435456000},
            {"name": "default.rgw.control", "device_class": "ssd", **common, "application": "rgw"},
            {"name": "default.rgw.meta", "device_class": "ssd", **common, "application": "rgw"},
            {"name": "default.rgw.log", "device_class": "ssd", **common, "application": "rgw"},
        ])
        self.assertFalse(defaults["ceph_object_storage_enabled"])
        self.assertTrue(ceph01["ceph_object_storage_enabled"])
        self.assertFalse(ceph02.get("ceph_object_storage_enabled", False))
        self.assertEqual(ceph02["ceph_osd_smartctl_type"], "sat")
        self.assertTrue(all("-usb-0:2." in device["path"] for device in ceph02["ceph_osd_devices"]))

        pools_path = ANSIBLE / "roles/ceph/tasks/pools.yml"
        self.assertTrue(pools_path.exists())
        pools = pools_path.read_text()
        self.assertIsInstance(yaml.safe_load(pools), list)
        validator = (ANSIBLE / "roles/ceph/files/validate_pool_policy.py").read_text()
        self.assertLess(pools.index("ceph osd crush rule dump"), pools.index("ceph osd crush rule create-replicated"))
        self.assertIn("default host {{ item.device_class }}", pools)
        self.assertIn("chooseleaf_firstn", validator)
        self.assertIn("item_name", validator)
        self.assertIn("default~", validator)
        self.assertNotIn("map(attribute='class')", validator)
        self.assertLess(pools.index("ceph osd pool ls detail --format json"), pools.index("ceph osd pool create"))
        for setting in ["size", "min_size", "pg_num", "pg_autoscale_mode", "crush_rule"]:
            self.assertIn(setting, pools)
        self.assertIn("rule_id", pools)
        self.assertLess(pools.index("pg_autoscale_mode"), pools.index("ceph_pools | product"))
        self.assertIn("product(['size', 'min_size', 'pg_num'])", pools)
        self.assertIn("application_metadata", pools)
        self.assertIn("ceph osd pool application enable", pools)
        self.assertIn("HEALTH_OK", pools)
        self.assertNotIn("ansible.builtin.script", pools)
        self.assertIn("ansible_become: false", pools)
        self.assertIn("Wait for each requested pool PG count", pools)
        self.assertNotIn("pgp_num", pools)
        self.assertIn("ceph df --format json", pools)
        self.assertIn("--quota-changes-only", pools)
        self.assertLess(pools.index("--quota-changes-only"), pools.index("ceph osd pool set-quota"))
        self.assertLess(pools.index("ceph df --format json"), pools.index("ceph osd pool set-quota"))

    def test_secure_cluster_join(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/ceph/defaults/main.yml").read_text())
        ceph01 = yaml.safe_load((ANSIBLE / "inventory/host_vars/ceph-01.yml").read_text())
        ceph02 = yaml.safe_load((ANSIBLE / "inventory/host_vars/ceph-02.yml").read_text())
        self.assertIn("ceph_join_existing", defaults)
        self.assertFalse(defaults["ceph_join_existing"])
        self.assertFalse(ceph01.get("ceph_join_existing", False))
        self.assertTrue(ceph02["ceph_join_existing"])

        main = (ANSIBLE / "roles/ceph/tasks/main.yml").read_text()
        self.assertIn('inventory_hostname != "ceph-01"', main)
        self.assertIn("delegate_to: ceph-01", main)
        self.assertIn("src: /etc/ceph/cephadm.id_ed25519.pub", main)
        self.assertIn("no_log: true", main)
        self.assertIn("ceph_public_key if inventory_hostname == 'ceph-01' else ceph_cluster_public_key", main)

        join_path = ANSIBLE / "roles/ceph/tasks/join.yml"
        self.assertTrue(join_path.exists())
        join = join_path.read_text()
        self.assertLess(join.index("osd.default"), join.index("ceph orch host add"))
        self.assertLess(join.index("ceph orch host ls --format json"), join.index("ceph orch host add"))
        self.assertIn("inventory_hostname", join)
        self.assertIn("storage_vlans[30]", join)
        self.assertIn("unmanaged", join)
        self.assertIn("HEALTH_OK", join)
        self.assertNotIn("_admin", join)

    def test_third_host_is_current_and_joins_without_control_plane_privileges(self):
        inventory = yaml.safe_load((ANSIBLE / "inventory/hosts.yml").read_text())["all"]["children"]
        host = inventory["ceph"]["hosts"]["ceph-03"]
        path = ANSIBLE / "inventory/host_vars/ceph-03.yml"
        variables = yaml.safe_load(path.read_text()) if path.exists() else {}

        self.assertEqual(host["deployment_status"], "current")
        self.assertIn("ceph-03", inventory["current"]["hosts"])
        self.assertNotIn("ceph-03", inventory["planned"]["hosts"])
        self.assertTrue(variables.get("ceph_join_existing"))
        self.assertFalse(variables.get("ceph_bootstrap", False))
        self.assertFalse(variables.get("ceph_manage_pools", False))
        self.assertNotIn("ceph_pools", variables)
        self.assertEqual(variables.get("ceph_osd_baseline_osds"), 7)
        self.assertEqual(variables.get("ceph_osd_expected_cluster_osds"), 9)
        self.assertEqual(variables.get("ceph_osd_smartctl_type"), "sat")
        devices = variables.get("ceph_osd_devices", [])
        self.assertEqual(len(devices), 2)
        for device, lun in zip(devices, [0, 1]):
            self.assertEqual(device["path"], f"/dev/disk/by-path/pci-0000:00:14.0-usb-0:1:1.0-scsi-0:0:0:{lun}")
            self.assertEqual(device["expected_model"], "TOSHIBA MQ01ABD050")
            self.assertEqual(device["expected_size"], 500107862016)
            self.assertEqual(device["expected_class"], "hdd")

    def load_pool_validator(self):
        path = ANSIBLE / "roles/ceph/files/validate_pool_policy.py"
        self.assertTrue(path.exists())
        self.assertTrue(path.stat().st_mode & 0o111)
        spec = importlib.util.spec_from_file_location("validate_pool_policy", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def pool_policy_document(self):
        declaration = {"name": "h0me-ssd", "device_class": "ssd", "pg_num": 8, "size": 2, "min_size": 1, "pg_autoscale_mode": "off", "application": "rbd"}
        return {
            "declarations": [declaration],
            "rules": [{"rule_id": 1, "rule_name": "h0me-ssd", "type": 1, "steps": [
                {"op": "take", "item_name": "default~ssd"},
                {"op": "chooseleaf_firstn", "num": 0, "type": "host"},
                {"op": "emit"},
            ]}],
            "pools": [{"pool_name": "h0me-ssd", "type": 1, "size": 2, "min_size": 1, "pg_num": 8, "pg_autoscale_mode": "off", "crush_rule": 1, "application_metadata": {"rbd": {}}}],
        }

    def test_pool_validator_rejects_incorrect_existing_structures(self):
        validator = self.load_pool_validator()
        validator.validate(self.pool_policy_document())

        cases = []
        wrong_rule_type = self.pool_policy_document()
        wrong_rule_type["rules"][0]["type"] = 3
        cases.append(wrong_rule_type)
        extra_step = self.pool_policy_document()
        extra_step["rules"][0]["steps"].append({"op": "emit"})
        cases.append(extra_step)
        wrong_chooseleaf = self.pool_policy_document()
        wrong_chooseleaf["rules"][0]["steps"][1]["num"] = 1
        cases.append(wrong_chooseleaf)
        nonnumeric_rule = self.pool_policy_document()
        nonnumeric_rule["rules"][0]["rule_id"] = "invalid"
        cases.append(nonnumeric_rule)
        wrong_pool_type = self.pool_policy_document()
        wrong_pool_type["pools"][0]["type"] = 3
        cases.append(wrong_pool_type)
        nonnumeric_pool_rule = self.pool_policy_document()
        nonnumeric_pool_rule["pools"][0]["crush_rule"] = "invalid"
        cases.append(nonnumeric_pool_rule)
        for document in cases:
            with self.subTest(document=document):
                with self.assertRaises(ValueError):
                    validator.validate(document)

        correction = self.pool_policy_document()
        correction["pools"][0]["size"] = 3
        validator.validate(correction, structure_only=True)

        wrong_rule = self.pool_policy_document()
        wrong_rule["pools"][0]["crush_rule"] = 99
        validator.validate(wrong_rule, structure_only=True)
        with self.assertRaises(ValueError):
            validator.validate(wrong_rule)

    def test_pool_validator_enforces_only_declared_quotas(self):
        validator = self.load_pool_validator()
        document = self.pool_policy_document()
        document["declarations"][0]["quota_max_bytes"] = 100
        document["pools"][0]["quota_max_bytes"] = 100
        validator.validate(document)

        for wrong_quota in [0, 99, 101]:
            wrong = self.pool_policy_document()
            wrong["declarations"][0]["quota_max_bytes"] = 100
            wrong["pools"][0]["quota_max_bytes"] = wrong_quota
            with self.subTest(wrong_quota=wrong_quota):
                with self.assertRaises(ValueError):
                    validator.validate(wrong)

        missing = self.pool_policy_document()
        missing["declarations"][0]["quota_max_bytes"] = 100
        missing["pools"][0]["quota_max_bytes"] = 0
        with self.assertRaises(ValueError):
            validator.validate(missing)

        undeclared = self.pool_policy_document()
        undeclared["pools"][0]["quota_max_bytes"] = 0
        validator.validate(undeclared)

    def test_quota_reduction_cannot_shrink_below_stored_data(self):
        validator = self.load_pool_validator()
        declaration = {"name": "h0me-rgw-buckets-hot", "quota_max_bytes": 100}
        validator.require_safe_quota(declaration, 99)
        validator.require_safe_quota(declaration, 100)
        with self.assertRaises(ValueError):
            validator.require_safe_quota(declaration, 101)
        validator.require_safe_quota({"name": "h0me-ssd"}, 1024)

    def test_disk_audit_is_exact_host_and_read_only(self):
        path = ANSIBLE / "playbooks/ceph-disk-audit.yml"
        self.assertTrue(path.exists())
        text = path.read_text()
        playbook = yaml.safe_load(text)
        self.assertEqual(playbook[0]["hosts"], "ceph:&current")
        self.assertIn("ansible_play_hosts | length == 1", text)
        for expected in ["readlink -f", "smartctl", "--json=c -i -H -A", "lsblk", "ceph osd metadata --format json", "delegate_to: ceph-01"]:
            self.assertIn(expected, text)
        for forbidden in ["zap", "ceph-volume", "ceph orch apply", "reboot", "shutdown", "lvremove", "wipefs", "--test", "serial"]:
            self.assertNotIn(forbidden, text)
        def walk(tasks):
            for task in tasks:
                yield task
                for block in ["block", "rescue", "always"]:
                    yield from walk(task.get(block, []))
        for task in walk(playbook[0]["tasks"]):
            if "ansible.builtin.command" in task:
                self.assertIs(task["changed_when"], False, task["name"])

    def test_routine_status_output_is_private(self):
        bootstrap = yaml.safe_load((ANSIBLE / "roles/ceph/tasks/bootstrap.yml").read_text())
        for name in ["Read Ceph cluster status", "Read the MON address map"]:
            task = next(task for task in bootstrap if task["name"] == name)
            self.assertTrue(task.get("no_log"), name)


if __name__ == "__main__":
    unittest.main()
