#!/usr/bin/env ruby
require "fileutils"
require "json"

ROOT = File.expand_path("..", __dir__)
WORKSPACE_ROOT = File.expand_path(ENV.fetch("H0ME_CLOUD_WORKSPACE_ROOT", "~/workspaces/h0me-cl0ud"))
PROJECT_NUMBER = ENV.fetch("H0ME_CLOUD_PROJECT_NUMBER", "20")

def usage
  puts <<~USAGE
    Usage:
      ruby script/worktree.rb new TOPIC [--issue ISSUE_NUMBER]
      ruby script/worktree.rb list
      ruby script/worktree.rb remove TOPIC

    TOPIC is a branch such as docs/networking. Workspaces default to ~/workspaces/h0me-cl0ud/.
    Override the parent with H0ME_CLOUD_WORKSPACE_ROOT.
  USAGE
end

def run(*arguments)
  system(*arguments) || abort("Command failed: #{arguments.first} #{arguments[1]}")
end

def capture(*arguments)
  output = IO.popen(arguments, &:read)
  abort "Command failed: #{arguments.first} #{arguments[1]}" unless $?.success?
  output
end

def git(*arguments)
  run("git", "-C", ROOT, *arguments)
end

def branch_exists?(topic)
  system("git", "-C", ROOT, "show-ref", "--verify", "--quiet", "refs/heads/#{topic}") ||
    system("git", "-C", ROOT, "show-ref", "--verify", "--quiet", "refs/remotes/origin/#{topic}")
end

def worktrees
  capture("git", "-C", ROOT, "worktree", "list", "--porcelain").split("\n\n").map do |block|
    block.lines.each_with_object({}) do |line, result|
      key, value = line.chomp.split(" ", 2)
      result[key] = value
    end
  end
end

def project_owner
  remote = capture("git", "-C", ROOT, "remote", "get-url", "origin").strip
  remote.match(%r{github\.com[:/]([^/]+)/})&.[](1) || abort("Could not determine GitHub project owner")
end

def project_item(issue_url, owner)
  items = JSON.parse(capture("gh", "project", "item-list", PROJECT_NUMBER, "--owner", owner, "--limit", "1000", "--format", "json")).fetch("items")
  items.find { |item| item.dig("content", "url") == issue_url }
end

def mark_issue_in_progress(issue_number, topic)
  abort "gh is required for --issue" unless system("which", "gh", out: File::NULL, err: File::NULL)
  issue_url = JSON.parse(capture("gh", "issue", "view", issue_number.to_s, "--json", "url")).fetch("url")
  owner = project_owner
  item = project_item(issue_url, owner)
  unless item
    run("gh", "project", "item-add", PROJECT_NUMBER, "--owner", owner, "--url", issue_url)
    item = project_item(issue_url, owner)
  end
  abort "Issue is not on the project board" unless item
  fields = JSON.parse(capture("gh", "project", "field-list", PROJECT_NUMBER, "--owner", owner, "--format", "json")).fetch("fields")
  status = fields.find { |field| field["name"] == "Status" }
  option = status&.fetch("options", [])&.find { |entry| entry["name"] == "In Progress" }
  abort "In Progress status was not found" unless option
  project = JSON.parse(capture("gh", "project", "view", PROJECT_NUMBER, "--owner", owner, "--format", "json"))
  run("gh", "project", "item-edit", "--project-id", project.fetch("id"), "--id", item.fetch("id"), "--field-id", status.fetch("id"), "--single-select-option-id", option.fetch("id"))
  run("gh", "issue", "comment", issue_number.to_s, "--body", "Started topic branch `#{topic}` in an isolated worktree and moved this ticket to In Progress.")
end

command = ARGV.shift
if command.nil? || %w[help --help -h].include?(command)
  usage
  exit command.nil? ? 1 : 0
end

case command
when "list"
  abort "list takes no arguments" unless ARGV.empty?
  exec "git", "-C", ROOT, "worktree", "list"
when "new"
  topic = ARGV.shift
  abort "new requires TOPIC" unless topic
  abort "main is not a topic branch" if topic == "main"
  abort "Invalid topic branch" unless system("git", "-C", ROOT, "check-ref-format", "--branch", topic)
  issue_flag = ARGV.include?("--issue")
  issue = issue_flag ? ARGV[ARGV.index("--issue") + 1] : nil
  remaining = ARGV.reject { |argument| argument == "--issue" || argument == issue }
  abort "Usage: new TOPIC [--issue ISSUE_NUMBER]" unless remaining.empty?
  abort "--issue requires a following numeric issue" if issue_flag && !issue&.match?(/\A[1-9]\d*\z/)
  path = File.join(WORKSPACE_ROOT, topic.tr("/", "-"))
  existing = worktrees.find { |worktree| worktree["branch"] == "refs/heads/#{topic}" }
  if File.exist?(path) || existing
    abort "Workspace or branch is already in use" unless issue && existing && existing["worktree"] == path
    puts "Workspace exists; retrying issue integration"
  else
    if issue
      abort "gh is required for --issue" unless system("which", "gh", out: File::NULL, err: File::NULL)
      run "gh", "issue", "view", issue, "--json", "url", out: File::NULL
    end
    git "fetch", "origin", "--prune"
    FileUtils.mkdir_p(WORKSPACE_ROOT)
    if branch_exists?(topic)
      git "worktree", "add", path, topic
    else
      git "worktree", "add", path, "-b", topic, "origin/main"
    end
  end
  mark_issue_in_progress(issue, topic) if issue
  puts "Workspace ready: #{path}"
  puts "Next: cd #{path} && kimi"
when "remove"
  topic = ARGV.shift
  abort "remove requires one TOPIC" unless topic && ARGV.empty?
  selected = worktrees.select { |worktree| worktree["branch"] == "refs/heads/#{topic}" }
  abort "No worktree for #{topic}" unless selected.length == 1
  path = selected.first.fetch("worktree")
  ignored = capture("git", "-C", path, "status", "--porcelain", "--ignored")
  abort "Workspace contains ignored files; preserve or remove them explicitly before cleanup" if ignored.lines.any? { |line| line.start_with?("!!") }
  git "worktree", "remove", path
  puts "Removed clean workspace for #{topic}; its branch is preserved."
else
  usage
  abort "Unknown command: #{command}"
end
