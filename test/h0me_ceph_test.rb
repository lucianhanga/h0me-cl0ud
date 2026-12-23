require "minitest/autorun"
require "open3"
require "tmpdir"
require "fileutils"
require "rbconfig"

class H0meCephTest < Minitest::Test
  def setup
    @directory = Dir.mktmpdir
    @ansible = File.join(@directory, "ansible")
    FileUtils.mkdir_p(@ansible)
    FileUtils.cp(File.expand_path("../ansible/h0me-ceph", __dir__), @ansible)
    FileUtils.cp_r(File.expand_path("../ansible/inventory", __dir__), @ansible)
    @wrapper = File.join(@ansible, "h0me-ceph")
    @key = File.join(@directory, "test-key")
    File.write(@key, "dummy test key\n")
    @log = File.join(@directory, "commands.jsonl")
    fake_bin = File.join(@directory, "bin")
    FileUtils.mkdir_p(fake_bin)
    ["ssh", "ansible-playbook"].each do |name|
      path = File.join(fake_bin, name)
      File.write(path, <<~RUBY)
        #!#{RbConfig.ruby}
        require "json"
        File.open(ENV.fetch("FAKE_COMMAND_LOG"), "a") { |file| file.puts(JSON.generate(command: #{name.inspect}, args: ARGV)) }
        puts "FAKE_COMMAND_ARGS"
        puts ARGV
      RUBY
      FileUtils.chmod(0o755, path)
    end
    @environment = {
      "PATH" => "#{fake_bin}:#{ENV.fetch("PATH")}",
      "H0ME_CLOUD_SSH_PRIVATE_KEY" => @key,
      "FAKE_COMMAND_LOG" => @log
    }
  end

  def teardown
    FileUtils.remove_entry(@directory)
  end

  def test_default_tunnel_uses_verified_ssh_and_ceph01_management_address
    stdout, stderr, status = run_wrapper("object-tunnel")
    assert status.success?, stderr
    assert_equal [
      "-N", "-i", @key,
      "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "ExitOnForwardFailure=yes",
      "-o", "StrictHostKeyChecking=yes", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
      "-L", "127.0.0.1:9443:192.168.10.13:9443", "cloudadmin@192.168.1.204"
    ], fake_arguments(stdout)
    assert_includes stdout, "https://localhost:9443"
    assert_includes stdout, "ceph-rgw-tls.crt"
    assert_includes stdout, "h0me-ceph object-tunnel ceph-02"
  end

  def test_alternate_tunnel_uses_ceph03_inventory_addresses
    stdout, stderr, status = run_wrapper("object-tunnel", "ceph-03")
    assert status.success?, stderr
    assert_includes fake_arguments(stdout), "127.0.0.1:9443:192.168.10.15:9443"
    assert_includes fake_arguments(stdout), "cloudadmin@192.168.1.207"
    assert_includes stdout, "h0me-ceph object-tunnel ceph-01"
  end

  def test_apply_and_disk_audit_use_only_their_reviewed_playbooks
    stdout, stderr, status = run_wrapper("apply-object-storage")
    assert status.success?, stderr
    assert_equal ["playbooks/ceph.yml", "--limit", "ceph-01", "--private-key", @key], fake_arguments(stdout)

    stdout, stderr, status = run_wrapper("disks", "ceph-02")
    assert status.success?, stderr
    assert_equal ["playbooks/ceph-disk-audit.yml", "--limit", "ceph-02", "--private-key", @key], fake_arguments(stdout)
  end

  def test_rbd_client_apply_and_check_use_only_cmp01_and_the_reviewed_playbook
    stdout, stderr, status = run_wrapper("apply-rbd-client")
    assert status.success?, stderr
    assert_equal ["playbooks/ceph-rbd-client.yml", "--limit", "cmp-01", "--private-key", @key], fake_arguments(stdout)

    stdout, stderr, status = run_wrapper("check-rbd")
    assert status.success?, stderr
    assert_equal ["playbooks/ceph-rbd-client.yml", "--limit", "cmp-01", "--private-key", @key, "--check"], fake_arguments(stdout)
  end

  def test_rbd_acceptance_uses_only_its_explicit_playbook_on_cmp01
    stdout, stderr, status = run_wrapper("accept-rbd")
    assert status.success?, stderr
    assert_equal ["playbooks/ceph-rbd-acceptance.yml", "--limit", "cmp-01", "--private-key", @key], fake_arguments(stdout)
  end

  def test_rbd_client_actions_reject_hostname_arguments_before_execution
    ["apply-rbd-client", "check-rbd", "accept-rbd"].each do |action|
      _stdout, stderr, status = run_wrapper(action, "cmp-01")
      refute status.success?, stderr
      assert_match(/usage: h0me-ceph #{action}/, stderr)
      refute File.exist?(@log), "command called for #{action}"
    end
  end

  def test_status_and_pools_are_fixed_read_only_commands
    ["status", "pools"].each do |action|
      stdout, stderr, status = run_wrapper(action)
      assert status.success?, stderr
      arguments = fake_arguments(stdout)
      assert_equal "cloudadmin@192.168.1.204", arguments[-2]
      assert_includes arguments[-1], "/usr/local/sbin/cephadm shell -- ceph"
      refute_includes arguments[-1], " apply "
      refute_includes arguments[-1], " set "
      refute_includes arguments[-1], " rm "
    end
  end

  def test_rejects_unknown_planned_non_ceph_and_missing_host_arguments_before_execution
    ["unknown", "ceph-04", "mgmt-01"].each do |hostname|
      _stdout, stderr, status = run_wrapper("object-tunnel", hostname)
      refute status.success?, stderr
      refute File.exist?(@log), "command called for #{hostname}"
    end
    _stdout, stderr, status = run_wrapper("disks")
    refute status.success?, stderr
    assert_match(/requires one current Ceph host/, stderr)
    refute File.exist?(@log)
  end

  def test_usage_lists_only_guarded_actions
    stdout, stderr, status = run_wrapper("help")
    assert status.success?, stderr
    ["status", "pools", "disks HOST", "object-tunnel", "apply-object-storage", "apply-rbd-client", "check-rbd", "accept-rbd"].each { |action| assert_includes stdout, action }
    refute_includes stdout, "ceph osd zap"
    refute File.exist?(@log)
  end

  private

  def run_wrapper(*arguments)
    Open3.capture3(@environment, RbConfig.ruby, @wrapper, *arguments)
  end

  def fake_arguments(stdout)
    stdout.split("FAKE_COMMAND_ARGS\n", 2).fetch(1).lines(chomp: true)
  end
end
