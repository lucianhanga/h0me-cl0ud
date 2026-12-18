require "minitest/autorun"
require "open3"
require "tmpdir"
require "fileutils"
require "rbconfig"

class H0meHostDashboardTest < Minitest::Test
  def setup
    @directory = Dir.mktmpdir
    @ansible = File.join(@directory, "ansible")
    FileUtils.mkdir_p(@ansible)
    FileUtils.cp(File.expand_path("../ansible/h0me-host", __dir__), @ansible)
    FileUtils.cp_r(File.expand_path("../ansible/inventory", __dir__), @ansible)
    @wrapper = File.join(@ansible, "h0me-host")
    @key = File.join(@directory, "test-key")
    File.write(@key, "dummy test key\n")
    @marker = File.join(@directory, "ssh-called")
    fake_bin = File.join(@directory, "bin")
    FileUtils.mkdir_p(fake_bin)
    fake_ssh = File.join(fake_bin, "ssh")
    File.write(fake_ssh, <<~RUBY)
      #!#{RbConfig.ruby}
      File.write(ENV.fetch("FAKE_SSH_MARKER"), "called\n")
      puts "FAKE_SSH_ARGS"
      puts ARGV
    RUBY
    FileUtils.chmod(0o755, fake_ssh)
    @environment = {
      "PATH" => "#{fake_bin}:#{ENV.fetch("PATH")}",
      "H0ME_CLOUD_SSH_PRIVATE_KEY" => @key,
      "FAKE_SSH_MARKER" => @marker
    }
  end

  def teardown
    FileUtils.remove_entry(@directory)
  end

  def test_default_forwards_to_ceph01_with_the_configured_key_and_strict_ssh
    stdout, stderr, status = run_wrapper("dashboard")

    assert status.success?, stderr
    assert_equal [
      "-N",
      "-i", @key,
      "-o", "BatchMode=yes",
      "-o", "ConnectTimeout=5",
      "-o", "ExitOnForwardFailure=yes",
      "-o", "StrictHostKeyChecking=yes",
      "-o", "ServerAliveInterval=5",
      "-o", "ServerAliveCountMax=2",
      "-L", "127.0.0.1:8443:192.168.10.13:8443",
      "cloudadmin@192.168.1.204"
    ], fake_ssh_arguments(stdout)
    assert_includes stdout, "https://localhost:8443"
    assert_includes stdout, "Press Ctrl+C"
    assert_includes stdout, "another current Ceph host"
    assert_includes stdout, "h0me-host dashboard ceph-02"
  end

  def test_explicit_ceph02_uses_its_vlan10_dashboard_and_inventory_ssh_addresses
    stdout, stderr, status = run_wrapper("dashboard", "ceph-02")

    assert status.success?, stderr
    assert_equal [
      "-N",
      "-i", @key,
      "-o", "BatchMode=yes",
      "-o", "ConnectTimeout=5",
      "-o", "ExitOnForwardFailure=yes",
      "-o", "StrictHostKeyChecking=yes",
      "-o", "ServerAliveInterval=5",
      "-o", "ServerAliveCountMax=2",
      "-L", "127.0.0.1:8443:192.168.10.14:8443",
      "cloudadmin@192.168.1.205"
    ], fake_ssh_arguments(stdout)
  end

  def test_explicit_ceph02_suggests_ceph01_instead_of_itself
    stdout, stderr, status = run_wrapper("dashboard", "ceph-02")

    assert status.success?, stderr
    assert_includes stdout, "h0me-host dashboard ceph-01"
    refute_includes stdout, "h0me-host dashboard ceph-02"
  end

  def test_rejects_management_unknown_and_planned_names_before_ssh
    ["mgmt-01", "unknown", "mgmt-02"].each do |hostname|
      stdout, stderr, status = run_wrapper("dashboard", hostname)

      refute status.success?, "dashboard unexpectedly accepted #{hostname}"
      assert_match(/current Ceph host|Unknown or planned host/, stderr)
      refute_includes stdout, "FAKE_SSH_ARGS"
      refute File.exist?(@marker), "SSH was called for #{hostname}"
    end
  end

  def test_usage_documents_dashboard_and_alternate_host_recovery
    stdout, stderr, status = run_wrapper("help")

    assert status.success?, stderr
    assert_includes stdout, "dashboard"
    assert_includes stdout, "default: ceph-01"
    assert_includes stdout, "another current Ceph host after failure"
    refute File.exist?(@marker)
  end

  private

  def run_wrapper(*arguments)
    Open3.capture3(@environment, RbConfig.ruby, @wrapper, *arguments)
  end

  def fake_ssh_arguments(stdout)
    stdout.split("FAKE_SSH_ARGS\n", 2).fetch(1).lines(chomp: true)
  end
end
