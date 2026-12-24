#!/usr/bin/env ruby
require "fileutils"
require "json"
require "open3"
require "rubygems"
require "socket"
require "timeout"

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

  settings = {
    "OS_CLIENT_CONFIG_FILE" => File.join(config_dir, "clouds.yaml"),
    "OS_CLOUD" => "kolla-admin",
    "TF_DATA_DIR" => File.join(WORK_ROOT, ".terraform"),
  }
  if ENV["H0ME_TOFU_SSH_TUNNEL"] == "1"
    source = File.join(config_dir, "clouds.yaml")
    tunnel_config = File.join(WORK_ROOT, "tunnel-clouds.yaml")
    FileUtils.mkdir_p(WORK_ROOT, mode: 0700)
    File.open(tunnel_config, "w", 0600) { |file| file.write(File.read(source).gsub("192.168.10.11", "127.0.0.1")) }
    settings["OS_CLIENT_CONFIG_FILE"] = tunnel_config
    settings["TF_VAR_auth_url"] = "http://127.0.0.1:5000/v3"
    settings["TF_VAR_endpoint_overrides"] = JSON.generate({
      "compute" => "http://127.0.0.1:8774/v2.1/",
      "network" => "http://127.0.0.1:9696/v2.0/",
      "image" => "http://127.0.0.1:9292/v2/",
      "identity" => "http://127.0.0.1:5000/v3/",
    })
  end
  settings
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

def tunnel_ports
  [5000, 8774, 9292, 9696]
end

def assert_local_ports_free
  tunnel_ports.each do |port|
    begin
      Timeout.timeout(0.2) { TCPSocket.new("127.0.0.1", port).close }
      abort "Local port #{port} is already in use; refusing to forward credentials to it"
    rescue Errno::ECONNREFUSED, Errno::EHOSTUNREACH
      nil
    rescue Timeout::Error, SocketError, SystemCallError
      abort "Could not verify local port #{port} before creating the SSH tunnel"
    end
  end
end

def assert_tunnel_ready(pid)
  abort "SSH tunnel exited before its forwards were ready" if Process.waitpid(pid, Process::WNOHANG)

  tunnel_ports.each do |port|
    begin
      Timeout.timeout(2) { TCPSocket.new("127.0.0.1", port).close }
    rescue Timeout::Error, SocketError, SystemCallError
      abort "SSH tunnel forward check failed on port #{port}"
    end
  end
end

def with_ssh_tunnel
  return yield unless ENV["H0ME_TOFU_SSH_TUNNEL"] == "1"

  assert_local_ports_free
  ssh = ENV.fetch("H0ME_TOFU_SSH", "ssh")
  private_key = File.expand_path(ENV.fetch("H0ME_CLOUD_ADMIN_KEY", "~/.ssh/h0me_cloud_admin"))
  arguments = [
    "-N", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "IdentitiesOnly=yes",
    "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=10", "-i", private_key,
    "-L", "127.0.0.1:5000:192.168.10.11:5000",
    "-L", "127.0.0.1:8774:192.168.10.11:8774",
    "-L", "127.0.0.1:9292:192.168.10.11:9292",
    "-L", "127.0.0.1:9696:192.168.10.11:9696",
    "cloudadmin@192.168.1.208",
  ]
  pid = Process.spawn(ssh, *arguments)
  sleep 1
  assert_tunnel_ready(pid)
  yield
ensure
  if pid
    begin
      Process.kill("TERM", pid)
    rescue Errno::ESRCH
      nil
    end
    Process.wait(pid)
  end
end

action = ARGV.shift || "plan"
abort "Unknown action #{action}; use setup, init, plan, apply, output, or destroy" unless %w[setup init plan apply output destroy].include?(action)
setup
initialize_backend

with_ssh_tunnel do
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
end
