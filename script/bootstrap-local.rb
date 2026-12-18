#!/usr/bin/env ruby
require "fileutils"
require "yaml"
require_relative "local_environment"

class BootstrapLocal
  PRIVATE_DIRECTORIES = %w[
    autoinstall/hosts autoinstall/images autoinstall/installer autoinstall/logs
    switch-backups known-hosts certificates credentials recovery hardware-mappings monitoring-backup
  ].freeze

  def initialize(repo_root:, environment: ENV, command_runner: nil)
    @repo_root = File.realpath(File.expand_path(repo_root))
    @environment = environment
    @command_runner = command_runner || ->(*arguments) { system(*arguments) }
    env_file = File.join(@repo_root, "ansible/.env")
    @environment = LocalEnvironment.load_values(env_file).merge(@environment) if File.file?(env_file)
    @local = LocalEnvironment.new(environment: @environment)
  end

  def run(host: nil, migrate: false, legacy_roots: [])
    validate_private_root!
    legacy_roots.each do |root|
      raise "Legacy root is missing, not a directory, or a symlink: #{root}" if File.symlink?(root) || !Dir.exist?(root)
    end
    create_environment
    migrate_monitoring if migrate
    ([@repo_root] + legacy_roots).uniq.each { |root| migrate_legacy_root(root) } if migrate
    ensure_host_compatibility_link
    create_host_templates(host) if host
    install_dependencies unless @environment["H0ME_CLOUD_SKIP_DEPENDENCIES"] == "1"
    @local.private_root
  end

  private

  def validate_private_root!
    root = @local.private_root
    raise ArgumentError, "Private root must be outside the Git repository" if root == @repo_root || root.start_with?("#{@repo_root}/")
    raise ArgumentError, "Private root must not be a file" if File.file?(root)

    existing = root
    existing = File.dirname(existing) until File.exist?(existing)
    resolved = File.realpath(existing)
    loop do
      raise ArgumentError, "Private root must not belong to a Git checkout" if resolved == @repo_root || entry_exists?(File.join(resolved, ".git"))

      parent = File.dirname(resolved)
      break if parent == resolved

      resolved = parent
    end
  rescue Errno::ENOENT
    raise ArgumentError, "Private root path cannot be resolved safely"
  end

  def create_environment
    FileUtils.mkdir_p(@local.private_root, mode: 0o700)
    PRIVATE_DIRECTORIES.each { |path| FileUtils.mkdir_p(File.join(@local.private_root, path), mode: 0o700) }
    FileUtils.chmod(0o700, [@local.private_root] + PRIVATE_DIRECTORIES.map { |path| File.join(@local.private_root, path) })

    env_path = File.join(@repo_root, "ansible/.env")
    exclusive_copy(File.join(@repo_root, "ansible/.env.example"), env_path) unless entry_exists?(env_path)
    require_regular_file(env_path)
    env_content = File.read(env_path)
    updated_content = env_content.sub(/^H0ME_CLOUD_SSH_PRIVATE_KEY=\/absolute\/path\/to\/h0me_cloud_admin$/, "H0ME_CLOUD_SSH_PRIVATE_KEY=~/.ssh/h0me_cloud_admin")
    File.write(env_path, updated_content) unless updated_content == env_content
    FileUtils.chmod(0o600, env_path)

    dongles = File.join(@local.private_root, "autoinstall/dongles.yml")
    exclusive_copy(File.join(@repo_root, "autoinstall/dongles.example.yml"), dongles) unless entry_exists?(dongles)
    require_regular_file(dongles)
    FileUtils.chmod(0o600, dongles)
  end

  def create_host_templates(hostname)
    hosts = YAML.safe_load(File.read(File.join(@repo_root, "autoinstall/address-ledger.yml"))).fetch("hosts")
    raise ArgumentError, "Unknown autoinstall host: #{hostname}" unless hostname.match?(/\A[a-z0-9-]+\z/) && hosts.key?(hostname)

    destination = File.join(@local.private_root, "autoinstall/hosts", hostname)
    FileUtils.mkdir_p(destination, mode: 0o700)
    %w[user-data meta-data].each do |name|
      target = File.join(destination, name)
      require_regular_file(target) if entry_exists?(target)
      next if entry_exists?(target)

      exclusive_copy(File.join(@repo_root, "autoinstall", name), target)
      FileUtils.chmod(0o600, target)
    end
  end

  def migrate_monitoring
    home = @environment.fetch("HOME", Dir.home)
    {
      "backup-identity" => "identity",
      "backup-recipient" => "recipient"
    }.each do |source_name, target_name|
      source = File.join(home, ".config/h0me-cl0ud", source_name)
      target = File.join(@local.private_root, "monitoring-backup", target_name)
      migrate_file(source, target) if File.exist?(source)
    end

    legacy_trust = File.join(home, ".ssh/h0me-sw01/known_hosts")
    migrate_file(legacy_trust, File.join(@local.private_root, "known-hosts/routeros")) if entry_exists?(legacy_trust)
  end

  def migrate_legacy_root(root)
    return unless Dir.exist?(root)

    {
      ".superpowers/switch-backups" => "switch-backups",
      ".superpowers/shared/known_hosts" => "known-hosts/routeros",
      ".superpowers/shared/ca-v2.crt" => "certificates/ca-v2.crt",
      ".superpowers/private" => "recovery/#{File.basename(root)}",
      "autoinstall/hosts/installer-logs" => "autoinstall/logs",
      "autoinstall/hosts/installer" => "autoinstall/installer",
      "autoinstall/hosts" => "autoinstall/hosts",
      ".superpowers/backups" => "recovery/#{File.basename(root)}",
      ".superpowers/shared" => "recovery/#{File.basename(root)}/shared"
    }.each do |source_relative, target_relative|
      source = File.join(root, source_relative)
      if source_relative == "autoinstall/hosts" && File.symlink?(source) && File.readlink(source) == File.join(@local.private_root, "autoinstall/hosts")
        next
      end
      reject_symlink(source)
      next unless entry_exists?(source)

      target = File.join(@local.private_root, target_relative)
      File.directory?(source) ? migrate_directory(source, target) : migrate_file(source, target)
    end
    remove_empty_directories(File.join(root, "autoinstall/hosts"))
  end

  def migrate_directory(source, target)
    Dir.children(source).each do |entry|
      source_path = File.join(source, entry)
      reject_symlink(source_path)
      target_path = File.join(target, entry)
      File.directory?(source_path) ? migrate_directory(source_path, target_path) : migrate_file(source_path, target_path)
    end
  end

  def migrate_file(source, target)
    reject_symlink(source)
    raise "Migration source is not a regular file: #{source}" unless File.file?(source)
    if source.include?("/autoinstall/hosts/installer/") && [".img", ".iso"].include?(File.extname(source))
      target = File.join(@local.private_root, "autoinstall/images", File.basename(source))
    end
    if entry_exists?(target)
      raise "Refusing to overwrite private material: #{target}" if File.symlink?(target) || !File.file?(target)
      raise "Refusing to overwrite private material: #{target}" unless FileUtils.compare_file(source, target)

      FileUtils.rm(source)
      return
    end
    FileUtils.mkdir_p(File.dirname(target), mode: 0o700)
    FileUtils.mv(source, target)
    public_material = target.include?("/certificates/") || target.include?("/known-hosts/") || target.end_with?("/monitoring-backup/recipient")
    FileUtils.chmod(public_material ? 0o644 : 0o600, target)
  end

  def ensure_host_compatibility_link
    link = File.join(@repo_root, "autoinstall/hosts")
    target = File.join(@local.private_root, "autoinstall/hosts")
    if File.symlink?(link)
      raise "Autoinstall compatibility link has the wrong target" unless File.readlink(link) == target
      return
    end
    if File.exist?(link)
      raise "Autoinstall hosts must be migrated before linking" if File.file?(link) || !Dir.empty?(link)

      Dir.delete(link)
    end
    File.symlink(target, link)
  end

  def remove_empty_directories(path)
    return if File.symlink?(path)
    return unless File.directory?(path)

    Dir.children(path).each { |entry| remove_empty_directories(File.join(path, entry)) }
    Dir.delete(path) if Dir.empty?(path)
  end

  def entry_exists?(path)
    File.exist?(path) || File.symlink?(path)
  end

  def reject_symlink(path)
    raise "Symlinks are not accepted during migration: #{path}" if File.symlink?(path)
  end

  def require_regular_file(path)
    raise "Private entry must be a regular, non-symlink file: #{path}" if File.symlink?(path) || !File.file?(path)
  end

  def exclusive_copy(source, target)
    raise "Refusing to replace existing entry: #{target}" if entry_exists?(target)

    File.open(target, File::WRONLY | File::CREAT | File::EXCL, 0o600) { |file| file.write(File.read(source)) }
  end

  def install_dependencies
    python = File.join(@repo_root, "ansible/.venv/bin/python")
    run_command("python3", "-m", "venv", File.join(@repo_root, "ansible/.venv")) unless File.executable?(python)

    requirements = File.join(@repo_root, "ansible/requirements.txt")
    pip = File.join(@repo_root, "ansible/.venv/bin/pip")
    installed = Dir[File.join(@repo_root, "ansible/.venv/lib/python*/site-packages/librouteros/__init__.py")]
    run_command(pip, "install", "-r", requirements) if installed.empty?

    manifest = File.join(@repo_root, "ansible/.collections/ansible_collections/community/routeros/MANIFEST.json")
    return if File.file?(manifest)

    run_command("ansible-galaxy", "collection", "install", "--force", "-p", File.join(@repo_root, "ansible/.collections"), "-r", File.join(@repo_root, "ansible/requirements.yml"))
  end

  def run_command(*arguments)
    raise "Command failed: #{arguments.first}" unless @command_runner.call(*arguments)
  end
end

if __FILE__ == $PROGRAM_NAME
  options = {host: nil, migrate: false, legacy_roots: []}
  arguments = ARGV.dup
  while (argument = arguments.shift)
    case argument
    when "--host"
      options[:host] = arguments.shift or abort "--host requires HOSTNAME"
    when "--migrate"
      options[:migrate] = true
    when "--legacy-root"
      options[:legacy_roots] << (arguments.shift or abort "--legacy-root requires PATH")
    else
      abort "Unknown argument: #{argument}"
    end
  end
  root = BootstrapLocal.new(repo_root: File.expand_path("..", __dir__)).run(**options)
  puts "Local private environment: #{root}"
end
