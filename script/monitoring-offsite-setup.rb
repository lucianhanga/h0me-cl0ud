#!/usr/bin/env ruby
require "digest"
require "fileutils"
require "io/console"
require "open3"
require "tempfile"
require "time"
require "uri"
require "yaml"
require "rbconfig"
require_relative "local_environment"

ROOT = File.expand_path("..", __dir__)
AGE_VERSION = "v1.4.0"
AGE_RELEASES = {
  ["arm64", "darwin"] => ["4df1e454ac5385da12332df159e74c1c834cd59aac80dc084d0dcac3a9ce4876", "darwin/arm64"],
  ["x86_64", "linux"] => ["63d2f666efd5456eff86c956449ecb322f2b6eb6c5a5af4714ebb318650867cd", "linux/amd64"]
}.freeze
CONTAINER_URL = "https://h0mecl0ud.blob.core.windows.net/h0me-cl0ud-backups"

def run!(*arguments)
  system(*arguments) || abort("Command failed: #{arguments.first}")
end

def architecture
  case RbConfig::CONFIG["host_cpu"]
  when "arm64", "aarch64" then "arm64"
  when "x86_64", "amd64" then "x86_64"
  else abort("Unsupported age architecture")
  end
end

def operating_system
  RbConfig::CONFIG["host_os"].include?("darwin") ? "darwin" : "linux"
end

def install_age
  checksum, platform = AGE_RELEASES.fetch([architecture, operating_system])
  destination = File.expand_path("~/.local/share/h0me-cl0ud/age-#{AGE_VERSION}")
  age = File.join(destination, "age")
  keygen = File.join(destination, "age-keygen")
  version = IO.popen([age, "--version"], err: File::NULL, &:read) if File.executable?(age)
  return destination if version&.strip == AGE_VERSION && File.executable?(keygen)

  Dir.mktmpdir do |temporary|
    archive = File.join(temporary, "age.tar.gz")
    run!("curl", "-fsSL", "https://dl.filippo.io/age/#{AGE_VERSION}?for=#{platform}", "-o", archive)
    actual = Digest::SHA256.file(archive).hexdigest
    abort("age archive checksum mismatch") unless actual == checksum
    run!("tar", "-xzf", archive, "-C", temporary)
    FileUtils.mkdir_p(destination, mode: 0o700)
    %w[age age-keygen].each do |binary|
      FileUtils.install(File.join(temporary, "age", binary), File.join(destination, binary), mode: 0o755)
    end
  end
  destination
end

def write_recipient(path, content)
  abort("The derived age recipient is empty") if content.to_s.strip.empty?
  FileUtils.mkdir_p(File.dirname(path), mode: 0o700)
  File.open(path, File::WRONLY | File::CREAT | File::TRUNC, 0o644) { |file| file.write(content) }
end


def configure_identity(toolchain)
  local = LocalEnvironment.from_env_file(File.join(ROOT, "ansible/.env"))
  identity = File.expand_path(ENV.fetch("H0ME_CLOUD_BACKUP_AGE_IDENTITY", local.monitoring_identity))
  recipient = File.expand_path(ENV.fetch("H0ME_CLOUD_BACKUP_AGE_RECIPIENT", local.monitoring_recipient))
  FileUtils.mkdir_p(File.dirname(identity), mode: 0o700)
  unless File.exist?(identity)
    old_umask = File.umask(0o077)
    begin
      output, status = Open3.capture2e(File.join(toolchain, "age-keygen"), "-o", identity)
      abort("Could not generate the age identity") unless status.success?
      generated = output[/^Public key:\s*(\S+)/, 1]
      write_recipient(recipient, "#{generated}\n") if generated
    ensure
      File.umask(old_umask)
    end
  end
  FileUtils.chmod(0o600, identity)
  unless File.exist?(recipient)
    generated, status = Open3.capture2e(File.join(toolchain, "age-keygen"), "-y", identity)
    abort("Could not derive the age recipient") unless status.success?
    write_recipient(recipient, generated)
  end
  recipient_text = File.read(recipient).strip
  abort("The age recipient must be post-quantum") unless recipient_text.start_with?("age1pq1")
  [identity, recipient, recipient_text]
end

def parse_sas(value)
  value = value.strip
  if value.start_with?("https://")
    uri = URI.parse(value)
    expected = URI.parse(CONTAINER_URL)
    abort("The SAS URL does not match the approved container") unless uri.scheme == expected.scheme && uri.host == expected.host && uri.path == expected.path && uri.userinfo.nil?
    value = uri.query.to_s
  end
  value = value.delete_prefix("?")
  parameters = URI.decode_www_form(value).to_h
  abort("Invalid container SAS") unless parameters["sr"] == "c" && parameters["spr"] == "https" && !parameters["sig"].to_s.empty?
  expiry = Time.iso8601(parameters["se"]) rescue nil
  abort("The SAS has no valid expiry") unless expiry && expiry > Time.now
  value
rescue URI::InvalidURIError, ArgumentError
  abort("Invalid Azure SAS input")
end

if __FILE__ == $PROGRAM_NAME
  hostname = ARGV.shift
  key_path = ARGV.shift
  configure_only = ARGV.shift == "--configure-only"
  abort("usage: monitoring-offsite-setup.rb HOST PRIVATE_KEY [--configure-only]") unless hostname && key_path && ARGV.empty?
  inventory = YAML.safe_load(File.read(File.join(ROOT, "ansible/inventory/hosts.yml")), aliases: true)
  address = inventory.dig("all", "children", "management", "hosts", hostname, "ansible_host")
  abort("Unknown management host") unless address

  toolchain = install_age
  identity, recipient_path, recipient = configure_identity(toolchain)
  print "Paste the Azure container URL or SAS token: "
  sas = parse_sas(STDIN.noecho(&:gets).to_s)
  puts

  ssh = ["ssh", "-i", key_path, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "cloudadmin@#{address}"]
  run!(*ssh, "sudo install -d -m 0700 /etc/h0me-cl0ud/monitoring-backup")
  {
    "/etc/h0me-cl0ud/monitoring-backup/backup-recipient" => [recipient, "0644"],
    "/etc/h0me-cl0ud/monitoring-backup/azure-backup.sas" => [sas, "0600"]
  }.each do |path, (content, mode)|
    status = nil
    Open3.popen2e(*ssh, "sudo tee #{path} >/dev/null && sudo chmod #{mode} #{path}") do |input, output, wait|
      input.write("#{content}\n")
      input.close
      output.read
      status = wait.value
    end
    abort("Could not configure #{path}") unless status.success?
  end
  if configure_only
    run!(*ssh, "sudo systemctl disable --now h0me-monitoring-offsite.timer")
    puts "Offsite credentials configured on #{hostname}; uploads remain disabled for disaster recovery."
  else
    run!(*ssh, "sudo systemctl enable h0me-monitoring-offsite.timer && sudo systemctl start h0me-monitoring-offsite.service")
    puts "Offsite backup configured on #{hostname}."
  end
  puts "Private decryption identity: #{identity}"
  puts "Public recipient: #{recipient_path}"
end
