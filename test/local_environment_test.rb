require "minitest/autorun"
require "open3"
require "tmpdir"
require "fileutils"
require "rbconfig"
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
end
