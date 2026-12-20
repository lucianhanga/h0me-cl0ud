#!/usr/bin/env ruby
require "fileutils"
require "minitest/autorun"
require "open3"
require "tmpdir"

class OpenstackVmResourcesTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  SCRIPT = File.join(ROOT, "script/openstack-vm-resources.rb")
  SHA256 = "7d6355852aeb6dbcd191bcda7cd74f1536cfe5cbf8a10495a7283a8396e4b75b"

  def setup
    @directory = Dir.mktmpdir("openstack-vm-resources")
    @bin = File.join(@directory, "bin")
    FileUtils.mkdir_p(@bin)
    @log = File.join(@directory, "commands.log")
    @ssh_key = File.join(@directory, "id_ed25519")
    File.write(@ssh_key, "test-key")
    @vm_key = File.join(@directory, "vm-key")
    File.write(@vm_key, "preserve-private-key")
    File.write("#{@vm_key}.pub", "ssh-ed25519 dummy-public-key h0me-cl0ud")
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
      printf '%s\\n' "$script" >> "$H0ME_TEST_LOG"
      case "$script" in
        *'image show'*) printf '{"name":"h0me-cirros-0.6.3","status":"active","properties":{"h0me_source_sha256":"#{SHA256}"}}\\n' ;;
        *'flavor show'*) printf '{"name":"h0me-small","ram":1024,"vcpus":1,"disk":10}\\n' ;;
        *'network show h0me-tenant'*) printf '{"id":"tenant-net","name":"h0me-tenant"}\\n' ;;
        *'network show h0me-external'*) printf '{"id":"external-net","name":"h0me-external","router:external":true,"provider:physical_network":"physnet1"}\\n' ;;
        *'subnet show h0me-tenant-subnet'*) printf '{"id":"tenant-subnet","network_id":"tenant-net","cidr":"192.168.200.0/24","gateway_ip":"192.168.200.1","enable_dhcp":true,"allocation_pools":[{"start":"192.168.200.100","end":"192.168.200.200"}]}\\n' ;;
        *'subnet show h0me-external-subnet'*) printf '{"id":"external-subnet","network_id":"external-net","cidr":"192.168.100.0/28","gateway_ip":"192.168.100.1","enable_dhcp":false,"allocation_pools":[{"start":"192.168.100.10","end":"192.168.100.14"}]}\\n' ;;
        *'router show'*) printf '{"id":"router","ha":true,"external_gateway_info":{"network_id":"external-net","external_fixed_ips":[{"ip_address":"192.168.100.2"}]},"interfaces_info":[{"subnet_id":"tenant-subnet"}]}\\n' ;;
        *'security group show'*) printf '{"id":"security","name":"h0me-vm-access"}\\n' ;;
        *'security group rule list'*) printf '[{"IP Protocol":"tcp","Port Range":"22:22","IP Range":"192.168.100.1/32","Direction":"ingress"},{"IP Protocol":"icmp","Port Range":null,"IP Range":"192.168.100.1/32","Direction":"ingress"}]\\n' ;;
        *'keypair show'*) printf '{"name":"h0me-admin"}\\n' ;;
        *) printf '{}\\n' ;;
      esac
    SH
    FileUtils.chmod(0o755, path)
  end

  def environment
    {
      "H0ME_OPENSTACK_CONFIG_DIR" => @directory,
      "H0ME_CLOUD_SSH_PRIVATE_KEY" => @ssh_key,
      "H0ME_OPENSTACK_VM_KEY" => @vm_key,
      "H0ME_TEST_LOG" => @log,
      "PATH" => "#{@bin}:#{ENV.fetch('PATH')}"
    }
  end

  def test_existing_resources_pass_without_creation_or_key_rotation
    stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    assert status.success?, stderr
    assert_includes stdout, "PASS: VM resources verified"
    refute_includes stdout, "CREATE:"
    assert_equal "preserve-private-key", File.read(@vm_key)
    refute_includes stdout + stderr, "dummy-password"
    commands = File.read(@log)
    refute_includes commands, "server create"
    refute_includes commands, "floating ip create"
  end

  def test_missing_public_key_is_derived_without_rotating_private_key
    File.delete("#{@vm_key}.pub")
    path = File.join(@bin, "ssh-keygen")
    File.write(path, <<~SH)
      #!/bin/sh
      if [ "$1" = -y ]; then printf 'ssh-ed25519 derived-public-key h0me-cl0ud\\n'; exit 0; fi
      exit 1
    SH
    FileUtils.chmod(0o755, path)
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    assert status.success?, stderr
    assert_equal "preserve-private-key", File.read(@vm_key)
    assert_includes File.read("#{@vm_key}.pub"), "derived-public-key"
  end

  def test_missing_credentials_fail_before_ssh
    File.delete(@clouds)
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT)
    refute status.success?
    assert_includes stderr, "clouds.yaml"
    refute File.exist?(@log)
  end
end
