#!/usr/bin/env ruby
require "fileutils"
require "minitest/autorun"
require "open3"
require "tmpdir"

class OpenstackFirstVmTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  SCRIPT = File.join(ROOT, "script/openstack-first-vm.rb")

  def setup
    @directory = Dir.mktmpdir("openstack-first-vm")
    @bin = File.join(@directory, "bin")
    FileUtils.mkdir_p(@bin)
    @log = File.join(@directory, "commands.log")
    @ssh_key = File.join(@directory, "id_ed25519")
    File.write(@ssh_key, "test-key")
    @vm_key = File.join(@directory, "vm-key")
    File.write(@vm_key, "private-key")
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
      printf '%s\\n' "$*" >> "$H0ME_TEST_LOG"
      case "$*" in
        *'docker restart nova_compute'*) printf 'nova_compute\\n'; exit 0 ;;
        *'cirros@192.168.100.10 hostname'*) printf 'h0me-test-01\\n'; exit 0 ;;
        *'cirros@192.168.100.10 ip -4 -o addr show'*) printf '2: ens3 inet 192.168.200.123/24\\n'; exit 0 ;;
        *'cirros@192.168.100.10 ip route show default'*) printf 'default via 192.168.200.1 dev ens3\\n'; exit 0 ;;
        *'cirros@192.168.100.10 curl -fsS --max-time 10 http://169.254.169.254/latest/meta-data/instance-id'*) printf 'i-00000001'; exit 0 ;;
        *'cirros@192.168.100.10 nslookup example.com 192.168.1.1'*) printf 'Address: 104.20.23.154\\n'; exit 0 ;;
        *'cirros@192.168.100.10 curl --cacert /etc/ssl/certs/ca-certificates.crt -fsSI --max-time 15 https://example.com'*) printf 'HTTP/2 200\\n'; exit 0 ;;
        *'cirros@192.168.100.10 cat /proc/uptime'*) printf '100.0 100.0\\n'; exit 0 ;;
      esac
      script=$(cat)
      printf '%s\\n' "$script" >> "$H0ME_TEST_LOG"
      case "$script" in
        *'server show'*) printf '{"id":"server-1","status":"ACTIVE","OS-EXT-SRV-ATTR:host":"cmp-01","OS-EXT-SRV-ATTR:instance_name":"instance-00000001"}\\n' ;;
        *'port list --server'*) printf '[{"ID":"port-1"}]\\n' ;;
        *'floating ip list --port'*) printf '[{"Floating IP Address":"192.168.100.10"}]\\n' ;;
        *'console log show'*) printf 'CirrOS boot complete\\n' ;;
        *'compute service list'*) printf '[{"Binary":"nova-compute","Host":"cmp-01","Status":"enabled","State":"up"}]\\n' ;;
      esac
    SH
    FileUtils.chmod(0o755, path)
  end

  def environment
    {
      "H0ME_OPENSTACK_CONFIG_DIR" => @directory,
      "H0ME_CLOUD_SSH_PRIVATE_KEY" => @ssh_key,
      "H0ME_OPENSTACK_VM_KEY" => @vm_key,
      "H0ME_OPENSTACK_VM_KNOWN_HOSTS" => File.join(@directory, "known_hosts"),
      "H0ME_TEST_LOG" => @log,
      "H0ME_OPENSTACK_RETRY_DELAY" => "0",
      "PATH" => "#{@bin}:#{ENV.fetch('PATH')}"
    }
  end

  def test_existing_vm_and_floating_ip_pass_all_acceptance_checks
    stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT, "check")
    assert status.success?, stderr
    assert_includes stdout, "PASS: Console, DHCP, metadata, SSH, DNS, and HTTPS"
    refute_includes stdout, "CREATE:"
    refute_includes stdout + stderr, "dummy-password"
    commands = File.read(@log)
    refute_includes commands, "server delete"
    refute_includes commands, "shutdown"
    assert_includes commands, "StrictHostKeyChecking=accept-new"
  end

  def test_reboot_is_soft_vm_only
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT, "reboot")
    assert status.success?, stderr
    commands = File.read(@log)
    assert_includes commands, "server reboot --soft --wait h0me-test-01"
    refute_includes commands, "systemctl reboot"
    refute_includes commands, "shutdown"
  end

  def test_recovery_requires_nova_to_be_up
    path = File.join(@bin, "ssh")
    fake = File.read(path).sub('"Host":"cmp-01","Status":"enabled","State":"up"', '"Host":"cmp-01","Status":"enabled","State":"down"')
    File.write(path, fake)
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT, "recover")
    refute status.success?
    assert_includes stderr, "Nova compute did not recover"
  end

  def test_missing_credentials_fail_before_ssh
    File.delete(@clouds)
    _stdout, stderr, status = Open3.capture3(environment, "ruby", SCRIPT, "check")
    refute status.success?
    assert_includes stderr, "clouds.yaml"
    refute File.exist?(@log)
  end
end
