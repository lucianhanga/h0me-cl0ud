#!/usr/bin/env ruby
require "date"
require "yaml"

ROOT = File.expand_path("..", __dir__)
MANIFEST_PATH = File.join(ROOT, "releases/manifest.yml")
README_PATH = File.join(ROOT, "README.md")
INVENTORY_PATH = File.join(ROOT, "ansible/inventory/hosts.yml")

def abort_with(message)
  warn "ERROR: #{message}"
  exit 1
end

manifest = YAML.safe_load(File.read(MANIFEST_PATH), aliases: false)
abort_with("manifest schema_version must be 1") unless manifest["schema_version"] == 1

release = manifest["release"]
abort_with("missing release") unless release.is_a?(Hash)
%w[id version scheme status released_at].each do |key|
  abort_with("release is missing #{key}") unless release[key].is_a?(String) && !release[key].empty?
end
abort_with("release scheme must be calver") unless release["scheme"] == "calver"
abort_with("release version must be YYYY.0M.MICRO") unless release["version"].match?(/\A\d{4}\.(?:0[1-9]|1[0-2])\.\d+\z/)
abort_with("release ID must include the cloud release version") unless release["id"] == "cloud-#{release["version"]}"

valid_statuses = %w[planned supported deprecated end-of-life retired]
abort_with("unsupported release status") unless valid_statuses.include?(release["status"])

def parse_date(value, field, context)
  return if value.nil?
  abort_with("#{context}: #{field} must be an ISO date string") unless value.is_a?(String)
  Date.iso8601(value)
rescue Date::Error
  abort_with("#{context}: invalid #{field}")
end

def validate_dates(item, context)
  dates = {}
  %w[released_at support_ends_at deprecated_at eol_at retire_after].each do |field|
    dates[field] = parse_date(item[field], field, context)
  end
  %w[released_at deprecated_at eol_at retire_after].each_cons(2) do |earlier, later|
    next unless dates[earlier] && dates[later]
    abort_with("#{context}: #{later} must not precede #{earlier}") if dates[later] < dates[earlier]
  end
end

validate_dates(release, "release")

components = manifest["components"]
abort_with("components must be a nonempty array") unless components.is_a?(Array) && !components.empty?
names = components.map { |component| component["name"] }
abort_with("component names must be unique") unless names.uniq.length == names.length

readme = File.read(README_PATH)
inventory = YAML.safe_load(File.read(INVENTORY_PATH), aliases: false)
children = inventory.dig("all", "children")
current_hosts = children.dig("current", "hosts").keys
abort_with("current inventory is empty") if current_hosts.empty?

current_hosts.each do |hostname|
  host = children.values.map { |group| group.dig("hosts", hostname) }.compact.find { |value| value.is_a?(Hash) && value["ansible_host"] }
  abort_with("#{hostname}: cloud_release must match the manifest") unless host&.fetch("cloud_release", nil) == release["id"]
end

validate_component = lambda do |component|
  name = component["name"]
  context = "component #{name || "unknown"}"
  %w[name label version scheme status deployed_on].each do |key|
    abort_with("#{context}: missing #{key}") unless component.key?(key)
  end
  abort_with("#{context}: invalid status") unless valid_statuses.include?(component["status"])
  abort_with("#{context}: invalid version scheme") unless %w[semver calver upstream].include?(component["scheme"])
  abort_with("#{context}: deployed_on must be an array") unless component["deployed_on"].is_a?(Array)
  abort_with("#{context}: planned components cannot be deployed") if component["status"] == "planned" && !component["deployed_on"].empty?
  if component["scheme"] == "semver"
    abort_with("#{context}: invalid SemVer") unless component["version"].match?(/\A(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?\z/)
  end
  validate_dates(component, context)
  component["deployed_on"].each do |hostname|
    abort_with("#{context}: unknown deployment host #{hostname}") unless current_hosts.include?(hostname)
  end

  label = component["label"].downcase.tr(" ", "_")
  version = component["version"].to_s.downcase.tr(" ", "_").gsub("-", "--")
  badge = "https://img.shields.io/badge/#{label}-#{version}"
  abort_with("#{context}: README badge does not match the manifest") unless readme.include?(badge)
end

validate_component.call(release.merge("name" => "cloud release", "label" => "cloud", "scheme" => "calver", "deployed_on" => current_hosts))
components.each { |component| validate_component.call(component) }

puts "Valid cloud release #{release["id"]}: #{components.length} components, #{current_hosts.length} current hosts, and all README badges match."
