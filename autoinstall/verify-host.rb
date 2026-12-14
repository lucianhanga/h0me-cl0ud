#!/usr/bin/env ruby

require "yaml"
require "open3"
require_relative "../script/local_environment"

if ARGV.delete("--help")
  puts "Usage: #{$PROGRAM_NAME} [HOSTNAME] [--reset-host-key]"
  puts "Validate a provisioned host using autoinstall/address-ledger.yml."
  exit 0
end

reset_host_key = ARGV.delete("--reset-host-key")
hostname = ARGV.shift || "mgmt-01"
abort "usage: #{$PROGRAM_NAME} [HOSTNAME] [--reset-host-key]" unless ARGV.empty?

ledger_path = File.join(__dir__, "address-ledger.yml")
ledger = YAML.safe_load(File.read(ledger_path))
host = ledger.dig("hosts", hostname)
abort "address ledger has no entry for #{hostname}" unless host.is_a?(Hash)

address = host["address"].to_s
network_prefix = ledger.dig("network", "cidr").to_s.split("/").last
gateway = ledger.dig("network", "gateway").to_s
dns_servers = ledger.dig("network", "dns_servers") || []
abort "address ledger has no address for #{hostname}" if address.empty?
abort "address ledger has no network prefix" if network_prefix.empty?
abort "address ledger has no default gateway" if gateway.empty?
abort "address ledger has no DNS servers" if dns_servers.empty?

local = LocalEnvironment.from_env_file(File.join(__dir__, "../ansible/.env"))
local.apply!
key_path = File.expand_path(ENV.fetch("H0ME_CLOUD_SSH_PRIVATE_KEY", "~/.ssh/h0me_cloud_admin"))
abort "SSH private key not found: #{key_path}" unless File.file?(key_path)

if reset_host_key
  system("ssh-keygen", "-R", address, out: File::NULL, err: File::NULL) || abort("could not remove cached host key for #{address}")
  puts "INFO: removed cached host key for #{address}"
end

def run_remote(address, key_path, command)
  Open3.capture3(
    "ssh", "-i", key_path,
    "-o", "BatchMode=yes",
    "-o", "IdentitiesOnly=yes",
    "-o", "StrictHostKeyChecking=accept-new",
    "-o", "ConnectTimeout=10",
    "cloudadmin@#{address}", command
  )
end

_stdout, stderr, status = run_remote(address, key_path, "true")
unless status.success?
  warn "SSH preflight failed for #{hostname} (#{address})."
  warn stderr
  warn "If this host was just reinstalled, rerun with --reset-host-key."
  exit 1
end

wifi_stdout, wifi_stderr, wifi_status = run_remote(
  address, key_path,
  'for path in /sys/class/net/*; do if [ -d "$path/wireless" ] || [ -e "$path/phy80211" ]; then printf "%s\\n" "${path##*/}"; fi; done'
)
wifi_interfaces = wifi_stdout.lines.map(&:strip).reject(&:empty?)
unless wifi_status.success? && wifi_interfaces.length == 1 && wifi_interfaces.first.match?(/\A[a-zA-Z0-9_.-]+\z/)
  warn "Expected exactly one Wi-Fi interface on #{hostname}; found: #{wifi_interfaces.join(", ").then { |list| list.empty? ? "none" : list }}"
  warn wifi_stderr
  exit 1
end
wifi_interface = wifi_interfaces.first
puts "INFO: detected Wi-Fi interface #{wifi_interface}"

@failures = 0

def check(name, address, key_path, command)
  stdout, stderr, status = run_remote(address, key_path, command)
  passed = status.success? && yield(stdout)
  puts "#{passed ? "PASS" : "FAIL"}: #{name}"
  unless passed
    @failures += 1
    detail = [stdout, stderr].map(&:strip).reject(&:empty?).join("\n")
    puts "  #{detail}" unless detail.empty?
  end
end

check("hostname is #{hostname}", address, key_path, "hostname") { |out| out.strip == hostname }
check("current user is cloudadmin", address, key_path, "id -un") { |out| out.strip == "cloudadmin" }
check("passwordless sudo works", address, key_path, "sudo -n whoami") { |out| out.strip == "root" }
check("static address is #{address}/#{network_prefix} on #{wifi_interface}", address, key_path, "ip -br addr show dev #{wifi_interface}") do |out|
  out.include?("#{address}/#{network_prefix}")
end
check("default route uses #{gateway}", address, key_path, "ip route show default") do |out|
  out.include?("default via #{gateway}")
end
check("DNS uses ledger servers", address, key_path, "resolvectl status") do |out|
  dns_servers.all? { |server| out.include?(server) }
end
check("SSH service is active", address, key_path, "systemctl is-active ssh") { |out| out.strip == "active" }
check("networkd is active", address, key_path, "systemctl is-active systemd-networkd") { |out| out.strip == "active" }
check("WPA service is active", address, key_path, "systemctl is-active netplan-wpa-#{wifi_interface}") { |out| out.strip == "active" }
check("chrony is active", address, key_path, "systemctl is-active chrony") { |out| out.strip == "active" }
check("SSH hardening drop-in exists", address, key_path, "test -f /etc/ssh/sshd_config.d/00-h0me-cl0ud.conf") { |_out| true }
check("SSH public-key authentication is enabled", address, key_path, "sudo -n sshd -T") do |out|
  out.match?(/^pubkeyauthentication yes$/) && out.match?(/^passwordauthentication no$/)
end
check("cloud-init succeeded or is disabled after installation", address, key_path, "systemctl show cloud-init -p Result -p ActiveState; cloud-init status --long") do |out|
  out.include?("Result=success") && (out.include?("ActiveState=active") || out.include?("boot_status_code: disabled-by-marker-file"))
end

required_packages = %w[
  wpasupplicant iw python3 sudo curl git jq vim htop chrony ca-certificates
  ethtool smartmontools openssh-server
]
check("required packages are installed", address, key_path, "dpkg-query -W -f='${Package} ${Status}\\n'") do |out|
  installed = out.lines.map do |line|
    fields = line.split
    fields[0] if fields[1..] == ["install", "ok", "installed"]
  end.compact
  (required_packages - installed).empty?
end

stdout, stderr, status = run_remote(address, key_path, "systemctl is-system-running")
puts "INFO: system state: #{[stdout, stderr].map(&:strip).reject(&:empty?).join(" ")} (exit #{status.exitstatus})"

if @failures.zero?
  puts "All host verification checks passed for #{hostname} (#{address})."
else
  warn "#{@failures} host verification check(s) failed for #{hostname} (#{address})."
  exit 1
end
