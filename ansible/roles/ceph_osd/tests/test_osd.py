import importlib.util
from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class CephOsdSafetyTest(unittest.TestCase):
    def setUp(self):
        self.defaults = yaml.safe_load((ANSIBLE / "roles/ceph_osd/defaults/main.yml").read_text())
        self.tasks_text = (ANSIBLE / "roles/ceph_osd/tasks/main.yml").read_text() + (ANSIBLE / "roles/ceph_osd/tasks/initialize.yml").read_text()
        self.tasks = yaml.safe_load((ANSIBLE / "roles/ceph_osd/tasks/main.yml").read_text())

    def test_explicit_approval_is_required_before_disk_access(self):
        self.assertEqual(self.defaults["ceph_osd_approval"], "")
        approval_task = self.tasks[0]
        self.assertIn('"initialize-" + inventory_hostname + "-approved"', str(approval_task["ansible.builtin.assert"]["that"]))
        self.assertLess(self.tasks_text.index('"initialize-" + inventory_hostname + "-approved"'), self.tasks_text.index("readlink"))

    def test_every_device_is_reconfirmed_before_destruction(self):
        for required in ["expected_model", "expected_size", "smartctl -d {{ ceph_osd_smartctl_type }} --json=c", "model_name", "lsblk", "MOUNTPOINT", "/dev/sda", "readlink", "-usb-"]:
            self.assertIn(required, self.tasks_text)
        self.assertEqual(self.tasks_text.count("smartctl -d {{ ceph_osd_smartctl_type }} --json=c"), 2)
        self.assertEqual(self.defaults["ceph_osd_smartctl_type"], "auto")
        self.assertIn("/dev/disk/by-path/", self.tasks_text)
        self.assertLess(self.tasks_text.index("expected_model"), self.tasks_text.index("ceph orch device zap"))
        self.assertIn("ceph_osd_current_real_device", self.tasks_text)
        self.assertIn("ceph_osd_current_identity", self.tasks_text)
        self.assertIn("ceph_osd_current_capacity", self.tasks_text)
        self.assertIn("ceph_osd_current_mounts", self.tasks_text)
        self.assertLess(self.tasks_text.index("ceph_osd_current_real_device"), self.tasks_text.index("ceph orch device zap"))

    def test_osd_creation_is_sequential_and_health_gated(self):
        self.assertIn("ceph orch device zap", self.tasks_text)
        self.assertIn("--force", self.tasks_text)
        self.assertIn("ceph orch daemon add osd", self.tasks_text)
        self.assertIn("ceph osd stat --format json", self.tasks_text)
        self.assertIn("until:", self.tasks_text)
        self.assertIn("num_up_osds", self.tasks_text)
        self.assertIn("num_in_osds", self.tasks_text)
        self.assertIn("ceph orch device ls", self.tasks_text)
        self.assertIn("json_query('[].devices[]')", self.tasks_text)
        self.assertIn("Created osd(s)", self.tasks_text)
        self.assertIn("ceph osd metadata --format json", self.tasks_text)
        self.assertIn("ceph_osd_current_device.path not in ceph_osd_existing_metadata.stdout", self.tasks_text)
        self.assertLess(self.tasks_text.index("ceph orch ls --service_name osd.default --format json"), self.tasks_text.index("ceph orch device zap"))
        self.assertIn("json_query('[0].unmanaged') == true", self.tasks_text)
        self.assertIn("ceph osd tree --format json", self.tasks_text)
        self.assertIn("current_crush_class", self.tasks_text)
        self.assertIn("ceph osd crush rm-device-class", self.tasks_text)
        self.assertIn("ceph osd crush set-device-class", self.tasks_text)
        self.assertLess(self.tasks_text.index("ceph osd crush rm-device-class"), self.tasks_text.index("ceph osd crush set-device-class"))
        self.assertIn("expected_class", self.tasks_text)
        self.assertIn("no_log: true", self.tasks_text)

    def test_second_host_exact_device_allowlist_and_counts(self):
        ceph01 = yaml.safe_load((ANSIBLE / "inventory/host_vars/ceph-01.yml").read_text())
        ceph02 = yaml.safe_load((ANSIBLE / "inventory/host_vars/ceph-02.yml").read_text())
        self.assertEqual(ceph01["ceph_osd_baseline_osds"], 0)
        self.assertEqual(ceph01["ceph_osd_expected_cluster_osds"], 3)
        self.assertEqual(ceph02["ceph_osd_baseline_osds"], 3)
        self.assertEqual(ceph02["ceph_osd_expected_cluster_osds"], 7)
        expected = [
            ("pci-0000:00:14.0-usb-0:1.1:1.0-scsi-0:0:0:0", "Samsung SSD 850 EVO 500GB", "ssd"),
            ("pci-0000:00:14.0-usb-0:1.4:1.0-scsi-0:0:0:0", "WDC WD5000LPVT-08G33T1", "hdd"),
            ("pci-0000:00:14.0-usb-0:1.2:1.0-scsi-0:0:0:0", "ST9500420ASG", "hdd"),
            ("pci-0000:00:14.0-usb-0:1.3:1.0-scsi-0:0:0:0", "ST500LM021-1KJ152", "hdd"),
        ]
        self.assertEqual(len(ceph02["ceph_osd_devices"]), 4)
        for device, (path, model, device_class) in zip(ceph02["ceph_osd_devices"], expected):
            self.assertEqual(device["path"], f"/dev/disk/by-path/{path}")
            self.assertEqual(device["expected_model"], model)
            self.assertEqual(device["expected_size"], 500107862016)
            self.assertEqual(device["expected_class"], device_class)
        self.assertNotIn("ST2000DM001", str(ceph02["ceph_osd_devices"]))

    def test_delegated_retry_safe_initialization(self):
        self.assertEqual(self.defaults["ceph_osd_admin_host"], "ceph-01")
        self.assertIn('delegate_to: "{{ ceph_osd_admin_host }}"', self.tasks_text)
        self.assertNotIn("path: /etc/ceph/ceph.conf", self.tasks_text)
        self.assertIn("ceph orch host ls --format json", self.tasks_text)
        self.assertIn("ceph_osd_baseline_osds", self.tasks_text)
        self.assertIn("ceph_osd_expected_cluster_osds", self.tasks_text)
        self.assertIn("ceph_osd_baseline_devices", self.tasks_text)
        self.assertIn("hostvars[item]['ceph_osd_devices']", self.tasks_text)
        self.assertNotIn('baseline_hostname: ceph-01', self.tasks_text)
        self.assertIn('cmd: "{{ role_path }}/files/validate_osd_inventory.py"', self.tasks_text)
        self.assertNotIn("ansible.builtin.script", self.tasks_text)
        self.assertIn("ansible_become: false", self.tasks_text)
        self.assertIn("ceph_osd_current_metadata.id", self.tasks_text)
        self.assertIn("status", self.tasks_text)
        self.assertIn("exists", self.tasks_text)
        self.assertLess(self.tasks_text.index("HEALTH_OK"), self.tasks_text.index("ceph orch device zap"))
        self.assertLess(self.tasks_text.index("json_query('[0].unmanaged') == true"), self.tasks_text.index("ceph orch device zap"))
        self.assertNotIn("ceph_osd_current_index | int + 1", self.tasks_text)

    def test_metadata_matching_uses_json_query(self):
        initialize = (ANSIBLE / "roles/ceph_osd/tasks/initialize.yml").read_text()
        self.assertIn('json_query("[?hostname==', initialize)
        self.assertNotIn("selectattr('hostname'", initialize)

    def test_no_automatic_or_unmanaged_fallbacks_exist(self):
        self.assertNotIn("--all-available-devices", self.tasks_text)
        self.assertNotIn("failed_when: false", self.tasks_text)
        self.assertNotIn("ceph orch set-unmanaged osd.default", self.tasks_text)
        self.assertIn("ceph orch ls --service_name osd.default --format json", self.tasks_text)
        self.assertIn("HEALTH_OK", self.tasks_text)

    def test_playbook_targets_only_current_ceph_hosts(self):
        playbook = (ANSIBLE / "playbooks/ceph-osds.yml").read_text()
        self.assertIn("hosts: ceph:&current", playbook)
        self.assertNotIn("planned", playbook)

    def load_inventory_validator(self):
        path = ANSIBLE / "roles/ceph_osd/files/validate_osd_inventory.py"
        self.assertTrue(path.exists())
        self.assertTrue(path.stat().st_mode & 0o111)
        spec = importlib.util.spec_from_file_location("validate_osd_inventory", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def inventory_document(self):
        baseline_paths = [f"/dev/disk/by-path/original-{index}" for index in range(3)]
        target_path = "/dev/disk/by-path/approved-target"
        return {
            "metadata": [
                {"id": index, "hostname": "ceph-01", "device_paths": f"sda={path}"}
                for index, path in enumerate(baseline_paths)
            ],
            "baseline_devices": [{"hostname": "ceph-01", "path": path} for path in baseline_paths],
            "target_hostname": "ceph-02",
            "target_devices": [{"path": target_path}],
            "baseline_osds": 3,
            "expected_cluster_osds": 4,
        }

    def test_inventory_validator_supports_multiple_existing_hosts(self):
        validator = self.load_inventory_validator()
        document = self.inventory_document()
        document["baseline_devices"].append({"hostname": "ceph-02", "path": "/dev/disk/by-path/second-host"})
        document["baseline_osds"] = 4
        document["expected_cluster_osds"] = 5
        document["metadata"].append({"id": 3, "hostname": "ceph-02", "device_paths": "sdb=/dev/disk/by-path/second-host"})

        self.assertEqual(validator.validate(document), {"baseline": 4, "registered_targets": 0})

        wrong_host = self.inventory_document()
        wrong_host["baseline_devices"][0]["hostname"] = "ceph-02"
        with self.assertRaises(ValueError):
            validator.validate(wrong_host)

    def test_inventory_validator_accepts_only_exact_baseline_and_approved_sets(self):
        validator = self.load_inventory_validator()
        validator.validate(self.inventory_document())

        wrong_baseline = self.inventory_document()
        wrong_baseline["metadata"][0]["device_paths"] = "sda=/dev/disk/by-path/unrelated"
        with self.assertRaises(ValueError):
            validator.validate(wrong_baseline)

        duplicate_target = self.inventory_document()
        duplicate_target["metadata"].append({"id": 3, "hostname": "ceph-02", "device_paths": "sdb=/dev/disk/by-path/approved-target"})
        duplicate_target["metadata"].append({"id": 4, "hostname": "ceph-02", "device_paths": "sdb=/dev/disk/by-path/approved-target"})
        with self.assertRaises(ValueError):
            validator.validate(duplicate_target)

        unexpected = self.inventory_document()
        unexpected["metadata"].append({"id": 5, "hostname": "ceph-02", "device_paths": "sdb=/dev/disk/by-path/unexpected"})
        with self.assertRaises(ValueError):
            validator.validate(unexpected)

        wrong_total = self.inventory_document()
        wrong_total["expected_cluster_osds"] = 5
        with self.assertRaises(ValueError):
            validator.validate(wrong_total)

    def test_final_status_output_is_private(self):
        tasks = yaml.safe_load((ANSIBLE / "roles/ceph_osd/tasks/main.yml").read_text())
        task = next(task for task in tasks if task["name"] == "Read final Ceph health")
        self.assertTrue(task.get("no_log"))


if __name__ == "__main__":
    unittest.main()
