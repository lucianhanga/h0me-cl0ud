output "server_name" {
  description = "Name of the OpenTofu-owned VM"
  value       = openstack_compute_instance_v2.server.name
}

output "fixed_ip_v4" {
  description = "Tenant IPv4 address assigned by DHCP"
  value       = openstack_compute_instance_v2.server.network[0].fixed_ip_v4
}

output "floating_ip" {
  description = "Externally reachable floating IPv4 address"
  value       = openstack_networking_floatingip_v2.address.address
}
