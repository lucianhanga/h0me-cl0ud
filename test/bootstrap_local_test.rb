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
    @environment = {"HOME" => @directory, "H0ME_CLOUD_PRIVATE_ROOT" => @private_root, "H0ME_CLOUD_SKIP_DEPENDENCIES" => "1"}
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

  def test_credentials_directory_is_private_and_idempotent
    credentials = File.join(@private_root, "credentials")
    bootstrap.run
    assert File.directory?(credentials)
    assert_equal "0700", format("%04o", File.stat(credentials).mode & 0o777)
    FileUtils.chmod(0o755, credentials)
    bootstrap.run
    assert_equal "0700", format("%04o", File.stat(credentials).mode & 0o777)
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

  def test_dependencies_are_installed_once_without_replacing_existing_environments
    @environment.delete("H0ME_CLOUD_SKIP_DEPENDENCIES")
    commands = []
    runner = lambda do |*arguments|
      commands << arguments
      if arguments.include?("venv")
        python = File.join(@repo, "ansible/.venv/bin/python")
        FileUtils.mkdir_p(File.dirname(python))
        File.write(python, "dummy\n")
        FileUtils.chmod(0o755, python)
      elsif arguments.first == "ansible-galaxy"
        manifest = File.join(@repo, "ansible/.collections/ansible_collections/community/routeros/MANIFEST.json")
        FileUtils.mkdir_p(File.dirname(manifest))
        File.write(manifest, "{}\n")
      else
        marker = File.join(@repo, "ansible/.venv/lib/python3.15/site-packages/librouteros/__init__.py")
        FileUtils.mkdir_p(File.dirname(marker))
        File.write(marker, "dummy\n")
      end
      true
    end
    instance = BootstrapLocal.new(repo_root: @repo, environment: @environment, command_runner: runner)
    instance.run
    instance.run
    assert_equal 3, commands.length
    assert_equal "venv", commands[0][2]
    assert_equal "ansible-galaxy", commands[2][0]
    assert_includes commands[2], "--force"
  end

  def test_only_the_legacy_ssh_key_placeholder_is_replaced
    env_path = File.join(@repo, "ansible/.env")
    File.write(env_path, "H0ME_CLOUD_PRIVATE_ROOT=#{@private_root}\nH0ME_CLOUD_SSH_PRIVATE_KEY=/absolute/path/to/h0me_cloud_admin\n")
    bootstrap.run
    assert_includes File.read(env_path), "H0ME_CLOUD_SSH_PRIVATE_KEY=~/.ssh/h0me_cloud_admin\n"
    File.write(env_path, "H0ME_CLOUD_PRIVATE_ROOT=#{@private_root}\nH0ME_CLOUD_SSH_PRIVATE_KEY=/custom/key\n")
    bootstrap.run
    assert_includes File.read(env_path), "H0ME_CLOUD_SSH_PRIVATE_KEY=/custom/key\n"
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
    bootstrap.run(migrate: true, legacy_roots: [legacy])
    duplicate = File.join(legacy, ".superpowers/switch-backups/test.rsc")
    FileUtils.mkdir_p(File.dirname(duplicate))
    File.write(duplicate, "private-backup\n")
    bootstrap.run(migrate: true, legacy_roots: [legacy])
    refute File.exist?(duplicate)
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

  def test_symlinked_legacy_directory_and_file_are_rejected_without_external_changes
    external = File.join(@directory, "external")
    FileUtils.mkdir_p(external)
    File.write(File.join(external, "secret.txt"), "untouched\n")
    legacy = File.join(@directory, "legacy")
    FileUtils.mkdir_p(File.join(legacy, ".superpowers"))
    File.symlink(external, File.join(legacy, ".superpowers/switch-backups"))
    assert_raises(RuntimeError) { bootstrap.run(migrate: true, legacy_roots: [legacy]) }
    assert_equal "untouched\n", File.read(File.join(external, "secret.txt"))

    FileUtils.remove_entry(legacy)
    FileUtils.mkdir_p(File.join(legacy, ".superpowers/switch-backups"))
    File.symlink(File.join(external, "secret.txt"), File.join(legacy, ".superpowers/switch-backups/test.rsc"))
    assert_raises(RuntimeError) { bootstrap.run(migrate: true, legacy_roots: [legacy]) }
    assert_equal "untouched\n", File.read(File.join(external, "secret.txt"))
  end

  def test_dangling_symlink_destinations_are_rejected_without_external_writes
    external = File.join(@directory, "external.txt")
    target = File.join(@private_root, "autoinstall/hosts/ceph-02/user-data")
    FileUtils.mkdir_p(File.dirname(target))
    File.symlink(external, target)
    assert_raises(RuntimeError) { bootstrap.run(host: "ceph-02") }
    refute File.exist?(external)

    legacy = File.join(@directory, "legacy")
    write_legacy(legacy, "trusted-key", "private-backup")
    backup_target = File.join(@private_root, "switch-backups/test.rsc")
    File.symlink(File.join(@directory, "dangling-target"), backup_target)
    assert_raises(RuntimeError) { bootstrap.run(migrate: true, legacy_roots: [legacy]) }
    assert File.symlink?(backup_target)
  end

  def test_private_root_is_rejected_inside_another_checkout_and_through_symlink_alias
    other_repo = File.join(@directory, "other-repo")
    FileUtils.mkdir_p(File.join(other_repo, ".git"))
    @environment["H0ME_CLOUD_PRIVATE_ROOT"] = File.join(other_repo, "private")
    assert_raises(ArgumentError) { bootstrap.run }

    alias_path = File.join(@directory, "alias")
    File.symlink(@repo, alias_path)
    @environment["H0ME_CLOUD_PRIVATE_ROOT"] = File.join(alias_path, "private")
    assert_raises(ArgumentError) { bootstrap.run }
  end

  def test_sensitive_log_files_default_to_mode_0600
    legacy = File.join(@directory, "legacy")
    log = File.join(legacy, "autoinstall/hosts/installer-logs/ceph-02/installer.tar.gz")
    FileUtils.mkdir_p(File.dirname(log))
    File.write(log, "dummy-private-log\n")
    bootstrap.run(migrate: true, legacy_roots: [legacy])
    migrated = File.join(@private_root, "autoinstall/logs/ceph-02/installer.tar.gz")
    assert_equal "0600", format("%04o", File.stat(migrated).mode & 0o777)
  end

  def test_missing_explicit_legacy_root_fails_loudly
    missing = File.join(@directory, "missing")
    assert_raises(RuntimeError) { bootstrap.run(migrate: true, legacy_roots: [missing]) }
  end

  def test_backup_and_shared_recovery_contents_are_preserved
    legacy = File.join(@directory, "legacy")
    FileUtils.mkdir_p(File.join(legacy, ".superpowers/backups"))
    FileUtils.mkdir_p(File.join(legacy, ".superpowers/shared"))
    File.write(File.join(legacy, ".superpowers/backups/export.rsc"), "dummy-export\n")
    File.write(File.join(legacy, ".superpowers/shared/recovery.log"), "dummy-log\n")
    bootstrap.run(migrate: true, legacy_roots: [legacy])
    recovery = File.join(@private_root, "recovery/legacy")
    assert_equal "dummy-export\n", File.read(File.join(recovery, "export.rsc"))
    assert_equal "dummy-log\n", File.read(File.join(recovery, "shared/recovery.log"))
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
