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
            '"volume-#{volume["id"]}"',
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
        self.assertIn("no_log: false", tasks)
        wrapper = (ANSIBLE / "h0me-openstack").read_text()
        self.assertIn("ceph-accept", wrapper)
        self.assertIn("playbooks/openstack-ceph-acceptance.yml", wrapper)

    def test_rbd_queries_use_existing_scoped_service_containers(self):
        script = (ROOT / "script/openstack-ceph-acceptance.rb").read_text()
        for required in [
            '"glance" => { address: MGMT_ADDRESS, container: "glance_api"',
            '"cinder" => { address: MGMT_ADDRESS, container: "cinder_volume"',
            '"nova" => { address: COMPUTE_ADDRESS, container: "nova_compute"',
            'address: client.fetch(:address)',
            "sudo docker exec #{client.fetch(:container)} rbd",
            "/etc/ceph/ceph.client.glance.keyring",
            "/etc/ceph/ceph.client.cinder.keyring",
            "/etc/ceph/ceph.client.nova.keyring",
        ]:
            self.assertIn(required, script)
        self.assertNotIn("sudo rbd --id", script)

    def test_absence_queries_reject_api_and_authentication_failures(self):
        script = (ROOT / "script/openstack-ceph-acceptance.rb").read_text()
        self.assertIn("stdout, stderr, status = Open3.capture3", script)
        self.assertIn('return nil if allow_missing && !status.success? && stderr.match?(/No (server|volume|image) (with a name or ID of .* exists\\.|found for .*)/i)', script)
        self.assertNotIn("return nil if allow_missing && !status.success?\n", script)
        self.assertIn('abort "#{failure}: #{stderr.strip}" unless status.success?', script)
        self.assertIn('abort "#{failure}: #{_stderr.strip}" unless status.success?', script)

    def test_acceptance_checks_disposable_vm_console_and_tenant_network(self):
        script = (ROOT / "script/openstack-ceph-acceptance.rb").read_text()
        for required in [
            "openstack console log show #{SERVER_NAME}",
            'server.fetch("addresses").fetch("h0me-tenant", [])',
            'server = show("server show #{SERVER_NAME} -f json")',
            'Disposable VM tenant address is missing: #{addresses.inspect}',
            '"OS-EXT-IPS:type"',
            "def fixed_tenant_address?(address)",
            "address.is_a?(Hash)",
            'address.to_s.start_with?("192.168.200.")',
            "addresses.any? { |address| fixed_tenant_address?(address) }",
            "dhcp",
            "PASS: disposable VM console and tenant network",
        ]:
            self.assertIn(required, script)

    def test_volume_attachment_waits_for_in_use(self):
        script = (ROOT / "script/openstack-ceph-acceptance.rb").read_text()
        attachment = script[script.index("remote_raw(\"openstack server add volume"):script.index('verify(rbd("cinder"')]
        self.assertIn("30.times do", attachment)
        self.assertIn("sleep 2", attachment)
        self.assertIn('volume = show("volume show #{VOLUME_NAME} -f json")', attachment)
        self.assertIn('volume["status"] == "in-use"', attachment)

    def test_failure_cleanup_handles_partial_resources_and_system_exit(self):
        script = (ROOT / "script/openstack-ceph-acceptance.rb").read_text()
        cleanup = script[script.index("def cleanup"):script.index("\nbegin\n")]
        self.assertIn('if server && volume && volume["status"] == "in-use"', cleanup)
        self.assertIn("Disposable volume did not detach", cleanup)
        self.assertIn("Disposable VM did not delete", cleanup)
        for resource in ["server", "volume", "image"]:
            self.assertIn(f'verify(show("{resource} show', cleanup)
        self.assertIn("completed = false", script)
        self.assertIn("ensure\n  unless completed", script)
        self.assertIn("rescue Exception => cleanup_error", script)

    def test_rollback_guard_protects_retained_ceph_resources(self):
        documentation = (ROOT / "docs/openstack-controller.md").read_text()
        self.assertIn("Backend-disabling rollback is forbidden", documentation)
        self.assertIn("non-disposable Ceph-backed image, volume, or VM", documentation)
        self.assertIn("migrated or deleted", documentation)

    def test_release_records_the_deployed_openstack_version(self):
        manifest = yaml.safe_load((ROOT / "releases/manifest.yml").read_text())
        openstack = next(component for component in manifest["components"] if component["name"] == "openstack")
        self.assertEqual(openstack["version"], "2025.2")
        self.assertEqual(openstack["status"], "supported")
        self.assertEqual(openstack["deployed_on"], ["mgmt-01", "cmp-01"])
        self.assertIn("badge/openstack-2025.2-blue.svg", (ROOT / "README.md").read_text())

    def test_ci_covers_storage_configuration_acceptance_and_wrapper(self):
        workflow = (ROOT / ".github/workflows/validate.yml").read_text()
        for required in [
            "Validate OpenStack Ceph integration",
            "ansible/roles/openstack_ceph/tests",
            "ansible/roles/openstack_ceph_acceptance/tests",
            "ruby test/h0me_openstack_test.rb",
            "ruby -c script/openstack-ceph-acceptance.rb",
            "ruby test/openstack_ceph_acceptance_test.rb",
        ]:
            self.assertIn(required, workflow)


if __name__ == "__main__":
    unittest.main()
