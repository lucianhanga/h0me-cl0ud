require "yaml"

class LocalEnvironment
  DEFAULT_PRIVATE_ROOT = "~/private/h0me-cl0ud"
  DEFAULT_SSH_KEY = "~/.ssh/h0me_cloud_admin"

  def self.load_values(path)
    return {} unless File.file?(path)

    File.foreach(path).with_index(1).each_with_object({}) do |(line, line_number), values|
      content = line.strip
      next if content.empty? || content.start_with?("#")

      content = content.sub(/\Aexport\s+/, "")
      key, value = content.split("=", 2)
      raise ArgumentError, "Invalid .env entry at line #{line_number}" unless key&.match?(/\A[A-Za-z_][A-Za-z0-9_]*\z/) && value

      parsed = YAML.safe_load("value: #{value.strip}", aliases: false)["value"]
      raise ArgumentError, "Non-string .env value at line #{line_number}" unless parsed.is_a?(String)

      values[key] = parsed
    end
  end

  def self.from_env_file(path, environment: ENV)
    new(environment: environment.to_h.merge(load_values(path)))
  end

  def initialize(environment: ENV)
    @environment = environment
  end

  def apply!
    @environment["H0ME_CLOUD_PRIVATE_ROOT"] = private_root
    @environment["H0ME_CLOUD_SSH_PRIVATE_KEY"] = ssh_private_key
    @environment
  end

  def private_root
    expand_path(@environment.fetch("H0ME_CLOUD_PRIVATE_ROOT", DEFAULT_PRIVATE_ROOT))
  end

  def ssh_private_key
    expand_path(@environment.fetch("H0ME_CLOUD_SSH_PRIVATE_KEY", DEFAULT_SSH_KEY))
  end

  def switch_backup_directory
    File.join(private_root, "switch-backups")
  end

  def monitoring_identity
    File.join(private_root, "monitoring-backup/identity")
  end

  def monitoring_recipient
    File.join(private_root, "monitoring-backup/recipient")
  end

  private

  def expand_path(value)
    home = @environment.fetch("HOME", Dir.home)
    File.expand_path(value.sub(/\A~(?=\/|$)/, home))
  end
end
