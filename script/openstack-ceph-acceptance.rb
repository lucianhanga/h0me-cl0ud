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
IMAGE_FILE = "/tmp/cirros-0.6.3-x86_64-disk.img"
IMAGE_SHA256 = "7d6355852aeb6dbcd191bcda7cd74f1536cfe5cbf8a10495a7283a8396e4b75b"
SERVER_NAME = "h0me-ceph-test-01"
VOLUME_NAME = "h0me-ceph-volume-01"
GLANCE_KEYRING = "/etc/kolla/glance-api/ceph/ceph.client.glance.keyring"
CINDER_KEYRING = "/etc/kolla/cinder-volume/ceph/ceph.client.cinder.keyring"
NOVA_KEYRING = "/etc/kolla/nova-compute/ceph/ceph.client.nova.keyring"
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
  _stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@192.168.1.208",
    "sudo docker exec -i kolla_toolbox sh -s", stdin_data: "#{EXPORTS}\n#{script}\n")
  abort failure unless status.success?
end

def remote_json_raw(script, failure)
  stdout, _stderr, status = Open3.capture3("ssh", *SSH_OPTIONS, "cloudadmin@192.168.1.208", script)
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

def rbd(user, keyring, pool)
  remote_json_raw("sudo rbd --id #{user} --keyring #{keyring} ls #{pool} --format json", "RBD pool query failed: #{pool}")
end

def cleanup
  if show("server show #{SERVER_NAME} -f json")
    remote_raw("openstack server remove volume #{SERVER_NAME} #{VOLUME_NAME}", "Unable to detach the disposable volume")
    remote_raw("openstack server delete #{SERVER_NAME}", "Unable to delete the disposable VM")
  end
  remote_raw("openstack volume delete #{VOLUME_NAME}", "Unable to delete the disposable volume") if show("volume show #{VOLUME_NAME} -f json")
  remote_raw("openstack image delete #{IMAGE_NAME}", "Unable to delete the disposable image") if show("image show #{IMAGE_NAME} -f json")
end

begin
  remote_raw("openstack image save #{EXISTING_IMAGE} --file /tmp/h0me-existing-image.img && rm -f /tmp/h0me-existing-image.img", "Existing Glance image is not readable")
  puts "PASS: existing Glance image remains readable"

  image = show("image show #{IMAGE_NAME} -f json")
  image = create("Ceph image", "image create --file #{IMAGE_FILE} --disk-format qcow2 --container-format bare --private --property h0me_source_sha256=#{IMAGE_SHA256} #{IMAGE_NAME} -f json") unless image
  30.times do
    break if image && image["status"] == "active"
    sleep 2
    image = show("image show #{IMAGE_NAME} -f json")
  end
  verify(image && image["status"] == "active", "Ceph image did not become active")
  verify(rbd("glance", GLANCE_KEYRING, "h0me-openstack-images").include?(image["id"]), "Ceph image is absent from h0me-openstack-images")
  puts "PASS: Ceph-backed image in h0me-openstack-images"

  server = show("server show #{SERVER_NAME} -f json")
  server = create("RBD-backed VM", "server create --image #{IMAGE_NAME} --flavor h0me-small --network h0me-tenant --security-group h0me-vm-access --key-name h0me-admin #{SERVER_NAME} -f json") unless server
  45.times do
    break if server && server["status"] == "ACTIVE"
    sleep 2
    server = show("server show #{SERVER_NAME} -f json")
  end
  verify(server && server["status"] == "ACTIVE", "RBD-backed VM did not become ACTIVE")
  verify(rbd("nova", NOVA_KEYRING, "h0me-openstack-vms").any? { |name| name.include?(server["id"]) }, "VM root disk is absent from h0me-openstack-vms")
  puts "PASS: VM root disk in h0me-openstack-vms"

  volume = show("volume show #{VOLUME_NAME} -f json")
  volume = create("disposable Cinder volume", "volume create --size 1 #{VOLUME_NAME} -f json") unless volume
  30.times do
    break if volume && volume["status"] == "available"
    sleep 2
    volume = show("volume show #{VOLUME_NAME} -f json")
  end
  verify(volume && volume["status"] == "available", "Disposable Cinder volume did not become available")
  remote_raw("openstack server add volume #{SERVER_NAME} #{VOLUME_NAME}", "Unable to attach the disposable volume")
  volume = show("volume show #{VOLUME_NAME} -f json")
  verify(volume && volume["status"] == "in-use", "Disposable Cinder volume did not attach")
  verify(rbd("cinder", CINDER_KEYRING, "h0me-openstack-volumes").include?(volume["id"]), "Cinder volume is absent from h0me-openstack-volumes")
  puts "PASS: Cinder volume in h0me-openstack-volumes"

  cleanup
  verify(show("server show #{SERVER_NAME} -f json").nil?, "Disposable VM still exists")
  verify(show("volume show #{VOLUME_NAME} -f json").nil?, "Disposable Cinder volume still exists")
  verify(show("image show #{IMAGE_NAME} -f json").nil?, "Disposable Ceph image still exists")
  puts "PASS: disposable VM, volume, and image cleanup"
rescue StandardError => error
  warn error.message
  cleanup
  raise
end
