#!/usr/bin/env ruby
require "fileutils"
require "json"
require "open3"
require "shellwords"
require "yaml"

CONFIG_DIR = File.expand_path(ENV.fetch("H0ME_OPENSTACK_CONFIG_DIR", File.join(File.expand_path(ENV.fetch("H0ME_CLOUD_PRIVATE_ROOT", "~/private/h0me-cl0ud")), "openstack")))
CLOUDS = File.join(CONFIG_DIR, "clouds.yaml")
SSH_KEY = File.expand_path(ENV.fetch("H0ME_CLOUD_SSH_PRIVATE_KEY", "~/.ssh/h0me_cloud_admin"))
VM_KEY = File.expand_path(ENV.fetch("H0ME_OPENSTACK_VM_KEY", "~/private/h0me-cl0ud/credentials/h0me-openstack-vm"))
IMAGE_NAME = "h0me-cirros-0.6.3"
IMAGE_FILE = "/tmp/cirros-0.6.3-x86_64-disk.img"
IMAGE_SHA256 = "7d6355852aeb6dbcd191bcda7cd74f1536cfe5cbf8a10495a7283a8396e4b75b"
SSH_OPTIONS = ["-i", SSH_KEY, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes"].freeze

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

def ensure_vm_key
  FileUtils.mkdir_p(File.dirname(VM_KEY), mode: 0o700)
  FileUtils.chmod(0o700, File.dirname(VM_KEY))
  if File.file?(VM_KEY) && !File.file?("#{VM_KEY}.pub")
    public_key, status = Open3.capture2("ssh-keygen", "-y", "-f", VM_KEY)
    abort "Unable to derive the VM public key" unless status.success? && public_key.start_with?("ssh-")
    File.write("#{VM_KEY}.pub", public_key)
  elsif !File.file?(VM_KEY)
    abort "A public key exists without its private key" if File.exist?("#{VM_KEY}.pub")
    system("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "h0me-cl0ud-openstack-vm", "-f", VM_KEY, out: File::NULL, err: File::NULL) || abort("Unable to generate the VM SSH identity")
  end
  FileUtils.chmod(0o600, VM_KEY)
  FileUtils.chmod(0o644, "#{VM_KEY}.pub")
end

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

ensure_vm_key
image = show("image show #{IMAGE_NAME} -f json")
image = create("image", "image create --file #{IMAGE_FILE} --disk-format qcow2 --container-format bare --private --property h0me_source_sha256=#{IMAGE_SHA256} #{IMAGE_NAME} -f json") unless image
30.times do
  break if image && image["status"] == "active"
  sleep 2
  image = show("image show #{IMAGE_NAME} -f json")
end
image_sha = image && (image.dig("properties", "h0me_source_sha256") || image["h0me_source_sha256"])
verify(image && image["status"] == "active" && image_sha == IMAGE_SHA256, "CirrOS image is not active with the pinned SHA256")
puts "PASS: CirrOS image"

flavor = show("flavor show h0me-small -f json")
flavor = create("flavor", "flavor create --ram 1024 --vcpus 1 --disk 10 h0me-small -f json") unless flavor
verify(flavor["ram"] == 1024 && flavor["vcpus"] == 1 && flavor["disk"] == 10, "VM flavor does not match 1 vCPU, 1 GiB RAM, and 10 GiB disk")
puts "PASS: VM flavor"

tenant = show("network show h0me-tenant -f json")
tenant = create("tenant network", "network create h0me-tenant -f json") unless tenant
external = show("network show h0me-external -f json")
external = create("external network", "network create --external --provider-network-type flat --provider-physical-network physnet1 h0me-external -f json") unless external
verify(external["router:external"] == true && external["provider:physical_network"] == "physnet1", "External network is not flat physnet1")
puts "PASS: Tenant and external networks"

tenant_subnet = show("subnet show h0me-tenant-subnet -f json")
tenant_subnet = create("tenant subnet", "subnet create --network h0me-tenant --subnet-range 192.168.200.0/24 --gateway 192.168.200.1 --dhcp --allocation-pool start=192.168.200.100,end=192.168.200.200 --dns-nameserver 192.168.1.1 h0me-tenant-subnet -f json") unless tenant_subnet
external_subnet = show("subnet show h0me-external-subnet -f json")
external_subnet = create("external subnet", "subnet create --network h0me-external --subnet-range 192.168.100.0/28 --gateway 192.168.100.1 --no-dhcp --allocation-pool start=192.168.100.10,end=192.168.100.14 h0me-external-subnet -f json") unless external_subnet
verify(tenant_subnet["network_id"] == tenant["id"] && tenant_subnet["cidr"] == "192.168.200.0/24" && tenant_subnet["enable_dhcp"] == true, "Tenant subnet does not match the reviewed network")
verify(external_subnet["network_id"] == external["id"] && external_subnet["cidr"] == "192.168.100.0/28" && external_subnet["enable_dhcp"] == false, "External subnet does not match the reviewed network")
tenant_pool = tenant_subnet.fetch("allocation_pools", []).first || {}
external_pool = external_subnet.fetch("allocation_pools", []).first || {}
verify(tenant_subnet["gateway_ip"] == "192.168.200.1" && tenant_pool["start"] == "192.168.200.100" && tenant_pool["end"] == "192.168.200.200", "Tenant gateway or DHCP pool is incorrect")
verify(external_subnet["gateway_ip"] == "192.168.100.1" && external_pool["start"] == "192.168.100.10" && external_pool["end"] == "192.168.100.14", "External gateway or floating-IP pool is incorrect")
puts "PASS: Tenant and external subnets"

router = show("router show h0me-router -f json")
router = create("router", "router create h0me-router -f json") unless router
gateway_ips = router.dig("external_gateway_info", "external_fixed_ips") || []
unless router.dig("external_gateway_info", "network_id") == external["id"] && gateway_ips.any? { |entry| entry["ip_address"] == "192.168.100.2" }
  remote_raw("openstack router set --external-gateway h0me-external --fixed-ip subnet=h0me-external-subnet,ip-address=192.168.100.2 h0me-router", "Unable to set the reviewed router external gateway")
  router = show("router show h0me-router -f json")
end
interfaces = router.fetch("interfaces_info", [])
unless interfaces.any? { |interface| interface["subnet_id"] == tenant_subnet["id"] }
  remote_raw("openstack router add subnet h0me-router h0me-tenant-subnet", "Unable to attach the tenant subnet to the router")
  router = show("router show h0me-router -f json")
end
gateway_ips = router.dig("external_gateway_info", "external_fixed_ips") || []
verify(router.dig("external_gateway_info", "network_id") == external["id"] && gateway_ips.any? { |entry| entry["ip_address"] == "192.168.100.2" }, "Router external gateway is incorrect")
verify(router.fetch("interfaces_info", []).any? { |interface| interface["subnet_id"] == tenant_subnet["id"] }, "Router tenant interface is missing")
puts "PASS: Router gateway and tenant interface"

security_group = show("security group show h0me-vm-access -f json")
security_group = create("security group", "security group create h0me-vm-access -f json") unless security_group
rules = remote_json("openstack security group rule list h0me-vm-access -f json", "Security-group rule query failed")
ssh_rule = rules.any? { |rule| rule["Direction"] == "ingress" && rule["IP Protocol"] == "tcp" && rule["Port Range"] == "22:22" && rule["IP Range"] == "192.168.100.1/32" }
icmp_rule = rules.any? { |rule| rule["Direction"] == "ingress" && rule["IP Protocol"] == "icmp" && rule["IP Range"] == "192.168.100.1/32" }
create("SSH security-group rule", "security group rule create --ingress --protocol tcp --dst-port 22 --remote-ip 192.168.100.1/32 h0me-vm-access -f json") unless ssh_rule
create("ICMP security-group rule", "security group rule create --ingress --protocol icmp --remote-ip 192.168.100.1/32 h0me-vm-access -f json") unless icmp_rule
puts "PASS: Scoped SSH and ICMP security rules"

keypair = show("keypair show h0me-admin -f json")
unless keypair
  puts "CREATE: SSH key pair"
  public_key = File.read("#{VM_KEY}.pub")
  key_script = <<~SH
    cat > /tmp/h0me-openstack-vm.pub <<'PUBLIC_KEY'
    #{public_key}
    PUBLIC_KEY
    openstack keypair create --public-key /tmp/h0me-openstack-vm.pub h0me-admin -f json
    rm -f /tmp/h0me-openstack-vm.pub
  SH
  remote_json(key_script, "Unable to create the SSH key pair")
end
puts "PASS: Protected SSH key pair"
puts "PASS: VM resources verified"
