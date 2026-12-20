#!/usr/bin/env ruby
require "json"
require "open3"
require "shellwords"
require "uri"
require "yaml"

CONFIG_DIR = File.expand_path(ENV.fetch("H0ME_OPENSTACK_CONFIG_DIR", File.join(File.expand_path(ENV.fetch("H0ME_CLOUD_PRIVATE_ROOT", "~/private/h0me-cl0ud")), "openstack")))
CLOUDS = File.join(CONFIG_DIR, "clouds.yaml")
KEY_PATH = File.expand_path(ENV.fetch("H0ME_CLOUD_SSH_PRIVATE_KEY", "~/.ssh/h0me_cloud_admin"))
TARGET = ENV.fetch("H0ME_OPENSTACK_TARGET", "mgmt-01")
INVENTORY = YAML.safe_load(File.read(File.expand_path("../ansible/inventory/hosts.yml", __dir__)), aliases: true)
MANAGEMENT_HOSTS = INVENTORY.dig("all", "children", "management", "hosts")
COMPUTE_HOSTS = INVENTORY.dig("all", "children", "compute", "hosts")
CURRENT_HOSTS = INVENTORY.dig("all", "children", "current", "hosts").keys
CURRENT_COMPUTE_HOSTS = COMPUTE_HOSTS.keys & CURRENT_HOSTS
abort "Unknown or planned management host: #{TARGET}" unless CURRENT_HOSTS.include?(TARGET) && MANAGEMENT_HOSTS.key?(TARGET)
TARGET_ADDRESS = MANAGEMENT_HOSTS.dig(TARGET, "ansible_host")
HOST_VARS = YAML.safe_load(File.read(File.expand_path("../ansible/inventory/host_vars/#{TARGET}.yml", __dir__)), aliases: true)
MANAGEMENT_ADDRESS = HOST_VARS.fetch("wired_management_address").split("/", 2).first
SSH_HOST = "cloudadmin@#{TARGET_ADDRESS}"
SSH_OPTIONS = ["-i", KEY_PATH, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes"].freeze

abort "Administrative CLI configuration is missing: #{CLOUDS}" unless File.file?(CLOUDS)
abort "SSH private key not found: #{KEY_PATH}" unless File.file?(KEY_PATH)
cloud = YAML.safe_load(File.read(CLOUDS), aliases: false).dig("clouds", "kolla-admin")
abort "kolla-admin credentials are missing" unless cloud.is_a?(Hash) && cloud.dig("auth", "password")
horizon_address = URI.parse(cloud.dig("auth", "auth_url")).host

exports = {
  "OS_AUTH_URL" => cloud.dig("auth", "auth_url"),
  "OS_USERNAME" => cloud.dig("auth", "username"),
  "OS_PASSWORD" => cloud.dig("auth", "password"),
  "OS_PROJECT_NAME" => cloud.dig("auth", "project_name"),
  "OS_USER_DOMAIN_NAME" => cloud.dig("auth", "user_domain_name"),
  "OS_PROJECT_DOMAIN_NAME" => cloud.dig("auth", "project_domain_name"),
  "OS_IDENTITY_API_VERSION" => "3"
}.map { |key, value| "export #{key}=#{Shellwords.escape(value.to_s)}" }.join("\n")

def remote_json(exports, script, failure)
  stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, SSH_HOST,
    "sudo docker exec -i kolla_toolbox sh -s", stdin_data: "#{exports}\n#{script}\n")
  abort failure unless status.success?
  begin
    JSON.parse(stdout)
  rescue JSON::ParserError
    abort failure
  end
end

def remote_openstack(exports, arguments)
  operation = arguments.split.first(2).join(" ")
  remote_json(exports, "openstack #{arguments}", "OpenStack API check failed: #{operation}")
end

token = remote_openstack(exports, "token issue -f json")
catalog = remote_openstack(exports, "catalog list -f json")
services = catalog.map { |entry| entry["Name"] }
required_services = %w[keystone glance nova neutron placement]
abort "OpenStack service catalog is incomplete" unless (required_services - services).empty? && token["id"].to_s != ""
puts "PASS: Keystone token and service catalog"

nova = remote_openstack(exports, "compute service list -f json")
binaries = nova.map { |entry| entry["Binary"] }
abort "Nova control services are incomplete" unless %w[nova-scheduler nova-conductor].all? { |name| binaries.include?(name) }
nova_compute_hosts = nova.select { |entry| entry["Binary"] == "nova-compute" }.map { |entry| entry["Host"] }
abort "An unreviewed compute host is enrolled" unless (nova_compute_hosts - CURRENT_COMPUTE_HOSTS).empty?
abort "Nova control services are not healthy" unless nova.all? { |entry| entry["Status"] == "enabled" && entry["State"] == "up" }
puts "PASS: Nova control services and reviewed compute enrollment"

agents = remote_openstack(exports, "network agent list -f json")
abort "No live OVN agent is present" unless agents.any? { |entry| entry["Agent Type"].to_s.include?("OVN") && (entry["Alive"] == true || entry["Alive"].to_s.include?(":-)")) }
puts "PASS: Neutron OVN agents"

ovn_databases = [
  ["ovn_nb_db", "ovn-nbctl", "ovnnb_db.sock", 6641],
  ["ovn_sb_db", "ovn-sbctl", "ovnsb_db.sock", 6642]
]
ovn_databases.each do |container, client, socket, port|
  command = "sudo docker exec #{container} #{client} --db unix:/var/run/ovn/#{socket} get-connection"
  stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, SSH_HOST, command)
  expected = "ptcp:#{port}:#{MANAGEMENT_ADDRESS}"
  abort "OVN database listener is not management-only" unless status.success? && stdout.include?(expected) && !stdout.include?("0.0.0.0")
end
puts "PASS: Management-only OVN listeners"

images = remote_openstack(exports, "image list -f json")
abort "Glance returned an invalid image list" unless images.is_a?(Array)
placement_catalog = remote_openstack(exports, "catalog show placement -f json")
placement_url = placement_catalog.fetch("endpoints", []).find { |endpoint| endpoint["interface"] == "internal" }&.fetch("url", nil)
abort "Placement internal endpoint is missing" unless placement_url
placement_script = <<~SH
  export PLACEMENT_TOKEN=#{Shellwords.escape(token.fetch("id"))}
  export PLACEMENT_URL=#{Shellwords.escape(placement_url)}
  curl --noproxy '*' -fsS -H "X-Auth-Token: ${PLACEMENT_TOKEN}" -H 'OpenStack-API-Version: placement 1.0' "${PLACEMENT_URL}/resource_providers"
SH
providers = remote_json(exports, placement_script, "Placement API check failed")
abort "Placement returned an invalid resource-provider list" unless providers["resource_providers"].is_a?(Array)
puts "PASS: Glance and Placement APIs"

stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, SSH_HOST,
  "curl --noproxy '*' -fsS -o /dev/null -w '%{http_code}' http://#{horizon_address}/")
abort "Horizon HTTP check failed" unless status.success? && %w[200 302 303].include?(stdout.strip)
puts "PASS: Horizon HTTP"
