#!/usr/bin/env ruby
require "fileutils"
require "yaml"
require_relative "local_environment"

class BootstrapLocal
  PRIVATE_DIRECTORIES = %w[
    autoinstall/hosts autoinstall/images autoinstall/installer autoinstall/logs
    switch-backups known-hosts certificates recovery hardware-mappings monitoring-backup
  ].freeze

  def initialize(repo_root:, environment: ENV, command_runner: nil)
    @repo_root = File.expand_path(repo_root)
    @environment = environment
    @command_runner = command_runner || ->(*arguments) { system(*arguments) }
    env_file = File.join(@repo_root, "ansible/.env")
    @environment = LocalEnvironment.load_values(env_file).merge(@environment) if File.file?(env_file)
    @local = LocalEnvironment.new(environment: @environment)
  end

  def run(host: nil, migrate: false, legacy_roots: [])
    validate_private_root!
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
  end

  def create_environment
    FileUtils.mkdir_p(@local.private_root, mode: 0o700)
    PRIVATE_DIRECTORIES.each { |path| FileUtils.mkdir_p(File.join(@local.private_root, path), mode: 0o700) }
    FileUtils.chmod(0o700, [@local.private_root] + PRIVATE_DIRECTORIES.map { |path| File.join(@local.private_root, path) })

    env_path = File.join(@repo_root, "ansible/.env")
    FileUtils.cp(File.join(@repo_root, "ansible/.env.example"), env_path) unless File.exist?(env_path)
    env_content = File.read(env_path)
    updated_content = env_content.sub(/^H0ME_CLOUD_SSH_PRIVATE_KEY=\/absolute\/path\/to\/h0me_cloud_admin$/, "H0ME_CLOUD_SSH_PRIVATE_KEY=~/.ssh/h0me_cloud_admin")
    File.write(env_path, updated_content) unless updated_content == env_content
    FileUtils.chmod(0o600, env_path)

    dongles = File.join(@local.private_root, "autoinstall/dongles.yml")
    FileUtils.cp(File.join(@repo_root, "autoinstall/dongles.example.yml"), dongles) unless File.exist?(dongles)
    FileUtils.chmod(0o600, dongles)
  end

  def create_host_templates(hostname)
    hosts = YAML.safe_load(File.read(File.join(@repo_root, "autoinstall/address-ledger.yml"))).fetch("hosts")
    raise ArgumentError, "Unknown autoinstall host: #{hostname}" unless hostname.match?(/\A[a-z0-9-]+\z/) && hosts.key?(hostname)

    destination = File.join(@local.private_root, "autoinstall/hosts", hostname)
    FileUtils.mkdir_p(destination, mode: 0o700)
    %w[user-data meta-data].each do |name|
      target = File.join(destination, name)
      next if File.exist?(target)

      FileUtils.cp(File.join(@repo_root, "autoinstall", name), target)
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
      "autoinstall/hosts" => "autoinstall/hosts"
    }.each do |source_relative, target_relative|
      source = File.join(root, source_relative)
      next unless File.exist?(source)

      target = File.join(@local.private_root, target_relative)
      File.directory?(source) ? migrate_directory(source, target) : migrate_file(source, target)
    end
    remove_empty_directories(File.join(root, "autoinstall/hosts"))
  end

  def migrate_directory(source, target)
    Dir.children(source).each do |entry|
      source_path = File.join(source, entry)
      target_path = File.join(target, entry)
      File.directory?(source_path) ? migrate_directory(source_path, target_path) : migrate_file(source_path, target_path)
    end
  end

  def migrate_file(source, target)
    if source.include?("/autoinstall/hosts/installer/") && [".img", ".iso"].include?(File.extname(source))
      target = File.join(@local.private_root, "autoinstall/images", File.basename(source))
    end
    if File.exist?(target)
      raise "Refusing to overwrite private material: #{target}" unless FileUtils.compare_file(source, target)

      return
    end
    FileUtils.mkdir_p(File.dirname(target), mode: 0o700)
    FileUtils.mv(source, target)
    mode = File.basename(target).match?(/^(?:identity|user-data|meta-data)$/) || target.match?(/\.(?:rsc|backup)$/) ? 0o600 : 0o644
    FileUtils.chmod(mode, target)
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

  def install_dependencies
    python = File.join(@repo_root, "ansible/.venv/bin/python")
    run_command("python3", "-m", "venv", File.join(@repo_root, "ansible/.venv")) unless File.executable?(python)

    requirements = File.join(@repo_root, "ansible/requirements.txt")
    pip = File.join(@repo_root, "ansible/.venv/bin/pip")
    installed = Dir[File.join(@repo_root, "ansible/.venv/lib/python*/site-packages/librouteros/__init__.py")]
    run_command(pip, "install", "-r", requirements) if installed.empty?

    manifest = File.join(@repo_root, "ansible/.collections/ansible_collections/community/routeros/MANIFEST.json")
    return if File.file?(manifest)

    run_command("ansible-galaxy", "collection", "install", "-p", File.join(@repo_root, "ansible/.collections"), "-r", File.join(@repo_root, "ansible/requirements.yml"))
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
