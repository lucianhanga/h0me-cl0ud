#!/usr/bin/env ruby
require "json"
require "open3"
require "shellwords"
require "yaml"

CONFIG_DIR = File.expand_path(ENV.fetch("H0ME_OPENSTACK_CONFIG_DIR", File.join(File.expand_path(ENV.fetch("H0ME_CLOUD_PRIVATE_ROOT", "~/private/h0me-cl0ud")), "openstack")))
CLOUDS = File.join(CONFIG_DIR, "clouds.yaml")
KEY_PATH = File.expand_path(ENV.fetch("H0ME_CLOUD_SSH_PRIVATE_KEY", "~/.ssh/h0me_cloud_admin"))
TARGET = ENV.fetch("H0ME_OPENSTACK_TARGET", "cmp-01")
INVENTORY = YAML.safe_load(File.read(File.expand_path("../ansible/inventory/hosts.yml", __dir__)), aliases: true)
COMPUTE_HOSTS = INVENTORY.dig("all", "children", "compute", "hosts")
CURRENT_HOSTS = INVENTORY.dig("all", "children", "current", "hosts").keys
abort "Unknown or planned compute host: #{TARGET}" unless CURRENT_HOSTS.include?(TARGET) && COMPUTE_HOSTS.key?(TARGET)
TARGET_ADDRESS = COMPUTE_HOSTS.dig(TARGET, "ansible_host")
SSH_OPTIONS = ["-i", KEY_PATH, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes"].freeze

abort "Administrative CLI configuration is missing: #{CLOUDS}" unless File.file?(CLOUDS)
abort "SSH private key not found: #{KEY_PATH}" unless File.file?(KEY_PATH)
cloud = YAML.safe_load(File.read(CLOUDS), aliases: false).dig("clouds", "kolla-admin")
abort "kolla-admin credentials are missing" unless cloud.is_a?(Hash) && cloud.dig("auth", "password")
auth = cloud.fetch("auth")
exports = {
  "OS_AUTH_URL" => auth["auth_url"],
  "OS_USERNAME" => auth["username"],
  "OS_PASSWORD" => auth["password"],
  "OS_PROJECT_NAME" => auth["project_name"],
  "OS_USER_DOMAIN_NAME" => auth["user_domain_name"],
  "OS_PROJECT_DOMAIN_NAME" => auth["project_domain_name"],
  "OS_IDENTITY_API_VERSION" => "3"
}.map { |key, value| "export #{key}=#{Shellwords.escape(value.to_s)}" }.join("\n")

def remote_json(exports, script, failure)
  stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@#{TARGET_ADDRESS}",
    "sudo docker exec -i kolla_toolbox sh -s", stdin_data: "#{exports}\n#{script}\n")
  abort failure unless status.success?
  begin
    JSON.parse(stdout)
  rescue JSON::ParserError
    abort failure
  end
end

def remote_openstack(exports, arguments, failure)
  remote_json(exports, "openstack #{arguments}", failure)
end

token = remote_openstack(exports, "token issue -f json", "Keystone token check failed")
services = remote_openstack(exports, "compute service list -f json", "Nova service query failed")
compute = services.find { |entry| entry["Binary"] == "nova-compute" && entry["Host"] == TARGET }
abort "Nova compute is not enabled and up on #{TARGET}" unless compute && compute["Status"] == "enabled" && compute["State"] == "up"
puts "PASS: Nova compute is enabled and up on #{TARGET}"

agents = remote_openstack(exports, "network agent list -f json", "Neutron agent query failed")
agent = agents.find { |entry| entry["Host"] == TARGET && entry["Agent Type"].to_s.include?("OVN") && (entry["Alive"] == true || entry["Alive"].to_s.include?(":-)")) }
abort "No live OVN agent on #{TARGET}" unless agent
puts "PASS: Live OVN agent on #{TARGET}"

catalog = remote_openstack(exports, "catalog show placement -f json", "Placement catalog query failed")
placement_url = catalog.fetch("endpoints", []).find { |endpoint| endpoint["interface"] == "internal" }&.fetch("url", nil)
abort "Placement internal endpoint is missing" unless placement_url
placement_script = <<~SH
  export PLACEMENT_TOKEN=#{Shellwords.escape(token.fetch("id"))}
  export PLACEMENT_URL=#{Shellwords.escape(placement_url)}
  curl --noproxy '*' -fsS -H "X-Auth-Token: ${PLACEMENT_TOKEN}" -H 'OpenStack-API-Version: placement 1.0' "${PLACEMENT_URL}/resource_providers"
SH
providers = remote_json(exports, placement_script, "Placement API query failed")
provider = providers.fetch("resource_providers", []).find { |entry| entry["name"] == TARGET }
abort "Placement resource provider is missing for #{TARGET}" unless provider
puts "PASS: Placement resource provider for #{TARGET}"
