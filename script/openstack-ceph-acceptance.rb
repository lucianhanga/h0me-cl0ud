#!/usr/bin/env ruby
require "json"
require "open3"
require "shellwords"
require "yaml"

CONFIG_DIR = File.expand_path(ENV.fetch("H0ME_OPENSTACK_CONFIG_DIR", File.join(File.expand_path(ENV.fetch("H0ME_CLOUD_PRIVATE_ROOT", "~/private/h0me-cl0ud")), "openstack")))
CLOUDS = File.join(CONFIG_DIR, "clouds.yaml")
SSH_KEY = File.expand_path(ENV.fetch("H0ME_CLOUD_SSH_PRIVATE_KEY", "~/.ssh/h0me_cloud_admin"))
IMAGE_NAME = "h0me-cirros-ceph-0.6.3"
EXISTING_IMAGE = "h0me-cirros-0.6.3"
IMAGE_FILE = "/tmp/h0me-ceph-acceptance-cirros-0.6.3.img"
IMAGE_SHA256 = "7d6355852aeb6dbcd191bcda7cd74f1536cfe5cbf8a10495a7283a8396e4b75b"
SERVER_NAME = "h0me-ceph-test-01"
VOLUME_NAME = "h0me-ceph-volume-01"
MGMT_ADDRESS = "192.168.1.208"
COMPUTE_ADDRESS = "192.168.1.202"
RBD_CLIENTS = {
  "glance" => { address: MGMT_ADDRESS, container: "glance_api", keyring: "/etc/ceph/ceph.client.glance.keyring" },
  "cinder" => { address: MGMT_ADDRESS, container: "cinder_volume", keyring: "/etc/ceph/ceph.client.cinder.keyring" },
  "nova" => { address: COMPUTE_ADDRESS, container: "nova_compute", keyring: "/etc/ceph/ceph.client.nova.keyring" }
}.freeze
SSH_OPTIONS = ["-i", SSH_KEY, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes"].freeze

[IMAGE_NAME, SERVER_NAME, VOLUME_NAME].each do |name|
  abort "Refusing non-disposable resource name: #{name}" unless name.start_with?("h0me-cirros-ceph", "h0me-ceph")
end

abort "Administrative CLI configuration is missing: #{CLOUDS}" unless File.file?(CLOUDS)
abort "SSH private key not found: #{SSH_KEY}" unless File.file?(SSH_KEY)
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
  stdout, stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@#{MGMT_ADDRESS}",
    "sudo docker exec -i kolla_toolbox sh -s", stdin_data: "#{EXPORTS}\n#{script}\n")
  return nil if allow_missing && !status.success? && stderr.match?(/No (server|volume|image) (with a name or ID of .* exists\.|found for .*)/i)
  abort "#{failure}: #{stderr.strip}" unless status.success?
  begin
    JSON.parse(stdout)
  rescue JSON::ParserError
    abort failure
  end
end

def remote_raw(script, failure)
  stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@#{MGMT_ADDRESS}",
    "sudo docker exec -i kolla_toolbox sh -s", stdin_data: "#{EXPORTS}\n#{script}\n")
  abort "#{failure}: #{_stderr.strip}" unless status.success?
  stdout
end

def remote_json_raw(script, failure, address: MGMT_ADDRESS)
  stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@#{address}", script)
  abort failure unless status.success?
  begin
    JSON.parse(stdout)
  rescue JSON::ParserError
    abort failure
  end
end

def show(arguments)
  remote_json("openstack #{arguments}", "OpenStack resource query failed", allow_missing: true)
end

def create(label, arguments)
  puts "CREATE: #{label}"
  remote_json("openstack #{arguments}", "OpenStack resource creation failed: #{label}")
end

def verify(condition, message)
  abort message unless condition
end

def fixed_tenant_address?(address)
  return address["OS-EXT-IPS:type"] == "fixed" && address["addr"].start_with?("192.168.200.") if address.is_a?(Hash)
  address.to_s.start_with?("192.168.200.")
end

def rbd(user, pool)
  client = RBD_CLIENTS.fetch(user)
  remote_json_raw("sudo docker exec #{client.fetch(:container)} rbd --id #{user} --keyring #{client.fetch(:keyring)} ls #{pool} --format json", "RBD pool query failed: #{pool}", address: client.fetch(:address))
end

def cleanup
  remote_raw("rm -f #{IMAGE_FILE}", "Unable to remove the disposable image input file")
  server = show("server show #{SERVER_NAME} -f json")
  volume = show("volume show #{VOLUME_NAME} -f json")
  if server && volume && volume["status"] == "in-use"
    remote_raw("openstack server remove volume #{SERVER_NAME} #{VOLUME_NAME}", "Unable to detach the disposable volume")
    30.times do
      break if volume.nil? || volume["status"] == "available"
      sleep 2
      volume = show("volume show #{VOLUME_NAME} -f json")
    end
    verify(volume && volume["status"] == "available", "Disposable volume did not detach")
  end
  if server
    remote_raw("openstack server delete #{SERVER_NAME}", "Unable to delete the disposable VM")
    45.times do
      break if server.nil?
      sleep 2
      server = show("server show #{SERVER_NAME} -f json")
    end
    verify(server.nil?, "Disposable VM did not delete")
  end
  if volume
    volume = show("volume show #{VOLUME_NAME} -f json")
    remote_raw("openstack volume delete #{VOLUME_NAME}", "Unable to delete the disposable volume") if volume && !["in-use", "deleting"].include?(volume["status"])
    30.times do
      break if volume.nil?
      sleep 2
      volume = show("volume show #{VOLUME_NAME} -f json")
    end
    verify(volume.nil?, "Disposable Cinder volume did not delete")
  end
  remote_raw("openstack image delete #{IMAGE_NAME}", "Unable to delete the disposable image") if show("image show #{IMAGE_NAME} -f json")
  verify(show("server show #{SERVER_NAME} -f json").nil?, "Disposable VM still exists")
  verify(show("volume show #{VOLUME_NAME} -f json").nil?, "Disposable Cinder volume still exists")
  verify(show("image show #{IMAGE_NAME} -f json").nil?, "Disposable Ceph image still exists")
end

completed = false
begin
  remote_raw("openstack image save #{EXISTING_IMAGE} --file #{IMAGE_FILE} && echo '#{IMAGE_SHA256}  #{IMAGE_FILE}' | sha256sum -c -", "Existing Glance image is not readable or has unexpected content")
  puts "PASS: existing Glance image remains readable"

  image = show("image show #{IMAGE_NAME} -f json")
  image = create("Ceph image", "image create --file #{IMAGE_FILE} --disk-format qcow2 --container-format bare --private --property h0me_source_sha256=#{IMAGE_SHA256} #{IMAGE_NAME} -f json") unless image
  30.times do
    break if image && image["status"] == "active"
    sleep 2
    image = show("image show #{IMAGE_NAME} -f json")
  end
  verify(image && image["status"] == "active", "Ceph image did not become active")
  verify(rbd("glance", "h0me-openstack-images").include?(image["id"]), "Ceph image is absent from h0me-openstack-images")
  puts "PASS: Ceph-backed image in h0me-openstack-images"

  server = show("server show #{SERVER_NAME} -f json")
  server = create("RBD-backed VM", "server create --image #{IMAGE_NAME} --flavor h0me-small --network h0me-tenant --security-group h0me-vm-access --key-name h0me-admin #{SERVER_NAME} -f json") unless server
  45.times do
    break if server && server["status"] == "ACTIVE"
    sleep 2
    server = show("server show #{SERVER_NAME} -f json")
  end
  verify(server && server["status"] == "ACTIVE", "RBD-backed VM did not become ACTIVE")
  verify(rbd("nova", "h0me-openstack-vms").any? { |name| name.include?(server["id"]) }, "VM root disk is absent from h0me-openstack-vms")
  puts "PASS: VM root disk in h0me-openstack-vms"

  addresses = []
  30.times do
    addresses = server.fetch("addresses").fetch("h0me-tenant", [])
    break if addresses.any? { |address| fixed_tenant_address?(address) }
    sleep 2
    server = show("server show #{SERVER_NAME} -f json")
  end
  verify(addresses.any? { |address| fixed_tenant_address?(address) }, "Disposable VM tenant address is missing: #{addresses.inspect}")
  console = ""
  30.times do
    console = remote_raw("openstack console log show #{SERVER_NAME}", "Disposable VM console query failed")
    break if console.downcase.include?("cirros") && console.downcase.include?("dhcp")
    sleep 2
  end
  verify(console.downcase.include?("cirros") && console.downcase.include?("dhcp"), "Disposable VM console or DHCP evidence is missing")
  puts "PASS: disposable VM console and tenant network"

  volume = show("volume show #{VOLUME_NAME} -f json")
  volume = create("disposable Cinder volume", "volume create --size 1 #{VOLUME_NAME} -f json") unless volume
  30.times do
    break if volume && volume["status"] == "available"
    sleep 2
    volume = show("volume show #{VOLUME_NAME} -f json")
  end
  verify(volume && volume["status"] == "available", "Disposable Cinder volume did not become available")
  remote_raw("openstack server add volume #{SERVER_NAME} #{VOLUME_NAME}", "Unable to attach the disposable volume")
  30.times do
    break if volume && volume["status"] == "in-use"
    sleep 2
    volume = show("volume show #{VOLUME_NAME} -f json")
  end
  verify(volume && volume["status"] == "in-use", "Disposable Cinder volume did not attach")
  verify(rbd("cinder", "h0me-openstack-volumes").include?("volume-#{volume["id"]}"), "Cinder volume is absent from h0me-openstack-volumes")
  puts "PASS: Cinder volume in h0me-openstack-volumes"

  cleanup
  completed = true
  puts "PASS: disposable VM, volume, and image cleanup"
ensure
  unless completed
    begin
      cleanup
    rescue Exception => cleanup_error
      warn "Cleanup failed: #{cleanup_error.message}"
    end
  end
end
