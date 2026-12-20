#!/usr/bin/env ruby
require "fileutils"
require "minitest/autorun"
require "open3"
require "tmpdir"
require "yaml"

class H0meOpenstackTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  SCRIPT = File.join(ROOT, "ansible/h0me-openstack")

  def setup
    @directory = Dir.mktmpdir("h0me-openstack")
    @private = File.join(@directory, "private")
    @log = File.join(@directory, "commands.log")
    @bin = File.join(@directory, "bin")
    FileUtils.mkdir_p(@bin)
    key = File.join(@directory, "id_ed25519")
    File.write(key, "test-key")
    FileUtils.chmod(0o600, key)
    @environment = {
      "HOME" => @directory,
      "H0ME_CLOUD_PRIVATE_ROOT" => @private,
      "H0ME_OPENSTACK_CONFIG_DIR" => @private,
      "H0ME_CLOUD_SSH_PRIVATE_KEY" => key,
      "H0ME_TEST_LOG" => @log,
      "PATH" => "#{@bin}:#{ENV.fetch('PATH')}"
    }
    %w[kolla-ansible kolla-genpwd ssh ansible-playbook openstack].each { |name| fake_command(name) }
    fake_uv
  end

  def teardown
    FileUtils.remove_entry(@directory)
  end

  def fake_command(name)
    path = File.join(@bin, name)
    File.write(path, <<~SH)
      #!/bin/sh
      printf '%s %s\\n' '#{name}' "$*" >> "$H0ME_TEST_LOG"
    SH
    FileUtils.chmod(0o755, path)
  end

  def fake_uv
    path = File.join(@bin, "uv")
    File.write(path, <<~SH)
      #!/bin/sh
      printf 'uv %s\\n' "$*" >> "$H0ME_TEST_LOG"
      if [ "$1" = venv ]; then
        for last; do :; done
        mkdir -p "$last/bin"
        for tool in kolla-ansible kolla-genpwd openstack; do ln -sf "#{@bin}/$tool" "$last/bin/$tool"; done
      fi
    SH
    FileUtils.chmod(0o755, path)
  end

  def run_action(action)
    Open3.capture3(@environment, "ruby", SCRIPT, action)
  end

  def commands
    File.exist?(@log) ? File.read(@log) : ""
  end

  def test_setup_uses_python312_pinned_kolla_and_private_non_replacing_config
    _stdout, stderr, status = run_action("setup")
    assert status.success?, stderr
    assert_includes commands, "uv venv --python 3.12"
    assert_includes commands, "requirements.txt"
    assert_includes commands, "kolla-ansible install-deps"
    assert_includes commands, "kolla-genpwd"
    assert_equal "0700", format("%04o", File.stat(@private).mode & 0o777)
    assert_equal "0600", format("%04o", File.stat(File.join(@private, "passwords.yml")).mode & 0o777)

    File.write(File.join(@private, "passwords.yml"), "keystone_admin_password: preserve-me\n")
    _stdout, stderr, status = run_action("setup")
    assert status.success?, stderr
    assert_equal "keystone_admin_password: preserve-me\n", File.read(File.join(@private, "passwords.yml"))
    refute_includes stderr, "preserve-me"
  end

  def test_deploy_uses_private_config_and_versioned_inventory
    _stdout, stderr, status = run_action("deploy")
    assert status.success?, stderr
    assert_includes commands, "kolla-ansible deploy"
    assert_includes commands, "--configdir #{@private}"
    assert_includes commands, "--passwords #{File.join(@private, 'passwords.yml')}"
    assert_includes commands, "openstack/inventory/controller"
  end

  def test_tunnel_is_loopback_only_and_targets_horizon_on_management
    _stdout, stderr, status = run_action("tunnel")
    assert status.success?, stderr
    assert_includes commands, "127.0.0.1:8080:192.168.10.11:80"
    refute_includes commands, "0.0.0.0:8080"
  end

  def test_configuration_is_controller_only_and_does_not_use_physical_external_interface
    globals = YAML.safe_load(File.read(File.join(ROOT, "openstack/globals.yml")), aliases: true)
    assert_equal "2025.2", globals["openstack_release"]
    assert_equal "enp2s0.10", globals["network_interface"]
    assert_equal "kolla-external", globals["neutron_external_interface"]
    assert_equal "no", globals["enable_haproxy"]
    assert_equal "no", globals["enable_keepalived"]
    assert_equal "no", globals["enable_heat"]
    assert_equal "no", globals["enable_cinder"]
    assert_equal "no", globals["enable_prometheus"]

    inventory = File.read(File.join(ROOT, "openstack/inventory/controller"))
    assert_includes inventory, "mgmt-01"
    assert_includes inventory, "ansible_host=192.168.1.208"
    refute_includes inventory, "localhost       ansible_connection=local\n\n[network]"
    compute = inventory[/\[compute\]\n(.*?)(?=^\[)/m, 1]
    assert_equal "", compute.to_s.strip
    refute_includes File.read(File.join(ROOT, "openstack/requirements.txt")), "master"
    assert_includes File.read(File.join(ROOT, "openstack/requirements.txt")), "kolla-ansible==21.3.0"
  end

  def test_unknown_action_is_rejected
    _stdout, _stderr, status = run_action("destroy")
    refute status.success?
  end
end
