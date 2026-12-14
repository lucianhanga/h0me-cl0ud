require "minitest/autorun"
require "tmpdir"
require "fileutils"
require_relative "../script/bootstrap-local"

class BootstrapLocalTest < Minitest::Test
  def setup
    @directory = Dir.mktmpdir
    @repo = File.join(@directory, "repo")
    @private_root = File.join(@directory, "private")
    FileUtils.mkdir_p(File.join(@repo, "ansible"))
    FileUtils.mkdir_p(File.join(@repo, "autoinstall"))
    File.write(File.join(@repo, "ansible/.env.example"), "H0ME_CLOUD_PRIVATE_ROOT=~/private/h0me-cl0ud\nH0ME_CLOUD_SSH_PRIVATE_KEY=~/.ssh/h0me_cloud_admin\n")
    File.write(File.join(@repo, "autoinstall/user-data"), "template-user-data\n")
    File.write(File.join(@repo, "autoinstall/meta-data"), "template-meta-data\n")
    File.write(File.join(@repo, "autoinstall/dongles.example.yml"), "seed:\n  hostname: REPLACE_WITH_HOSTNAME\n")
    File.write(File.join(@repo, "autoinstall/address-ledger.yml"), "hosts:\n  ceph-02: {}\n")
    @environment = {"HOME" => @directory, "H0ME_CLOUD_PRIVATE_ROOT" => @private_root}
  end

  def teardown
    FileUtils.remove_entry(@directory)
  end

  def bootstrap
    BootstrapLocal.new(repo_root: @repo, environment: @environment)
  end

  def test_fresh_and_repeated_setup_preserve_configuration_and_modes
    bootstrap.run
    env_path = File.join(@repo, "ansible/.env")
    assert File.file?(env_path)
    assert_equal "0700", format("%04o", File.stat(@private_root).mode & 0o777)
    assert File.file?(File.join(@private_root, "autoinstall/dongles.yml"))
    File.write(env_path, "H0ME_CLOUD_PRIVATE_ROOT=/custom/preserved\n")
    bootstrap.run
    assert_equal "H0ME_CLOUD_PRIVATE_ROOT=/custom/preserved\n", File.read(env_path)
  end

  def test_host_templates_are_created_once_and_unknown_hosts_are_rejected
    bootstrap.run(host: "ceph-02")
    host_file = File.join(@private_root, "autoinstall/hosts/ceph-02/user-data")
    assert_equal "template-user-data\n", File.read(host_file)
    File.write(host_file, "custom-private-content\n")
    bootstrap.run(host: "ceph-02")
    assert_equal "custom-private-content\n", File.read(host_file)
    assert_raises(ArgumentError) { bootstrap.run(host: "unknown") }
    assert_raises(ArgumentError) { bootstrap.run(host: "../escape") }
  end

  def test_private_root_inside_repository_is_rejected_before_creation
    inside = File.join(@repo, "private")
    @environment["H0ME_CLOUD_PRIVATE_ROOT"] = inside
    assert_raises(ArgumentError) { bootstrap.run }
    refute Dir.exist?(inside)
  end

  def test_migration_moves_selected_material_and_preserves_compatibility
    legacy = File.join(@directory, "legacy")
    write_legacy(legacy, "trusted-key", "private-backup")
    bootstrap.run(migrate: true, legacy_roots: [legacy])
    assert_equal "private-backup\n", File.read(File.join(@private_root, "switch-backups/test.rsc"))
    assert_equal "trusted-key\n", File.read(File.join(@private_root, "known-hosts/routeros"))
    assert_equal "host-data\n", File.read(File.join(@private_root, "autoinstall/hosts/ceph-02/user-data"))
    refute File.exist?(File.join(legacy, ".superpowers/switch-backups/test.rsc"))
    link = File.join(@repo, "autoinstall/hosts")
    assert File.symlink?(link)
    assert_equal File.join(@private_root, "autoinstall/hosts"), File.readlink(link)
  end

  def test_migration_conflict_never_overwrites_existing_private_material
    legacy = File.join(@directory, "legacy")
    write_legacy(legacy, "trusted-key", "private-backup")
    bootstrap.run(migrate: true, legacy_roots: [legacy])
    conflicting = File.join(@directory, "conflicting")
    write_legacy(conflicting, "different-key", "different-backup")
    assert_raises(RuntimeError) { bootstrap.run(migrate: true, legacy_roots: [conflicting]) }
    assert_equal "trusted-key\n", File.read(File.join(@private_root, "known-hosts/routeros"))
    assert_equal "private-backup\n", File.read(File.join(@private_root, "switch-backups/test.rsc"))
  end

  def test_nonempty_real_host_directory_is_not_replaced_without_migration
    directory = File.join(@repo, "autoinstall/hosts")
    FileUtils.mkdir_p(directory)
    File.write(File.join(directory, "user-data"), "keep-me\n")
    assert_raises(RuntimeError) { bootstrap.run }
    assert_equal "keep-me\n", File.read(File.join(directory, "user-data"))
  end

  def test_monitoring_identity_migration_uses_private_root
    old_directory = File.join(@directory, ".config/h0me-cl0ud")
    FileUtils.mkdir_p(old_directory)
    File.write(File.join(old_directory, "backup-identity"), "dummy-identity\n")
    bootstrap.run(migrate: true, legacy_roots: [])
    assert_equal "dummy-identity\n", File.read(File.join(@private_root, "monitoring-backup/identity"))
    refute File.exist?(File.join(old_directory, "backup-identity"))
  end

  private

  def write_legacy(root, host_key, backup)
    FileUtils.mkdir_p(File.join(root, ".superpowers/switch-backups"))
    FileUtils.mkdir_p(File.join(root, ".superpowers/shared"))
    FileUtils.mkdir_p(File.join(root, "autoinstall/hosts/ceph-02"))
    File.write(File.join(root, ".superpowers/switch-backups/test.rsc"), "#{backup}\n")
    File.write(File.join(root, ".superpowers/shared/known_hosts"), "#{host_key}\n")
    File.write(File.join(root, ".superpowers/shared/ca-v2.crt"), "dummy-certificate\n")
    File.write(File.join(root, "autoinstall/hosts/ceph-02/user-data"), "host-data\n")
  end
end
