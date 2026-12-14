require "minitest/autorun"
require "open3"
require "tmpdir"
require "fileutils"
require "rbconfig"
require "pathname"
require_relative "../script/local_environment"
require_relative "../script/with-local-env"

class LocalEnvironmentTest < Minitest::Test
  def test_expands_private_root_and_derives_stable_paths
    environment = {"HOME" => "/home/test", "H0ME_CLOUD_PRIVATE_ROOT" => "~/private/custom"}
    local = LocalEnvironment.new(environment: environment)
    assert_equal "/home/test/private/custom", local.private_root
    assert_equal "/home/test/private/custom/switch-backups", local.switch_backup_directory
    assert_equal "/home/test/private/custom/monitoring-backup/identity", local.monitoring_identity
    assert_equal "/home/test/private/custom/monitoring-backup/recipient", local.monitoring_recipient
  end

  def test_loads_only_nonsecret_key_value_settings_without_shell_evaluation
    Dir.mktmpdir do |directory|
      env_file = File.join(directory, ".env")
      marker = File.join(directory, "must-not-exist")
      File.write(env_file, "H0ME_CLOUD_PRIVATE_ROOT=/tmp/private\nH0ME_CLOUD_SSH_PRIVATE_KEY=/tmp/key\n")
      values = LocalEnvironment.load_values(env_file)
      assert_equal "/tmp/private", values["H0ME_CLOUD_PRIVATE_ROOT"]
      assert_equal "/tmp/key", values["H0ME_CLOUD_SSH_PRIVATE_KEY"]
      refute File.exist?(marker)
    end
  end

  def test_wrapper_preserves_arguments_and_sets_ansible_config
    Dir.mktmpdir do |directory|
      output, status = Open3.capture2e(
        {"H0ME_CLOUD_PRIVATE_ROOT" => directory},
        RbConfig.ruby,
        File.expand_path("../script/with-local-env.rb", __dir__),
        RbConfig.ruby,
        "-e",
        'STDOUT.write([ENV["H0ME_CLOUD_PRIVATE_ROOT"], ARGV.join("|")].join("\n"))',
        "one argument",
        "two$arguments"
      )
      assert status.success?, output
      assert_equal "#{directory}\none argument|two$arguments", output
    end
  end

  def test_wrapper_applies_values_loaded_from_the_selected_env_file
    Dir.mktmpdir do |directory|
      env_file = File.join(directory, ".env")
      File.write(env_file, "H0ME_CLOUD_PRIVATE_ROOT=#{directory}/private\n")
      output, status = Open3.capture2e(
        {"H0ME_CLOUD_ENV_FILE" => env_file},
        RbConfig.ruby,
        File.expand_path("../script/with-local-env.rb", __dir__),
        RbConfig.ruby,
        "-e",
        'STDOUT.write(ENV.fetch("H0ME_CLOUD_PRIVATE_ROOT", "missing"))'
      )
      assert status.success?, output
      assert_equal "#{directory}/private", output
    end
  end

  def test_autoinstall_compatibility_link_is_git_ignored
    gitignore = File.read(File.join(__dir__, "../.gitignore"))
    assert_includes gitignore, "/autoinstall/hosts\n"
  end

  def test_explicit_environment_values_override_the_env_file
    Dir.mktmpdir do |directory|
      env_file = File.join(directory, ".env")
      File.write(env_file, "H0ME_CLOUD_PRIVATE_ROOT=/from-file\nH0ME_CLOUD_SSH_PRIVATE_KEY=/from-file-key\n")
      environment = {
        "H0ME_CLOUD_PRIVATE_ROOT" => "/from-environment",
        "H0ME_CLOUD_SSH_PRIVATE_KEY" => "/from-environment-key"
      }
      local = LocalEnvironment.from_env_file(env_file, environment: environment)
      assert_equal "/from-environment", local.private_root
      assert_equal "/from-environment-key", local.ssh_private_key
    end
  end

  def test_monitoring_and_host_verification_use_shared_private_environment
    root = Pathname.new(__dir__).parent
    ["script/monitoring-offsite-setup.rb", "script/monitoring-recovery.rb"].each do |path|
      source = File.read(root / path)
      assert_includes source, 'require_relative "local_environment"'
      assert_includes source, "local.monitoring_identity"
      refute_includes source, "~/.config/h0me-cl0ud"
    end
    setup_source = File.read(root / "script/monitoring-offsite-setup.rb")
    assert_includes setup_source, "local.monitoring_recipient"
    verifier = File.read(root / "autoinstall/verify-host.rb")
    assert_includes verifier, 'require_relative "../script/local_environment"'
    assert_includes verifier, "LocalEnvironment.from_env_file"
  end
end
