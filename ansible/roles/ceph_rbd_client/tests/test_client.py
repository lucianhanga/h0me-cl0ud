import importlib.util
from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"
VALIDATOR = ANSIBLE / "roles/ceph_rbd_client/files/validate_rbd_state.py"


class RbdStateValidatorTest(unittest.TestCase):
    def load_validator(self):
        self.assertTrue(VALIDATOR.exists(), f"missing {VALIDATOR}")
        spec = importlib.util.spec_from_file_location("validate_rbd_state", VALIDATOR)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def auth_document(self):
        return [{
            "entity": "client.cmp-01",
            "key": "test-only-key",
            "caps": {
                "mon": "profile rbd",
                "osd": [
                    "profile rbd pool=h0me-ssd",
                    "profile rbd pool=h0me-hdd",
                ],
            },
        }]

    def test_auth_accepts_only_the_scoped_cmp01_identity(self):
        validator = self.load_validator()
        validator.validate_auth(self.auth_document())

        cases = []
        wrong_entity = self.auth_document()
        wrong_entity[0]["entity"] = "client.admin"
        cases.append(wrong_entity)
        missing_key = self.auth_document()
        missing_key[0]["key"] = ""
        cases.append(missing_key)
        wildcard_mon = self.auth_document()
        wildcard_mon[0]["caps"]["mon"] = "allow *"
        cases.append(wildcard_mon)
        manager = self.auth_document()
        manager[0]["caps"]["mgr"] = "allow *"
        cases.append(manager)
        missing_pool = self.auth_document()
        missing_pool[0]["caps"]["osd"] = ["profile rbd pool=h0me-ssd"]
        cases.append(missing_pool)
        additional_pool = self.auth_document()
        additional_pool[0]["caps"]["osd"].append("profile rbd pool=h0me-rgw-buckets-hot")
        cases.append(additional_pool)
        wildcard_pool = self.auth_document()
        wildcard_pool[0]["caps"]["osd"] = "allow rw"
        cases.append(wildcard_pool)

        for document in cases:
            with self.subTest(document=document):
                with self.assertRaises(ValueError):
                    validator.validate_auth(document)

    def test_device_resolution_requires_exactly_one_matching_image(self):
        validator = self.load_validator()
        matching = {"pool": "h0me-ssd", "image": "disposable-image", "device": "/dev/rbd7"}
        other = {"pool": "h0me-ssd", "image": "existing-vm", "device": "/dev/rbd0"}
        self.assertEqual(validator.mapped_device([other, matching], "h0me-ssd", "disposable-image"), "/dev/rbd7")

        for devices in [[], [other], [matching, matching]]:
            with self.subTest(devices=devices):
                with self.assertRaises(ValueError):
                    validator.mapped_device(devices, "h0me-ssd", "disposable-image")

    def test_absent_device_check_distinguishes_zero_from_any_mapping(self):
        validator = self.load_validator()
        matching = {"pool": "h0me-ssd", "image": "disposable-image", "device": "/dev/rbd7"}
        other = {"pool": "h0me-ssd", "image": "existing-vm", "device": "/dev/rbd0"}
        validator.require_no_device([other], "h0me-ssd", "disposable-image")
        for devices in [[matching], [matching, matching]]:
            with self.subTest(devices=devices):
                with self.assertRaises(ValueError):
                    validator.require_no_device(devices, "h0me-ssd", "disposable-image")


class RbdClientConfigurationTest(unittest.TestCase):
    def test_playbook_targets_only_cmp01_and_delegates_auth_to_ceph01(self):
        path = ANSIBLE / "playbooks/ceph-rbd-client.yml"
        self.assertTrue(path.exists(), f"missing {path}")
        text = path.read_text()
        playbook = yaml.safe_load(text)
        self.assertEqual(playbook[0]["hosts"], "compute:&current")
        self.assertEqual(playbook[0]["serial"], 1)
        self.assertIn("ansible_play_hosts | length == 1", text)
        self.assertIn('inventory_hostname == "cmp-01"', text)
        self.assertIn("roles:", text)
        self.assertIn("ceph_rbd_client", text)

        tasks_path = ANSIBLE / "roles/ceph_rbd_client/tasks/main.yml"
        self.assertTrue(tasks_path.exists())
        tasks = tasks_path.read_text()
        self.assertIn("delegate_to: ceph-01", tasks)
        self.assertIn("client.cmp-01", tasks)
        self.assertIn("profile rbd pool=h0me-ssd", tasks)
        self.assertIn("profile rbd pool=h0me-hdd", tasks)
        self.assertIn("profile rbd", tasks)

    def test_client_secrets_and_mutation_boundaries_are_explicit(self):
        tasks_path = ANSIBLE / "roles/ceph_rbd_client/tasks/main.yml"
        self.assertTrue(tasks_path.exists())
        tasks = yaml.safe_load(tasks_path.read_text())
        keyring = next(task for task in tasks if task["name"] == "Install the protected cmp-01 keyring")
        self.assertTrue(keyring.get("no_log"))
        self.assertEqual(keyring["ansible.builtin.copy"]["mode"], "0600")

        auth_tasks = [task for task in tasks if "CephX" in task["name"]]
        self.assertGreaterEqual(len(auth_tasks), 4)
        for task in auth_tasks:
            self.assertTrue(task.get("no_log"), task["name"])

        text = tasks_path.read_text()
        self.assertIn("ceph-common", text)
        self.assertIn("ls h0me-rgw-buckets-hot", text)
        self.assertIn("permission denied", text.lower())
        for forbidden in [
            "ceph osd pool set", "ceph osd pool create", "ceph orch apply", "openstack",
            "routeros", "shutdown", "reboot", "mkfs", "rbd rm", "rbd device map",
        ]:
            self.assertNotIn(forbidden, text)

        host = yaml.safe_load((ANSIBLE / "inventory/host_vars/cmp-01.yml").read_text())
        self.assertTrue(host["ceph_rbd_client_enabled"])


class RbdAcceptanceSafetyTest(unittest.TestCase):
    def test_acceptance_guards_raw_io_and_verifies_cleanup(self):
        path = ANSIBLE / "playbooks/ceph-rbd-acceptance.yml"
        self.assertTrue(path.exists(), f"missing {path}")
        text = path.read_text()
        self.assertEqual(text.count("lookup('ansible.builtin.uuid')"), 1)
        self.assertIn("h0me-rbd-acceptance-cmp-01-", text)
        self.assertIn("16M", text)
        self.assertEqual(text.count("--image-feature"), 1)
        self.assertIn("layering", text)
        self.assertLess(text.index("ceph_rbd_acceptance_validator }} device"), text.index("dd if="))
        self.assertIn("bs=1M", text)
        self.assertIn("count=1", text)
        self.assertIn("conv=fsync", text)
        self.assertIn("checksum", text)
        self.assertIn("always:", text)
        self.assertGreaterEqual(text.count("device list"), 3)
        self.assertIn("ceph_rbd_acceptance_validator }} absent", text)
        self.assertLess(text.index("always:"), text.index("ceph_rbd_acceptance_validator }} absent"))
        self.assertLess(text.index("ceph_rbd_acceptance_validator }} absent"), text.index("- rm"))
        self.assertIn("ceph_rbd_acceptance_final_image.rc != 0", text)
        for forbidden in ["mkfs", "--force", "/dev/rbd0", "openstack", "reboot", "shutdown"]:
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
