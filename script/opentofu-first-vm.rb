#!/usr/bin/env ruby
require "fileutils"
require "open3"
require "rubygems"

ROOT = File.expand_path("..", __dir__)
STACK = File.join(ROOT, "opentofu/first-vm")
PRIVATE_ROOT = File.expand_path(ENV.fetch("H0ME_CLOUD_PRIVATE_ROOT", "~/private/h0me-cl0ud"))
WORK_ROOT = File.join(PRIVATE_ROOT, "opentofu", "first-vm")
STATE = File.join(WORK_ROOT, "terraform.tfstate")
TOFU = ENV.fetch("H0ME_TOFU_BIN", "tofu")
BREW = ENV.fetch("H0ME_TOFU_BREW", "brew")
APPROVAL = "h0me-tofu-01-approved"

def executable?(command)
  return File.executable?(command) if command.include?(File::SEPARATOR)

  ENV.fetch("PATH", "").split(File::PATH_SEPARATOR).any? do |directory|
    File.executable?(File.join(directory, command))
  end
end

def install_tofu_if_missing
  return if executable?(TOFU)
  abort "OpenTofu is missing and Homebrew is unavailable; install it with: brew install opentofu" unless executable?(BREW)

  _stdout, stderr, status = Open3.capture3({}, BREW, "install", "opentofu")
  abort "Could not install OpenTofu: #{stderr}" unless status.success?
end

def check_tofu_version
  stdout, stderr, status = Open3.capture3({}, TOFU, "version")
  abort "Could not determine OpenTofu version: #{stderr}" unless status.success?

  match = stdout.match(/v(\d+\.\d+\.\d+)/) || abort("Unexpected OpenTofu version output")
  version = Gem::Version.new(match[1])
  abort "OpenTofu >= 1.8.0 and < 2.0.0 is required" unless version >= Gem::Version.new("1.8.0") && version < Gem::Version.new("2.0.0")
end

def setup
  FileUtils.mkdir_p(WORK_ROOT, mode: 0700)
  FileUtils.mkdir_p(File.join(WORK_ROOT, ".terraform"), mode: 0700)
  install_tofu_if_missing
  check_tofu_version
end

def environment
  config_dir = File.expand_path(ENV.fetch("H0ME_OPENSTACK_CONFIG_DIR", File.join(PRIVATE_ROOT, "openstack")))
  abort "Missing protected OpenStack configuration: #{config_dir}/clouds.yaml" unless File.file?(File.join(config_dir, "clouds.yaml"))

  {
    "OS_CLIENT_CONFIG_FILE" => File.join(config_dir, "clouds.yaml"),
    "OS_CLOUD" => "openstack",
    "TF_DATA_DIR" => File.join(WORK_ROOT, ".terraform"),
  }
end

def run_tofu(action, *arguments, accepted: [0])
  stdout, stderr, status = Open3.capture3(environment, TOFU, "-chdir=#{STACK}", action, *arguments)
  puts stdout unless stdout.empty?
  abort "tofu #{action} failed: #{stderr}" unless accepted.include?(status.exitstatus)
end

def initialize_backend
  run_tofu("init", "-backend-config=path=#{STATE}", "-input=false", "-no-color")
end

def require_approval(action)
  variable = "H0ME_TOFU_#{action.upcase}_APPROVED"
  return if ENV[variable] == APPROVAL

  abort "#{action.upcase} requires #{variable}=#{APPROVAL}"
end

action = ARGV.shift || "plan"
abort "Unknown action #{action}; use setup, init, plan, apply, output, or destroy" unless %w[setup init plan apply output destroy].include?(action)
setup
initialize_backend

case action
when "setup", "init"
  nil
when "plan"
  run_tofu("plan", "-input=false", "-no-color", "-detailed-exitcode", accepted: [0, 2])
when "output"
  run_tofu("output", "-json", "-no-color")
when "apply"
  require_approval(action)
  run_tofu("apply", "-input=false", "-no-color", "-auto-approve")
when "destroy"
  require_approval(action)
  run_tofu("destroy", "-input=false", "-no-color", "-auto-approve")
end
