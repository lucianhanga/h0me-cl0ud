from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[4]
ANSIBLE = ROOT / "ansible"


class OpenstackVmResourcesTest(unittest.TestCase):
    def test_playbook_runs_network_then_resources(self):
        playbook = yaml.safe_load((ANSIBLE / "playbooks" / "openstack-vm-resources.yml").read_text())
        self.assertEqual(playbook[0]["roles"], ["openstack_vm_network", "openstack_vm_resources"])

    def test_image_is_checksum_pinned_and_uploaded_without_workloads(self):
        tasks = (ANSIBLE / "roles" / "openstack_vm_resources" / "tasks" / "main.yml").read_text()
        tasks += (ANSIBLE / "roles" / "openstack_vm_resources" / "defaults" / "main.yml").read_text()
        for expected in [
            "https://download.cirros-cloud.net/0.6.3/",
            "7d6355852aeb6dbcd191bcda7cd74f1536cfe5cbf8a10495a7283a8396e4b75b",
            "/var/lib/openstack/images",
            "Copy the verified image into the Kolla toolbox",
            "chmod",
            '"0644"',
            "openstack-vm-resources.rb",
            "ansible_connection: local",
            "ansible_become: false",
        ]:
            self.assertIn(expected, tasks)
        defaults = yaml.safe_load((ANSIBLE / "roles" / "openstack_vm_resources" / "defaults" / "main.yml").read_text())
        image_url = defaults["openstack_vm_resources_image_url"].replace("{{ openstack_vm_resources_image_name }}", defaults["openstack_vm_resources_image_name"])
        self.assertEqual(image_url, "https://download.cirros-cloud.net/0.6.3/cirros-0.6.3-x86_64-disk.img")
        self.assertNotIn("openstack server", tasks)
        self.assertNotIn("floating ip create", tasks)


if __name__ == "__main__":
    unittest.main()
