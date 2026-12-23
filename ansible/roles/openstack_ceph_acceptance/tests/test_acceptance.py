from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OpenstackCephAcceptanceTest(unittest.TestCase):
    def test_exact_disposable_resources_and_cleanup(self):
        script = (ROOT / "script/openstack-ceph-acceptance.rb").read_text()
        for expected in [
            "h0me-cirros-ceph-0.6.3",
            "h0me-ceph-test-01",
            "h0me-ceph-volume-01",
            "h0me-openstack-images",
            "h0me-openstack-volumes",
            "h0me-openstack-vms",
            "h0me-cirros-0.6.3",
            "image save",
            "server delete",
            "volume delete",
            "image delete",
        ]:
            self.assertIn(expected, script)
        self.assertLess(script.index("server delete"), script.index("volume delete"))
        self.assertLess(script.index("volume delete"), script.index("image delete"))
        self.assertIn("non-disposable", script)
        for forbidden in ["h0me-test-01", "h0me-tenant-subnet\"", "router set", "router add", "network create", "floating"]:
            self.assertNotIn(forbidden, script)

    def test_playbook_and_wrapper_are_guarded(self):
        path = ANSIBLE / "playbooks/openstack-ceph-acceptance.yml"
        self.assertTrue(path.exists(), f"missing {path}")
        playbook = yaml.safe_load(path.read_text())
        self.assertEqual(playbook[0]["hosts"], "management:&current")
        self.assertEqual(playbook[0]["serial"], 1)
        self.assertIn("openstack_ceph_acceptance", playbook[0]["roles"])
        tasks = (ANSIBLE / "roles/openstack_ceph_acceptance/tasks/main.yml").read_text()
        self.assertIn("openstack-ceph-acceptance.rb", tasks)
        self.assertIn("not ansible_check_mode", tasks)
        wrapper = (ANSIBLE / "h0me-openstack").read_text()
        self.assertIn("ceph-accept", wrapper)
        self.assertIn("playbooks/openstack-ceph-acceptance.yml", wrapper)


if __name__ == "__main__":
    unittest.main()
