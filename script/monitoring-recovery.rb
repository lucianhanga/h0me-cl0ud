#!/usr/bin/env ruby
require "fileutils"
require "open3"
require "securerandom"
require "tempfile"
require "yaml"
require_relative "monitoring-offsite-setup"
require_relative "local_environment"


def run_checked(*arguments, **options)
  system(*arguments, **options) || abort("Recovery command failed: #{arguments.first}")
end

hostname = ARGV.shift
key_path = ARGV.shift
mode = ARGV.shift
approve = ["--approve", "--disaster-recovery"].include?(mode)
disaster_recovery = mode == "--disaster-recovery"
abort("usage: monitoring-recovery.rb HOST PRIVATE_KEY [--approve|--disaster-recovery]") unless hostname && key_path && ARGV.empty?
inventory = YAML.safe_load(File.read(File.join(ROOT, "ansible/inventory/hosts.yml")), aliases: true)
address = inventory.dig("all", "children", "management", "hosts", hostname, "ansible_host")
abort("Unknown management host") unless address

toolchain = install_age
local = LocalEnvironment.from_env_file(File.join(ROOT, "ansible/.env"))
identity = File.expand_path(ENV.fetch("H0ME_CLOUD_BACKUP_AGE_IDENTITY", local.monitoring_identity))
abort("No offline age identity; run h0me-host offsite-setup first") unless File.file?(identity)
ssh = ["ssh", "-i", key_path, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "cloudadmin@#{address}"]

if approve && !disaster_recovery
  run_checked(*ssh, "sudo systemctl start h0me-monitoring-backup.service && sudo systemctl start h0me-monitoring-offsite.service")
end

old_umask = File.umask(0o077)
begin
  Dir.mktmpdir("h0me-recovery-") do |temporary|
    encrypted = File.join(temporary, "latest.tar.gz.age")
    archive = File.join(temporary, "latest.tar.gz")
    run_checked(*ssh, "sudo /usr/local/sbin/h0me-monitoring-offsite --download-latest", out: encrypted)
    run_checked(
      { "AGE_PQC_REQUIRED" => "YES" },
      File.join(toolchain, "age"), "--decrypt", "-i", identity, "-o", archive, encrypted
    )
    remote_directory = IO.popen(ssh + ["mktemp -d /tmp/h0me-recovery-XXXXXX"], &:read).strip
    abort("Could not create the remote recovery directory") unless remote_directory.match?(%r{\A/tmp/h0me-recovery-[A-Za-z0-9]+\z})
    remote_archive = "#{remote_directory}/recovery.tar.gz"
    begin
      status = nil
      Open3.popen2e(*ssh, "umask 077 && cat > #{remote_archive}") do |input, output, wait|
        File.open(archive, "rb") { |source| IO.copy_stream(source, input) }
        input.close
        output.read
        status = wait.value
      end
      abort("Could not transfer the recovery archive") unless status.success?
      command = approve ? "--apply" : "--isolated"
      approval = approve ? "env H0ME_RECOVERY_APPROVE=YES " : ""
      run_checked(*ssh, "sudo #{approval}/usr/local/sbin/h0me-monitoring-restore --archive #{remote_archive} #{command}")
    ensure
      system(*ssh, "sudo rm -rf -- #{remote_directory}")
    end
  end
ensure
  File.umask(old_umask)
end

if disaster_recovery
  puts "Disaster recovery completed on #{hostname}; re-enable offsite uploads after verification."
elsif approve
  puts "Controlled recovery completed on #{hostname}."
else
  puts "Isolated recovery test passed on #{hostname}."
end
