#!/usr/bin/env ruby
require_relative "local_environment"

if __FILE__ == $PROGRAM_NAME
  abort "usage: with-local-env.rb COMMAND [ARGUMENT ...]" if ARGV.empty?

  root = File.expand_path("..", __dir__)
  local = LocalEnvironment.from_env_file(ENV.fetch("H0ME_CLOUD_ENV_FILE", File.join(root, "ansible/.env")))
  environment = local.apply!
  ENV["ANSIBLE_CONFIG"] ||= File.join(root, "ansible/ansible.cfg")
  environment["ANSIBLE_CONFIG"] = ENV["ANSIBLE_CONFIG"]
  exec environment, *ARGV
end
