#!/usr/bin/env ruby
require "fileutils"
require "minitest/autorun"
require "open3"
require "tmpdir"

class OpenstackComputeCheckTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  SCRIPT = File.join(ROOT, "script/openstack-compute-check.rb")

  def setup
    @directory = Dir.mktmpdir("openstack-compute-check")
    @bin = File.join(@directory, "bin")
    FileUtils.mkdir_p(@bin)
    @log = File.join(@directory, "commands.log")
    @key = File.join(@directory, "id_ed25519")
    File.write(@key, "test-key")
    @clouds = File.join(@directory, "clouds.yaml")
    File.write(@clouds, <<~YAML)
      clouds:
        kolla-admin:
          auth:
            auth_url: http://192.168.10.11:5000/v3
            username: admin
            password: dummy-password
            project_name: admin
            user_domain_name: Default
            project_domain_name: Default
    YAML
    fake_ssh
  end

  def teardown
    FileUtils.remove_entry(@directory)
  end

  def fake_ssh
    path = File.join(@bin, "ssh")
    File.write(path, <<~SH)
      #!/bin/sh
      script=$(cat)
      case "$script" in
        *'token issue'*) printf 'openstack token issue -f json\\n' >> "$H0ME_TEST_LOG"; printf '{"id":"dummy-token"}\\n' ;;
        *'compute service list'*) printf 'openstack compute service list -f json\\n' >> "$H0ME_TEST_LOG"; printf '[{"Binary":"nova-scheduler","Status":"enabled","State":"up"},{"Binary":"nova-compute","Host":"cmp-01","Status":"enabled","State":"up"}]\\n' ;;
        *'network agent list'*) printf 'openstack network agent list -f json\\n' >> "$H0ME_TEST_LOG"; printf '[{"Agent Type":"OVN Controller agent","Host":"cmp-01","Alive":true,"State":true}]\\n' ;;
        *'catalog show placement'*) printf 'openstack catalog show placement -f json\\n' >> "$H0ME_TEST_LOG"; printf '{"endpoints":[{"interface":"internal","url":"http://192.168.10.11:8780"}]}\\n' ;;
        *'/resource_providers'*) printf 'placement resource_providers\\n' >> "$H0ME_TEST_LOG"; printf '{"resource_providers":[{"name":"cmp-01"}]}\\n' ;;
      esac
    SH
    FileUtils.chmod(0o755, path)
  end

  def environment
    {
      "H0ME_OPENSTACK_TARGET" => "cmp-01",
      "H0ME_OPENSTACK_CONFIG_DIR" => @directory,
      "H0ME_CLOUD_SSH_PRIVATE_KEY" => @key,
      "H0ME_TEST_LOG" => @log,
      "PATH" => "#{@bin}:#{ENV.fetch('PATH')}"
    }
  end

  def test_compute_nova_ovn_and_placement_registration_pass
    stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    assert status.success?, stderr
    assert_includes stdout, "PASS: Nova compute is enabled and up on cmp-01"
    assert_includes stdout, "PASS: Live OVN agent on cmp-01"
    assert_includes stdout, "PASS: Placement resource provider for cmp-01"
    refute_includes stdout + stderr, "dummy-token"
    refute_includes stdout + stderr, "dummy-password"
  end

  def test_unhealthy_compute_fails
    path = File.join(@bin, "ssh")
    fake = File.read(path).sub('"Host":"cmp-01","Status":"enabled","State":"up"', '"Host":"cmp-01","Status":"enabled","State":"down"')
    File.write(path, fake)
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    refute status.success?
    assert_includes stderr, "Nova compute is not enabled and up"
  end

  def test_missing_placement_provider_fails
    path = File.join(@bin, "ssh")
    File.write(path, File.read(path).sub('"name":"cmp-01"', '"name":"other"'))
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    refute status.success?
    assert_includes stderr, "Placement resource provider is missing"
  end

  def test_planned_compute_target_is_rejected_before_ssh
    env = environment.merge("H0ME_OPENSTACK_TARGET" => "cmp-02")
    _stdout, stderr, status = Open3.capture3(env, "ruby", SCRIPT)
    refute status.success?
    assert_includes stderr, "Unknown or planned compute host"
    refute File.exist?(@log)
  end
end
