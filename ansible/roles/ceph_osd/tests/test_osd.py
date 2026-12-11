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
        self.assertIn("initialize-ceph-01-approved", str(approval_task["ansible.builtin.assert"]["that"]))
        self.assertLess(self.tasks_text.index("initialize-ceph-01-approved"), self.tasks_text.index("readlink"))

    def test_every_device_is_reconfirmed_before_destruction(self):
        for required in ["expected_model", "expected_size", "smartctl --json=c", "model_name", "lsblk", "MOUNTPOINT", "/dev/sda", "readlink", "-usb-"]:
            self.assertIn(required, self.tasks_text)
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
        self.assertLess(self.tasks_text.index("Created osd(s)"), self.tasks_text.rindex("ceph orch set-unmanaged osd.default"))
        self.assertLess(self.tasks_text.rindex("ceph orch set-unmanaged osd.default"), self.tasks_text.index("ceph osd stat --format json"))
        self.assertIn("json_query('[0].unmanaged') == true", self.tasks_text)
        self.assertIn("ceph osd tree --format json", self.tasks_text)
        self.assertIn("current_crush_class", self.tasks_text)
        self.assertIn("ceph osd crush rm-device-class", self.tasks_text)
        self.assertIn("ceph osd crush set-device-class", self.tasks_text)
        self.assertLess(self.tasks_text.index("ceph osd crush rm-device-class"), self.tasks_text.index("ceph osd crush set-device-class"))
        self.assertIn("expected_class", self.tasks_text)
        self.assertIn("no_log: true", self.tasks_text)

    def test_no_automatic_or_unmanaged_fallbacks_exist(self):
        self.assertNotIn("--all-available-devices", self.tasks_text)
        self.assertNotIn("failed_when: false", self.tasks_text)
        self.assertIn("ceph orch set-unmanaged osd.default", self.tasks_text)
        self.assertIn("HEALTH_OK", self.tasks_text)

    def test_playbook_targets_only_current_ceph_hosts(self):
        playbook = (ANSIBLE / "playbooks/ceph-osds.yml").read_text()
        self.assertIn("hosts: ceph:&current", playbook)
        self.assertNotIn("planned", playbook)

    def test_final_status_output_is_private(self):
        tasks = yaml.safe_load((ANSIBLE / "roles/ceph_osd/tasks/main.yml").read_text())
        task = next(task for task in tasks if task["name"] == "Read final Ceph health")
        self.assertTrue(task.get("no_log"))


if __name__ == "__main__":
    unittest.main()
