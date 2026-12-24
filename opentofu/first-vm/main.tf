terraform {
  required_version = ">= 1.8.0, < 2.0.0"

  required_providers {
    openstack = {
      source  = "terraform-provider-openstack/openstack"
      version = "~> 3.6.0"
    }
  }

  backend "local" {}
}

provider "openstack" {
  cloud              = "kolla-admin"
  auth_url           = var.auth_url
  endpoint_overrides = var.endpoint_overrides
}

data "openstack_images_image_v2" "image" {
  name = "h0me-cirros-0.6.3"
}

data "openstack_compute_flavor_v2" "flavor" {
  name = "h0me-small"
}

data "openstack_networking_network_v2" "tenant" {
  name = "h0me-tenant"
}

data "openstack_networking_network_v2" "external" {
  name = "h0me-external"
}

data "openstack_networking_secgroup_v2" "access" {
  name = "h0me-vm-access"
}

resource "openstack_compute_instance_v2" "server" {
  name            = var.server_name
  image_id        = data.openstack_images_image_v2.image.id
  flavor_id       = data.openstack_compute_flavor_v2.flavor.id
  key_pair        = "h0me-admin"
  security_groups = [data.openstack_networking_secgroup_v2.access.name]

  network {
    uuid = data.openstack_networking_network_v2.tenant.id
  }

  metadata = {
    managed_by = "opentofu"
  }
}

resource "openstack_networking_floatingip_v2" "address" {
  pool = data.openstack_networking_network_v2.external.name
}

data "openstack_networking_port_v2" "server" {
  device_id  = openstack_compute_instance_v2.server.id
  network_id = data.openstack_networking_network_v2.tenant.id
}

resource "openstack_networking_floatingip_associate_v2" "access" {
  floating_ip = openstack_networking_floatingip_v2.address.address
  port_id     = data.openstack_networking_port_v2.server.id
}
