#!/usr/bin/env ruby

require "yaml"
require "ipaddr"

def abort_with(message)
  warn "ERROR: #{message}"
  exit 1
end

def parse_yaml(text, source)
  YAML.safe_load(text)
rescue Psych::Exception => error
  location = error.respond_to?(:line) && error.line ? " at line #{error.line}, column #{error.column}" : ""
  abort_with("invalid YAML in #{source}#{location} (#{error.class})")
end

def load_yaml(path)
  abort_with("missing file: #{path}") unless File.file?(path)
  parse_yaml(File.read(path), path)
end

def value_at(hash, *keys)
  keys.reduce(hash) do |value, key|
    break nil unless value.is_a?(Hash)
    value[key]
  end
end

abort_with("usage: #{$PROGRAM_NAME} HOST_DIRECTORY") unless ARGV.length == 1

host_directory = ARGV[0]
hostname = File.basename(host_directory)
user_data_path = File.join(host_directory, "user-data")
meta_data_path = File.join(host_directory, "meta-data")
ledger_path = File.join(__dir__, "address-ledger.yml")

[user_data_path, meta_data_path].each do |path|
  abort_with("missing file: #{path}") unless File.file?(path)
  placeholders = File.read(path).scan(/REPLACE_WITH_[A-Z][A-Z0-9_]*/).uniq
  placeholders.delete("REPLACE_WITH_WIFI_INTERFACE") if path == user_data_path
  abort_with("#{path}: unresolved placeholder #{placeholders.first}") unless placeholders.empty?
end

user_data_text = File.read(user_data_path)
abort_with("#{user_data_path}: first line must be #cloud-config") unless user_data_text.lines.first&.chomp == "#cloud-config"

user_data = load_yaml(user_data_path)
meta_data = load_yaml(meta_data_path)
ledger = load_yaml(ledger_path)

hosts = value_at(ledger, "hosts")
abort_with("address ledger has no hosts") unless hosts.is_a?(Hash) && !hosts.empty?
host = hosts[hostname]
abort_with("address ledger has no entry for #{hostname}") unless host.is_a?(Hash)

network = IPAddr.new(value_at(ledger, "network", "cidr").to_s)
ledger_addresses = hosts.values.map { |entry| value_at(entry, "address").to_s }
abort_with("address ledger contains duplicate addresses") unless ledger_addresses.uniq.length == ledger_addresses.length
ledger_addresses.each do |address|
  abort_with("address ledger address is outside the configured network: #{address}") unless network.include?(IPAddr.new(address))
end

expected_address = host["address"].to_s
expected_cidr = "#{expected_address}/#{network.prefix}"
wifi_interface = "REPLACE_WITH_WIFI_INTERFACE"

abort_with("meta-data local-hostname must be #{hostname}") unless value_at(meta_data, "local-hostname") == hostname
abort_with("meta-data instance-id does not match the address ledger") unless value_at(meta_data, "instance-id") == host["instance_id"]

autoinstall = value_at(user_data, "autoinstall")
abort_with("user-data has no autoinstall mapping") unless autoinstall.is_a?(Hash)
abort_with("user-data autoinstall version must be 1") unless autoinstall["version"] == 1

early_commands = autoinstall["early-commands"]
abort_with("user-data has no early-commands") unless early_commands.is_a?(Array)
detector = early_commands.find do |command|
  command.is_a?(String) && command.include?("/sys/class/net") && command.include?("/autoinstall.yaml") && command.include?("WIFI_INTERFACE")
end
placeholder_guard = early_commands.find do |command|
  command.is_a?(String) && command.include?("grep -q")
end
abort_with("early-commands must render the detected Wi-Fi interface") unless detector
abort_with("early-commands must include a placeholder guard") unless placeholder_guard
abort_with("Wi-Fi detection must run before the placeholder guard") unless early_commands.index(detector) < early_commands.index(placeholder_guard)
guard_pattern = placeholder_guard && placeholder_guard.match(/grep -q '([^']+)'/)&.[](1)
if guard_pattern && Regexp.new(guard_pattern).match?(placeholder_guard)
  abort_with("user-data placeholder guard matches its own configuration")
end
unless early_commands.is_a?(Array) && early_commands.any? { |command| command.to_s.strip == "apt-get install --yes wpasupplicant" }
  abort_with("early-commands must install wpasupplicant before Netplan starts")
end
unless early_commands.any? { |command| command.to_s.include?("NetlinkDumpInterrupted") }
  abort_with("early-commands must handle Probert NetlinkDumpInterrupted")
end
unless early_commands.join("\n").include?("/tmp/probert-restart-complete")
  abort_with("early-commands must include a guarded Subiquity restart (probert-restart-complete)")
end
unless early_commands.any? { |command| command.to_s.include?("controllers/mirror.py") && command.to_s.include?("has_network") && command.to_s.include?("range(100)") }
  abort_with("early-commands must wait for Subiquity to observe the configured network")
end
unless early_commands.any? { |command| command.to_s.include?("controllers.Network.network_event_receiver.probe_default_routes()") && command.to_s.include?("has_default_route") }
  abort_with("early-commands must refresh Subiquity's default-route state before mirror selection")
end

primary_mirrors = value_at(autoinstall, "apt", "mirror-selection", "primary")
valid_mirror = primary_mirrors.is_a?(Array) && primary_mirrors.any? do |mirror|
  mirror.is_a?(Hash) && mirror["uri"] == "http://archive.ubuntu.com/ubuntu"
end
abort_with("apt mirror-selection must include the Ubuntu archive explicitly") unless valid_mirror

identity = value_at(autoinstall, "identity")
abort_with("user-data identity hostname must be #{hostname}") unless value_at(identity, "hostname") == hostname
password = value_at(identity, "password")
password_match = password.is_a?(String) && password.match(/\A\$6\$(?:rounds=(\d+)\$)?[a-zA-Z0-9.\/]{1,16}\$[a-zA-Z0-9.\/]{86}\z/)
valid_rounds = password_match && (!password_match[1] || (1000..999999999).cover?(Integer(password_match[1])))
unless valid_rounds
  abort_with("user-data identity password must be one complete SHA-512-crypt hash")
end

authorized_keys = value_at(autoinstall, "ssh", "authorized-keys")
unless authorized_keys.is_a?(Array) && authorized_keys.any? { |key| key.is_a?(String) && key.match?(/\Assh-[a-z0-9-]+\s+\S+/) }
  abort_with("user-data must contain an SSH authorized key")
end

late_commands = autoinstall["late-commands"]
netplan_command = if late_commands.is_a?(Array)
  late_commands.find { |command| command.is_a?(String) && command.include?("<<'NETPLAN'") }
end
netplan_match = netplan_command&.match(/(^network:\n.*?)^NETPLAN\s*$/m)
abort_with("user-data has no embedded Wi-Fi netplan configuration") unless netplan_match
netplan = parse_yaml(netplan_match[1], "embedded Wi-Fi netplan configuration")
target_network_keys = value_at(netplan, "network")&.keys&.sort
unless target_network_keys == ["renderer", "version", "wifis"]
  abort_with("embedded target network must contain only Wi-Fi configuration")
end
unless value_at(autoinstall, "network", "wifis") == value_at(netplan, "network", "wifis")
  abort_with("installer-phase Wi-Fi must match the embedded target Wi-Fi")
end
installer_network_keys = value_at(autoinstall, "network")&.keys&.sort
unless installer_network_keys == ["renderer", "version", "wifis"]
  abort_with("installer network must contain only Wi-Fi configuration")
end
wifi = value_at(netplan, "network", "wifis", wifi_interface)
abort_with("embedded netplan has no #{wifi_interface} configuration") unless wifi.is_a?(Hash)
abort_with("Wi-Fi interface #{wifi_interface} must be named directly, not matched") if wifi.key?("match")
abort_with("embedded netplan must disable DHCPv4") unless wifi["dhcp4"] == false
abort_with("embedded netplan must disable DHCPv6") unless wifi["dhcp6"] == false
abort_with("embedded netplan addresses must contain #{expected_cidr}") unless wifi["addresses"] == [expected_cidr]

routes = wifi["routes"]
default_routes = routes.is_a?(Array) ? routes.select { |route| route.is_a?(Hash) && route["to"] == "default" } : []
expected_gateway = value_at(ledger, "network", "gateway")
unless default_routes.length == 1 && default_routes.first["via"] == expected_gateway
  abort_with("embedded netplan must have exactly one default route using #{expected_gateway}")
end
expected_dns = value_at(ledger, "network", "dns_servers")
abort_with("embedded netplan DNS servers do not match the address ledger") unless value_at(wifi, "nameservers", "addresses") == expected_dns

access_points = wifi["access-points"]
valid_access_points = access_points.is_a?(Hash) && !access_points.empty? && access_points.all? do |ssid, settings|
  !ssid.to_s.empty? && settings.is_a?(Hash) && !settings["password"].to_s.empty?
end
abort_with("embedded netplan must contain a Wi-Fi SSID and password") unless valid_access_points

puts "Valid #{hostname}: user-data and meta-data match the address ledger (#{expected_cidr})."
