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
        combined = self.auth_document()
        combined[0]["caps"]["osd"] = "profile rbd pool=h0me-hdd, profile rbd pool=h0me-ssd"
        validator.validate_auth(combined)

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

    def test_device_resolution_requires_exactly_one_canonical_nbd_device(self):
        validator = self.load_validator()
        matching = {"pool": "h0me-ssd", "image": "disposable-nbd", "device": "/dev/nbd2"}
        other = {"pool": "h0me-ssd", "image": "existing-vm", "device": "/dev/nbd0"}
        self.assertEqual(validator.mapped_device([other, matching], "h0me-ssd", "disposable-nbd"), "/dev/nbd2")

        for devices in [[], [other], [matching, matching]]:
            with self.subTest(devices=devices):
                with self.assertRaises(ValueError):
                    validator.mapped_device(devices, "h0me-ssd", "disposable-nbd")
        for path in ["/dev/rbd0", "/dev/nbd2junk", "/dev/nbd2 of=/dev/sda", "/dev/nbd2 ", "/dev/sda"]:
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    validator.mapped_device([{**matching, "device": path}], "h0me-ssd", "disposable-nbd")

    def test_image_absence_uses_exact_names_from_a_successful_listing(self):
        validator = self.load_validator()
        validator.require_image_absent(["existing-vm"], "disposable-image")
        for document in [["disposable-image"], ["existing-vm", "disposable-image"], {"name": "disposable-image"}]:
            with self.subTest(document=document):
                with self.assertRaises(ValueError):
                    validator.require_image_absent(document, "disposable-image")

    def test_auth_missing_accepts_only_enoent_for_cmp01(self):
        validator = self.load_validator()
        self.assertTrue(validator.missing_auth_entity({"rc": 2, "stdout": "", "stderr": "[ENOENT] failed to find client.cmp-01"}))
        for result in [
            {"rc": 0, "stdout": "[]", "stderr": ""},
            {"rc": 1, "stdout": "", "stderr": "permission denied"},
            {"rc": 1, "stdout": "", "stderr": "connection timed out"},
            {"rc": 2, "stdout": "", "stderr": "[ENOENT] failed to find client.other"},
        ]:
            with self.subTest(result=result):
                self.assertFalse(validator.missing_auth_entity(result))

    def test_key_type_reads_only_the_cmp01_entity(self):
        validator = self.load_validator()
        document = {
            "data": {
                "secrets": [
                    {"entity": {"type_str": "client", "id": "admin"}, "auth": {"key": {"type_str": "aes256k"}}},
                    {"entity": {"type_str": "client", "id": "cmp-01"}, "auth": {"key": {"type_str": "aes256k"}}},
                ]
            }
        }
        self.assertEqual(validator.key_type(document), "aes256k")
        document["data"]["secrets"][1]["entity"]["id"] = "other"
        with self.assertRaises(ValueError):
            validator.key_type(document)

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

    def test_read_only_commands_still_execute_during_check_mode(self):
        tasks_path = ANSIBLE / "roles/ceph_rbd_client/tasks/main.yml"
        tasks = yaml.safe_load(tasks_path.read_text())
        read_only = [
            task for task in tasks
            if task.get("changed_when") is False
            and ("ansible.builtin.command" in task or "ansible.builtin.slurp" in task)
        ]
        self.assertGreaterEqual(len(read_only), 10)
        for task in read_only:
            self.assertIs(task.get("check_mode"), False, task["name"])

        create_auth = next(task for task in tasks if task["name"] == "Create a missing CephX identity")
        self.assertIn("ceph_rbd_client_auth_missing.stdout | trim == 'true'", str(create_auth["when"]))
        final_auth = next(task for task in tasks if task["name"] == "Read the final CephX identity")
        self.assertIn("not ansible_check_mode", final_auth["failed_when"])
        self.assertIn("ceph_rbd_client_auth_missing.stdout | trim != 'true'", final_auth["failed_when"])

    def test_local_validators_disable_privilege_escalation(self):
        paths = [
            ANSIBLE / "roles/ceph_rbd_client/tasks/main.yml",
            ANSIBLE / "playbooks/ceph-rbd-acceptance.yml",
        ]

        def walk(tasks):
            for task in tasks:
                yield task
                for section in ["block", "always", "rescue"]:
                    yield from walk(task.get(section, []))

        for path in paths:
            document = yaml.safe_load(path.read_text())
            tasks = walk(document if path.name == "main.yml" else document[0]["tasks"])
            delegated = [task for task in tasks if task.get("delegate_to") == "localhost"]
            self.assertGreaterEqual(len(delegated), 2, str(path))
            for task in delegated:
                self.assertIs(task.get("become"), False, task["name"])
                self.assertIs(task.get("vars", {}).get("ansible_become"), False, task["name"])

    def test_client_secrets_and_mutation_boundaries_are_explicit(self):
        tasks_path = ANSIBLE / "roles/ceph_rbd_client/tasks/main.yml"
        self.assertTrue(tasks_path.exists())
        tasks = yaml.safe_load(tasks_path.read_text())
        keyring = next(task for task in tasks if task["name"] == "Install the protected cmp-01 keyring")
        self.assertTrue(keyring.get("no_log"))
        self.assertEqual(keyring["ansible.builtin.copy"]["mode"], "0600")
        self.assertTrue(keyring["ansible.builtin.copy"]["content"].endswith("\n"))

        auth_tasks = [task for task in tasks if "CephX" in task["name"]]
        self.assertGreaterEqual(len(auth_tasks), 4)
        for task in auth_tasks:
            self.assertTrue(task.get("no_log"), task["name"])

        text = tasks_path.read_text()
        self.assertIn("ceph-common", text)
        self.assertIn("rbd-nbd", text)
        self.assertIn("debian-20.2.5", text)
        self.assertIn("checksum: \"sha256:46207b03a3645e7d6f83790dc6c0fddb6bd08fd5a21843845cb1f294d96d8c3e\"", text)
        self.assertIn("--key-type", text)
        self.assertIn("aes256k", text)
        self.assertNotIn("- rotate", text)
        self.assertIn("ls h0me-rgw-buckets-hot", text)
        self.assertIn("operation not permitted", text.lower())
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
        self.assertEqual(text.count("lookup('ansible.builtin.pipe', 'uuidgen')"), 1)
        self.assertIn("h0me-rbd-acceptance-cmp-01-", text)
        self.assertIn("16M", text)
        self.assertEqual(text.count("device map -t nbd"), 1)
        self.assertEqual(text.count("device list -t nbd"), 3)
        self.assertNotIn("-o udev", text)
        self.assertIn("playbook_dir }}/../roles/ceph_rbd_client/files/validate_rbd_state.py", text)
        self.assertEqual(text.count("--image-feature"), 1)
        self.assertIn("layering", text)
        self.assertLess(text.index("ceph_rbd_acceptance_validator }} device"), text.index("- if=/dev/urandom"))
        self.assertIn("bs=1M", text)
        self.assertIn("count=1", text)
        self.assertIn("conv=fsync", text)
        self.assertIn("checksum", text)
        self.assertIn("always:", text)
        self.assertGreaterEqual(text.count("device list"), 3)
        self.assertIn("ceph_rbd_acceptance_validator }} absent", text)
        self.assertLess(text.index("always:"), text.index("ceph_rbd_acceptance_validator }} absent"))
        self.assertLess(text.index("ceph_rbd_acceptance_validator }} absent"), text.index("- rm"))
        self.assertIn("ceph_rbd_acceptance_validator }} image-absent", text)
        self.assertNotIn(" info {{", text)
        playbook = yaml.safe_load(text)

        def walk(tasks):
            for task in tasks:
                yield task
                for section in ["block", "always", "rescue"]:
                    yield from walk(task.get(section, []))

        tasks = list(walk(playbook[0]["tasks"]))
        for command_name in ["Fill the source", "Write one MiB", "Read one MiB", "Unmap the exact disposable device"]:
            task = next(task for task in tasks if command_name in task["name"])
            self.assertIn("argv", task["ansible.builtin.command"], command_name)
        for forbidden in ["mkfs", "--force", "/dev/rbd0", "openstack", "reboot", "shutdown"]:
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
