import importlib.util
from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"
VALIDATOR = ANSIBLE / "roles/openstack_ceph/files/validate_openstack_ceph.py"
EXPECTED = {
    "client.glance": ["h0me-openstack-images"],
    "client.cinder": ["h0me-openstack-volumes"],
    "client.nova": ["h0me-openstack-vms", "h0me-openstack-volumes"],
}


class OpenstackCephValidatorTest(unittest.TestCase):
    def load_validator(self):
        self.assertTrue(VALIDATOR.exists(), f"missing {VALIDATOR}")
        spec = importlib.util.spec_from_file_location("validate_openstack_ceph", VALIDATOR)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def auth_document(self, entity):
        return [{
            "entity": entity,
            "key": "test-only-key",
            "caps": {
                "mon": "profile rbd",
                "osd": ", ".join(f"profile rbd pool={pool}" for pool in EXPECTED[entity]),
            },
        }]

    def test_exact_service_capabilities(self):
        validator = self.load_validator()
        for entity in EXPECTED:
            with self.subTest(entity=entity):
                validator.validate_auth(self.auth_document(entity), entity)

    def test_rejects_wildcards_extra_pools_and_wrong_entities(self):
        validator = self.load_validator()
        for entity in EXPECTED:
            with self.subTest(entity=entity):
                wrong_entity = self.auth_document(entity)
                wrong_entity[0]["entity"] = "client.admin"
                with self.assertRaises(ValueError):
                    validator.validate_auth(wrong_entity, entity)
                wildcard = self.auth_document(entity)
                wildcard[0]["caps"]["mon"] = "allow *"
                with self.assertRaises(ValueError):
                    validator.validate_auth(wildcard, entity)
                extra = self.auth_document(entity)
                extra[0]["caps"]["osd"] += ", profile rbd pool=h0me-rgw-buckets-hot"
                with self.assertRaises(ValueError):
                    validator.validate_auth(extra, entity)
                missing = self.auth_document(entity)
                missing[0]["key"] = ""
                with self.assertRaises(ValueError):
                    validator.validate_auth(missing, entity)

    def test_key_type_reads_only_requested_entity(self):
        validator = self.load_validator()
        document = {"data": {"secrets": [
            {"entity": {"type_str": "client", "id": "admin"}, "auth": {"key": {"type_str": "aes256k"}}},
            {"entity": {"type_str": "client", "id": "nova"}, "auth": {"key": {"type_str": "aes256k"}}},
        ]}}
        self.assertEqual(validator.key_type(document, "nova"), "aes256k")
        with self.assertRaises(ValueError):
            validator.key_type(document, "cinder")


class OpenstackCephConfigurationTest(unittest.TestCase):
    def test_identity_and_custom_file_contract(self):
        path = ANSIBLE / "roles/openstack_ceph/defaults/main.yml"
        self.assertTrue(path.exists(), f"missing {path}")
        defaults = yaml.safe_load(path.read_text())
        self.assertEqual(
            {entry["entity"]: entry["pools"] for entry in defaults["openstack_ceph_identities"]},
            EXPECTED,
        )
        self.assertIn("openstack/config", defaults["openstack_ceph_config_directory"])
        identities = (ANSIBLE / "roles/openstack_ceph/tasks/identities.yml").read_text()
        self.assertIn("openstack_ceph_current_identities.results[", identities)
        self.assertIn("openstack_ceph_final_identities.results[", identities)
        for forbidden in ["auth rotate", "allow *", "h0me-rgw-buckets-hot", "subelements('item')", "group: \"{{ lookup('env', 'USER') }}\""]:
            self.assertNotIn(forbidden, identities)
        for required in ["--key-type", "aes256k", "no_log: true", 'mode: "0600"', "- caps"]:
            self.assertIn(required, identities)
        main = (ANSIBLE / "roles/openstack_ceph/tasks/main.yml").read_text()
        self.assertIn("identities.yml", main)
        self.assertIn("apply:", main)
        self.assertIn("openstack_ceph_identities", main)
        self.assertGreaterEqual(main.count("tags: openstack_ceph_images"), 2)

    def test_role_precedes_existing_deployment_roles(self):
        management = yaml.safe_load((ANSIBLE / "playbooks/openstack.yml").read_text())
        self.assertEqual(management[0]["roles"][:2], ["openstack_prerequisites", "openstack_ceph"])
        compute = yaml.safe_load((ANSIBLE / "playbooks/openstack-compute.yml").read_text())
        self.assertEqual(compute[0]["roles"][:2], ["openstack_compute_assessment", "openstack_ceph"])


class OpenstackCephImageTest(unittest.TestCase):
    def test_pinned_reproducible_image_definitions(self):
        defaults = yaml.safe_load((ANSIBLE / "roles/openstack_ceph/defaults/main.yml").read_text())
        self.assertEqual(defaults["openstack_ceph_image_tag"], "2025.2-h0me-ceph-20.2.5")
        self.assertEqual(defaults["openstack_ceph_client_version"], "20.2.5-1noble")
        self.assertEqual(defaults["openstack_ceph_host_images"], {
            "mgmt-01": ["glance-api", "cinder-api", "cinder-scheduler", "cinder-volume"],
            "cmp-01": ["nova-compute", "nova-libvirt"],
        })
        self.assertEqual(defaults["openstack_ceph_image_definitions"]["nova-libvirt"]["user"], "root")
        self.assertEqual(defaults["openstack_ceph_image_definitions"]["nova-compute"]["user"], "nova")
        for name, definition in defaults["openstack_ceph_image_definitions"].items():
            self.assertRegex(definition["base"], rf"^quay.io/openstack.kolla/{name}@sha256:[0-9a-f]{{64}}$")
            self.assertIn(definition["user"], ["glance", "cinder", "nova", "root"])

        dockerfile = (ROOT / "openstack/images/ceph-client.Dockerfile").read_text()
        for required in ["ARG BASE_IMAGE", "ARG SERVICE_USER", "debian-20.2.5", "20.2.5-1noble", "sha256sum", "ceph-common", "librados2", "librbd1", "python3-rados", "python3-rbd"]:
            self.assertIn(required, dockerfile)
        self.assertIn("USER ${SERVICE_USER}", dockerfile)

        tasks = (ANSIBLE / "roles/openstack_ceph/tasks/images.yml").read_text()
        for required in ["openstack_ceph_host_images[inventory_hostname]", "- build", "--network=host", "--provenance=false", "openstack_ceph_image_tag", "openstack_ceph_client_version", "--entrypoint ceph", "openstack_ceph_existing_images", "openstack_ceph_final_images"]:
            self.assertIn(required, tasks)

    def test_service_specific_tags_and_backends(self):
        globals_yaml = yaml.safe_load((ROOT / "openstack/globals.yml").read_text())
        for name in ["glance_tag", "cinder_tag", "nova_compute_tag", "nova_libvirt_tag"]:
            self.assertEqual(globals_yaml[name], "2025.2-h0me-ceph-20.2.5")
        self.assertNotIn("nova_tag", globals_yaml)
        self.assertEqual(globals_yaml["glance_backend_file"], "yes")
        self.assertEqual(globals_yaml["glance_backend_ceph"], "yes")
        self.assertEqual(globals_yaml["cinder_backend_ceph"], "yes")
        self.assertEqual(globals_yaml["nova_backend_ceph"], "yes")
        self.assertEqual(globals_yaml["enable_cinder"], "yes")
        self.assertEqual(globals_yaml["enable_cinder_backup"], "no")
        self.assertEqual(globals_yaml["ceph_glance_pool_name"], "h0me-openstack-images")
        self.assertEqual(globals_yaml["ceph_cinder_pool_name"], "h0me-openstack-volumes")
        self.assertEqual(globals_yaml["ceph_nova_pool_name"], "h0me-openstack-vms")
        self.assertEqual(globals_yaml["ceph_nova_user"], "nova")


if __name__ == "__main__":
    unittest.main()
