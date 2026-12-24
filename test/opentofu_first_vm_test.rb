#!/usr/bin/env ruby
require "fileutils"
require "minitest/autorun"
require "open3"
require "tmpdir"

class OpenTofuFirstVmTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  WRAPPER = File.join(ROOT, "script/opentofu-first-vm.rb")
  STACK = File.join(ROOT, "opentofu/first-vm")

  def setup
    @directory = Dir.mktmpdir("opentofu-first-vm")
    @private = File.join(@directory, "private")
    @log = File.join(@directory, "commands.log")
    @stub = File.join(@directory, "tofu")
    File.write(@stub, <<~SH)
      #!/bin/sh
      printf '%s\n' "$*" >> "#{@log}"
      [ "$1" = "version" ] && printf 'OpenTofu v1.11.5\n'
      printf 'AUTH=%s\n' "$TF_VAR_auth_url" >> "#{@log}"
      printf 'OVERRIDES=%s\n' "$TF_VAR_endpoint_overrides" >> "#{@log}"
      [ "$1" = "output" ] && printf '{}'
      exit 0
    SH
    FileUtils.chmod(0755, @stub)
    FileUtils.mkdir_p(File.join(@private, "openstack"), mode: 0700)
    File.write(File.join(@private, "openstack", "clouds.yaml"), "openstack:\n  auth_url: http://192.168.10.11:5000/v3\n")
    File.write(File.join(@directory, "ssh"), <<~RUBY)
      #!/usr/bin/env ruby
      require "socket"
      File.open("#{File.join(@directory, "ssh.log")}", "a") { |file| file.puts(ARGV.join(" ")) }
      servers = [5000, 8774, 9292, 9696].map { |port| TCPServer.new("127.0.0.1", port) }
      sleep 2
      servers.each(&:close)
    RUBY
    FileUtils.chmod(0755, File.join(@directory, "ssh"))
    @environment = {
      "H0ME_TOFU_BIN" => @stub,
      "H0ME_TOFU_SSH" => File.join(@directory, "ssh"),
      "H0ME_TOFU_BREW" => File.join(@directory, "brew-missing"),
      "H0ME_CLOUD_PRIVATE_ROOT" => @private,
      "H0ME_OPENSTACK_CONFIG_DIR" => File.join(@private, "openstack"),
      "STUB_LOG" => @log,
    }
  end

  def teardown
    FileUtils.remove_entry(@directory)
  end

  def run_wrapper(action, extra_environment = {})
    Open3.capture3(@environment.merge(extra_environment), "ruby", WRAPPER, action)
  end

  def commands
    File.exist?(@log) ? File.read(@log) : ""
  end

  def test_stack_uses_only_declared_open_tofu_owned_resources
    main = File.read(File.join(STACK, "main.tf"))
    variables = File.read(File.join(STACK, "variables.tf"))
    outputs = File.read(File.join(STACK, "outputs.tf"))

    assert_includes main, 'source  = "terraform-provider-openstack/openstack"'
    assert_includes main, 'version = "~> 3.6.0"'
    assert_includes main, 'backend "local" {}'
    assert_includes main, 'cloud              = "kolla-admin"'
    %w[h0me-cirros-0.6.3 h0me-small h0me-tenant h0me-external h0me-vm-access h0me-admin].each do |name|
      assert_includes main, name
    end
    assert_equal 1, main.scan('resource "openstack_compute_instance_v2"').length
    assert_equal 1, main.scan('resource "openstack_networking_floatingip_v2"').length
    assert_equal 1, main.scan('resource "openstack_networking_floatingip_associate_v2"').length
    assert_includes main, 'data "openstack_networking_port_v2"'
    assert_includes main, "port_id"
    assert_includes variables, 'default     = "h0me-tofu-01"'
    assert_includes outputs, "fixed_ip_v4"
    assert_includes outputs, "floating_ip"
    refute_includes main, "h0me-test-01"
    refute_includes main, "prevent_destroy"
    refute_match(/password|private_key|secret/i, main)
  end

  def test_setup_and_read_only_actions_use_private_backend_without_creating_resources
    2.times { assert run_wrapper("setup").last.success? }
    %w[init plan output].each { |action| assert run_wrapper(action).last.success?, action }

    state = File.join(@private, "opentofu", "first-vm", "terraform.tfstate")
    assert_includes commands, "-backend-config=path=#{state}"
    assert_includes commands, "-chdir=#{File.join(ROOT, "opentofu/first-vm")}"
    assert_equal "0700", format("%04o", File.stat(File.join(@private, "opentofu")).mode & 0777)
    refute_includes commands, " apply"
    refute_includes commands, "destroy"
    refute_includes commands, "h0me-test-01"
  end

  def test_apply_and_destroy_require_exact_approval
    %w[apply destroy].each do |action|
      _stdout, stderr, status = run_wrapper(action)
      refute status.success?, action
      assert_includes stderr, action.upcase
      assert_includes stderr, "h0me-tofu-01-approved"
      refute_includes commands, action == "apply" ? "-auto-approve" : "never-destroy"
    end
  end

  def test_ssh_tunnel_mode_uses_local_endpoints_only
    _stdout, stderr, status = run_wrapper("apply", {
      "H0ME_TOFU_APPLY_APPROVED" => "h0me-tofu-01-approved",
      "H0ME_TOFU_SSH_TUNNEL" => "1",
    })
    assert status.success?, stderr
    assert_includes commands, "http://127.0.0.1:5000/v3"
    assert_includes commands, "http://127.0.0.1:8774/v2.1/"
    assert_includes commands, "http://127.0.0.1:9292/v2/"
    assert_includes commands, "http://127.0.0.1:9696/v2.0/"

    ssh_log = File.read(File.join(@directory, "ssh.log"))
    %w[5000 8774 9292 9696].each { |port| assert_includes ssh_log, "-L 127.0.0.1:#{port}:192.168.10.11:#{port}" }
    assert_includes ssh_log, "StrictHostKeyChecking=yes"
    assert_includes ssh_log, "ExitOnForwardFailure=yes"
    assert_includes ssh_log, "ConnectTimeout=10"
    assert_includes ssh_log, "-L 127.0.0.1:5000:192.168.10.11:5000"

    config = File.join(@private, "opentofu", "first-vm", "tunnel-clouds.yaml")
    assert File.exist?(config)
    assert_includes File.read(config), "127.0.0.1"
    refute_includes File.read(config), "192.168.10.11"
  end

  def test_dead_tunnel_fails_before_tofu
    _stdout, stderr, status = run_wrapper("apply", {
      "H0ME_TOFU_APPLY_APPROVED" => "h0me-tofu-01-approved",
      "H0ME_TOFU_SSH" => "/usr/bin/false",
      "H0ME_TOFU_SSH_TUNNEL" => "1",
    })
    refute status.success?
    assert_includes stderr, "tunnel"
    assert_includes stderr, "forward"
    refute_includes commands, " apply"
  end

  def test_apply_uses_approved_action_without_printing_credentials
    _stdout, stderr, status = run_wrapper("apply", "H0ME_TOFU_APPLY_APPROVED" => "h0me-tofu-01-approved")
    assert status.success?, stderr
    assert_includes commands, "apply"
    refute_includes commands, "password"
    refute_includes commands, "secret"
  end
end
