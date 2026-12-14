#!/usr/bin/env ruby
require_relative "local_environment"

if __FILE__ == $PROGRAM_NAME
  abort "usage: with-local-env.rb COMMAND [ARGUMENT ...]" if ARGV.empty?

  root = File.expand_path("..", __dir__)
  local = LocalEnvironment.from_env_file(File.join(root, "ansible/.env"))
  local.apply!
  ENV["ANSIBLE_CONFIG"] ||= File.join(root, "ansible/ansible.cfg")
  exec ENV, *ARGV
end
