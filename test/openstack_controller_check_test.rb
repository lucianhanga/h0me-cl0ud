#!/usr/bin/env ruby
require "fileutils"
require "minitest/autorun"
require "open3"
require "tmpdir"

class OpenstackControllerCheckTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  SCRIPT = File.join(ROOT, "script/openstack-controller-check.rb")

  def setup
    @directory = Dir.mktmpdir("openstack-check")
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
    fake_openstack
    fake_ssh
  end

  def teardown
    FileUtils.remove_entry(@directory)
  end

  def fake_openstack
    path = File.join(@bin, "openstack")
    File.write(path, <<~SH)
      #!/bin/sh
      printf 'openstack %s\\n' "$*" >> "$H0ME_TEST_LOG"
      case "$*" in
        *'token issue'*) printf '{"id":"dummy-token"}\\n' ;;
        *'catalog list'*) printf '[{"Name":"keystone"},{"Name":"glance"},{"Name":"nova"},{"Name":"neutron"},{"Name":"placement"}]\\n' ;;
        *'catalog show placement'*) printf '{"endpoints":[{"interface":"internal","url":"http://192.168.10.11:8780"}]}\\n' ;;
        *'compute service list'*) printf '[{"Binary":"nova-scheduler","Status":"enabled","State":"up"},{"Binary":"nova-conductor","Status":"enabled","State":"up"}]\\n' ;;
        *'network agent list'*) printf '[{"Agent Type":"OVN Controller agent","Alive":true,"State":true}]\\n' ;;
        *'catalog show placement'*) printf '{"endpoints":[{"interface":"internal","url":"http://192.168.10.11:8780"}]}\\n' ;;
        *'image list'*) printf '[]\\n' ;;
      esac
    SH
    FileUtils.chmod(0o755, path)
  end

  def fake_ssh
    path = File.join(@bin, "ssh")
    File.write(path, <<~SH)
      #!/bin/sh
      case "$*" in
        *'ovn-nbctl'*'get-connection'*) printf 'ovn nb get-connection\\n' >> "$H0ME_TEST_LOG"; printf 'ptcp:6641:192.168.10.11\\n'; exit 0 ;;
        *'ovn-sbctl'*'get-connection'*) printf 'ovn sb get-connection\\n' >> "$H0ME_TEST_LOG"; printf 'ptcp:6642:192.168.10.11\\n'; exit 0 ;;
      esac
      script=$(cat)
      case "$script" in
        *'token issue'*) printf 'openstack token issue -f json\\n' >> "$H0ME_TEST_LOG"; printf '{"id":"dummy-token"}\\n' ;;
        *'catalog list'*) printf 'openstack catalog list -f json\\n' >> "$H0ME_TEST_LOG"; printf '[{"Name":"keystone"},{"Name":"glance"},{"Name":"nova"},{"Name":"neutron"},{"Name":"placement"}]\\n' ;;
        *'catalog show placement'*) printf 'openstack catalog show placement -f json\\n' >> "$H0ME_TEST_LOG"; printf '{"endpoints":[{"interface":"internal","url":"http://192.168.10.11:8780"}]}\\n' ;;
        *'compute service list'*) printf 'openstack compute service list -f json\\n' >> "$H0ME_TEST_LOG"; printf '[{"Binary":"nova-scheduler","Status":"enabled","State":"up"},{"Binary":"nova-conductor","Status":"enabled","State":"up"}]\\n' ;;
        *'network agent list'*) printf 'openstack network agent list -f json\\n' >> "$H0ME_TEST_LOG"; printf '[{"Agent Type":"OVN Controller agent","Alive":true,"State":true}]\\n' ;;
        *'/resource_providers'*) printf 'placement resource_providers\\n' >> "$H0ME_TEST_LOG"; printf '{"resource_providers":[]}\\n' ;;
        *'image list'*) printf 'openstack image list -f json\\n' >> "$H0ME_TEST_LOG"; printf '[]\\n' ;;
        *) printf 'horizon http://192.168.10.11/\\n' >> "$H0ME_TEST_LOG"; printf '200' ;;
      esac
    SH
    FileUtils.chmod(0o755, path)
  end

  def environment
    {
      "H0ME_OPENSTACK_VENV" => @directory,
      "H0ME_OPENSTACK_CONFIG_DIR" => @directory,
      "H0ME_CLOUD_SSH_PRIVATE_KEY" => @key,
      "H0ME_TEST_LOG" => @log,
      "PATH" => "#{@bin}:#{ENV.fetch('PATH')}"
    }
  end

  def test_real_api_checks_pass_without_printing_tokens_or_credentials
    stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    assert status.success?, stderr
    assert_includes stdout, "PASS: Keystone token and service catalog"
    assert_includes stdout, "PASS: Nova control services and reviewed compute enrollment"
    assert_includes stdout, "PASS: Neutron OVN agents"
    assert_includes stdout, "PASS: Management-only OVN listeners"
    assert_includes stdout, "PASS: Glance and Placement APIs"
    assert_includes stdout, "PASS: Horizon HTTP"
    refute_includes stdout, "dummy-token"
    refute_includes stderr, "dummy-token"

    commands = File.read(@log)
    assert_includes commands, "token issue -f json"
    assert_includes commands, "catalog list -f json"
    assert_includes commands, "compute service list -f json"
    assert_includes commands, "network agent list -f json"
    assert_includes commands, "ovn nb get-connection"
    assert_includes commands, "ovn sb get-connection"
    assert_includes commands, "image list -f json"
    assert_includes commands, "catalog show placement -f json"
    assert_includes commands, "placement resource_providers"
    assert_includes commands, "http://192.168.10.11/"
  end

  def test_reviewed_compute_enrollment_is_allowed
    path = File.join(@bin, "ssh")
    original = '[{"Binary":"nova-scheduler","Status":"enabled","State":"up"},{"Binary":"nova-conductor","Status":"enabled","State":"up"}]'
    replacement = '[{"Binary":"nova-scheduler","Status":"enabled","State":"up"},{"Binary":"nova-conductor","Status":"enabled","State":"up"},{"Binary":"nova-compute","Host":"cmp-01","Status":"enabled","State":"up"}]'
    File.write(path, File.read(path).sub(original, replacement))
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    assert status.success?, stderr
  end

  def test_planned_management_target_is_rejected_before_ssh
    env = environment.merge("H0ME_OPENSTACK_TARGET" => "mgmt-02")
    _stdout, stderr, status = Open3.capture3(env, "ruby", SCRIPT)
    refute status.success?
    assert_includes stderr, "Unknown or planned management host"
    refute File.exist?(@log)
  end

  def test_nova_down_service_fails
    path = File.join(@bin, "ssh")
    fake = File.read(path)
    fake.sub!('"State":"up"', '"State":"down"')
    File.write(path, fake)
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    refute status.success?
    assert_includes stderr, "Nova control services are not healthy"
  end

  def test_malformed_api_response_does_not_expose_token_material
    path = File.join(@bin, "ssh")
    File.write(path, <<~SH)
      #!/bin/sh
      cat >/dev/null
      printf 'dummy-token-not-json\\n'
    SH
    FileUtils.chmod(0o755, path)
    stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    refute status.success?
    refute_includes stdout, "dummy-token"
    refute_includes stderr, "dummy-token"
  end

  def test_missing_credentials_fail_before_running_openstack
    File.delete(@clouds)
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    refute status.success?
    assert_includes stderr, "clouds.yaml"
    refute_includes stderr, "dummy-token"
  end
end
