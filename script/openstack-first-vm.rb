#!/usr/bin/env ruby
require "fileutils"
require "json"
require "open3"
require "shellwords"
require "yaml"

CONFIG_DIR = File.expand_path(ENV.fetch("H0ME_OPENSTACK_CONFIG_DIR", File.join(File.expand_path(ENV.fetch("H0ME_CLOUD_PRIVATE_ROOT", "~/private/h0me-cl0ud")), "openstack")))
CLOUDS = File.join(CONFIG_DIR, "clouds.yaml")
SSH_KEY = File.expand_path(ENV.fetch("H0ME_CLOUD_SSH_PRIVATE_KEY", "~/.ssh/h0me_cloud_admin"))
VM_KEY = File.expand_path(ENV.fetch("H0ME_OPENSTACK_VM_KEY", "~/private/h0me-cl0ud/credentials/h0me-openstack-vm"))
KNOWN_HOSTS = File.expand_path(ENV.fetch("H0ME_OPENSTACK_VM_KNOWN_HOSTS", "~/private/h0me-cl0ud/known-hosts/openstack-vms"))
SERVER_NAME = "h0me-test-01"
RETRY_DELAY = ENV.fetch("H0ME_OPENSTACK_RETRY_DELAY", "2").to_f
SSH_OPTIONS = ["-i", SSH_KEY, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes"].freeze

abort "Administrative CLI configuration is missing: #{CLOUDS}" unless File.file?(CLOUDS)
abort "SSH private key not found: #{SSH_KEY}" unless File.file?(SSH_KEY)
abort "VM private key not found: #{VM_KEY}" unless File.file?(VM_KEY)
cloud = YAML.safe_load(File.read(CLOUDS), aliases: false).dig("clouds", "kolla-admin")
abort "kolla-admin credentials are missing" unless cloud.is_a?(Hash) && cloud.dig("auth", "password")
auth = cloud.fetch("auth")
EXPORTS = {
  "OS_AUTH_URL" => auth["auth_url"],
  "OS_USERNAME" => auth["username"],
  "OS_PASSWORD" => auth["password"],
  "OS_PROJECT_NAME" => auth["project_name"],
  "OS_USER_DOMAIN_NAME" => auth["user_domain_name"],
  "OS_PROJECT_DOMAIN_NAME" => auth["project_domain_name"],
  "OS_IDENTITY_API_VERSION" => "3"
}.map { |key, value| "export #{key}=#{Shellwords.escape(value.to_s)}" }.join("\n")

def remote_json(script, failure, allow_missing: false)
  stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@192.168.1.208",
    "sudo docker exec -i kolla_toolbox sh -s", stdin_data: "#{EXPORTS}\n#{script}\n")
  return nil if allow_missing && !status.success?
  abort failure unless status.success?
  begin
    JSON.parse(stdout)
  rescue JSON::ParserError
    abort failure
  end
end

def remote_raw(script, failure)
  stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@192.168.1.208",
    "sudo docker exec -i kolla_toolbox sh -s", stdin_data: "#{EXPORTS}\n#{script}\n")
  abort failure unless status.success?
  stdout
end

def server
  remote_json("openstack server show #{SERVER_NAME} -f json", "Nova server query failed", allow_missing: true)
end

def wait_for_server
  current = server
  90.times do
    return current if current && current["status"] == "ACTIVE"
    abort "Nova server entered ERROR state" if current && current["status"] == "ERROR"
    sleep RETRY_DELAY
    current = server
  end
  abort "Nova server did not become ACTIVE"
end

def port_for_server
  ports = remote_json("openstack port list --server #{SERVER_NAME} -f json", "Neutron server-port query failed")
  abort "VM port is missing" unless ports.length == 1
  ports.first.fetch("ID")
end

def floating_ip_for_port(port)
  floating = remote_json("openstack floating ip list --port #{port} -f json", "Floating-IP query failed")
  abort "More than one floating IP is associated with the VM" if floating.length > 1
  floating.first && floating.first["Floating IP Address"]
end

def locate_vm
  current = wait_for_server
  abort "VM is not scheduled on cmp-01" unless current["OS-EXT-SRV-ATTR:host"] == "cmp-01"
  port = port_for_server
  floating = floating_ip_for_port(port)
  [current, port, floating]
end

def vm_ssh(floating, command, retries: 1)
  FileUtils.mkdir_p(File.dirname(KNOWN_HOSTS), mode: 0o700)
  FileUtils.touch(KNOWN_HOSTS) unless File.file?(KNOWN_HOSTS)
  FileUtils.chmod(0o600, KNOWN_HOSTS)
  proxy = "ssh -i #{SSH_KEY} -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -W %h:%p cloudadmin@192.168.1.208"
  arguments = ["ssh", "-o", "ProxyCommand=#{proxy}", "-i", VM_KEY, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
    "-o", "StrictHostKeyChecking=accept-new", "-o", "UserKnownHostsFile=#{KNOWN_HOSTS}", "-o", "ConnectTimeout=5",
    "cirros@#{floating}", command]
  retries.times do |attempt|
    stdout, _stderr, status = Open3.capture3(*arguments)
    return stdout if status.success?
    sleep RETRY_DELAY if attempt + 1 < retries
  end
  abort "VM SSH command failed"
end

def check_vm
  current, _port, floating = locate_vm
  abort "Floating IP is missing" unless floating
  console = remote_raw("openstack console log show #{SERVER_NAME}", "Nova console-log query failed")
  abort "CirrOS console boot evidence is missing" unless console.downcase.include?("cirros")
  hostname = vm_ssh(floating, "hostname", retries: 45).strip
  abort "Unexpected VM hostname" unless hostname == SERVER_NAME
  addresses = vm_ssh(floating, "ip -4 -o addr show")
  abort "DHCP tenant address is missing" unless addresses.include?("192.168.200.")
  route = vm_ssh(floating, "ip route show default")
  abort "Tenant default route is incorrect" unless route.include?("192.168.200.1")
  metadata = vm_ssh(floating, "curl -fsS --max-time 10 http://169.254.169.254/latest/meta-data/instance-id").strip
  metadata_id = current["OS-EXT-SRV-ATTR:instance_name"].to_s.sub(/\Ainstance-/, "i-")
  abort "Metadata instance identity is incorrect" unless metadata == metadata_id
  dns = vm_ssh(floating, "nslookup example.com 192.168.1.1")
  abort "External DNS failed" unless dns.match?(/\d+\.\d+\.\d+\.\d+/)
  https = vm_ssh(floating, "curl --cacert /etc/ssl/certs/ca-certificates.crt -fsSI --max-time 15 https://example.com")
  abort "External HTTPS failed" unless https.include?("200")
  puts "PASS: ACTIVE VM on cmp-01 with one floating IP"
  puts "PASS: Console, DHCP, metadata, SSH, DNS, and HTTPS"
end

action = ARGV.shift || "apply"
abort "usage: openstack-first-vm.rb apply|check|reboot|recover" unless ARGV.empty? && %w[apply check reboot recover].include?(action)

case action
when "apply"
  current = server
  unless current
    puts "CREATE: #{SERVER_NAME}"
    remote_json("openstack server create --image h0me-cirros-0.6.3 --flavor h0me-small --network h0me-tenant --key-name h0me-admin --security-group h0me-vm-access --wait #{SERVER_NAME} -f json", "Nova server creation failed")
  end
  current, port, floating = locate_vm
  unless floating
    puts "CREATE: floating IP"
    remote_json("openstack floating ip create --port #{port} h0me-external -f json", "Floating-IP creation failed")
  end
  check_vm
when "check"
  check_vm
when "reboot"
  _current, _port, floating = locate_vm
  abort "Floating IP is missing" unless floating
  vm_ssh(floating, "cat /proc/uptime")
  remote_raw("openstack server reboot --soft --wait #{SERVER_NAME}", "Soft VM reboot failed")
  check_vm
  vm_ssh(floating, "cat /proc/uptime")
  puts "PASS: Soft VM reboot and restored accessibility"
when "recover"
  _stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@192.168.1.202", "sudo docker restart nova_compute")
  abort "Nova compute container restart failed" unless status.success?
  recovered = false
  30.times do
    services = remote_json("openstack compute service list -f json", "Nova service query failed")
    compute = services.find { |entry| entry["Binary"] == "nova-compute" && entry["Host"] == "cmp-01" }
    if compute && compute["Status"] == "enabled" && compute["State"] == "up"
      recovered = true
      break
    end
    sleep RETRY_DELAY
  end
  abort "Nova compute did not recover" unless recovered
  check_vm
  puts "PASS: Nova compute recovery with VM accessible"
end
