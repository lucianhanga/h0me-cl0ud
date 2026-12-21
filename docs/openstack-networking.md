# OpenStack IP ranges and lab networking

The key distinction is that **physical host networks and OpenStack VM networks are different layers**. VLANs connect physical hosts. Neutron creates additional logical subnets, routers, and floating IPs above them; creating one does not create another RouterOS VLAN.

![Physical home and VLAN networks beside OpenStack tenant, router, external network, and floating IP allocation, with current SSH and internet paths plus a proposed FRITZ!Box static route.](images/openstack-ip-ranges.svg)

## 1. Physical and home networks

| Network | Where it exists | Purpose |
| --- | --- | --- |
| `192.168.1.0/24` | FRITZ!Box home LAN and host Wi-Fi | Laptop/host internet and recovery; `mgmt-01` uses `.208`, the switch upstream uses `.209` |
| VLAN 10, `192.168.10.0/24` | Wired management interfaces | Switch and bare-metal management; `mgmt-01` `.11`, `cmp-01` `.12`, Ceph `.13`–`.15` |
| VLAN 20, `192.168.20.0/24` | `mgmt-01` and `cmp-01` | Transport for OVN Geneve tunnels; this is **not** the VM tenant subnet |
| VLAN 30, `192.168.30.0/24` | Compute and Ceph | Storage-client path; RBD is not integrated yet |
| VLAN 40, `192.168.40.0/24` | Ceph only | Ceph replication/recovery |
| VLAN 50, `192.168.50.0/24` | Compute migration interface | Reserved for migration; no live-migration acceptance |

The switch primarily provides Layer 2 separation. There is no general router that joins every VLAN. Hosts have only their assigned VLAN interfaces. The FRITZ!Box connection on `ether24` gives the switch its separately documented management/upstream path; it does not turn every lab VLAN into a home-LAN network.

## 2. OpenStack adds logical networks

### Tenant network

The VM has a virtual NIC connected to Neutron, not a physical VLAN interface:

- Subnet: `192.168.200.0/24`
- DHCP pool: `.100`–`.200`
- VM fixed IP: `192.168.200.195`
- Logical gateway: `192.168.200.1`

OVN encapsulates VM traffic in Geneve. That encapsulated traffic travels between the physical `192.168.20.x` interfaces over VLAN 20, then is decapsulated. The VM never sees VLAN 20 or `192.168.20.x`.

### OpenStack external network

This is another logical subnet, implemented through `br-ex`, the veth pair, and host routing:

- CIDR: `192.168.100.0/28`
- `192.168.100.1`: management-host end of the veth pair
- `192.168.100.2`: OVN router external address
- `.10`–`.14`: floating-IP allocation pool
- `.13`: floating IP currently assigned to `h0me-test-01`

There is **no RouterOS VLAN numbered 100** and no physical interface carrying `192.168.100.0/28`. It currently exists only in the OpenStack/host networking path on `mgmt-01`.

## 3. What fixed, floating, and public mean

- **Fixed IP:** the VM's normal address on its tenant subnet: `192.168.200.195`.
- **Floating IP:** an OpenStack external address mapped to that fixed address by logical-router NAT: `192.168.100.13`.
- **Public relative to the tenant:** another name for the floating/external side. It does not imply Internet routability.
- **Home-LAN public:** an informal description for an address reachable directly on `192.168.1.0/24`. Your floating IP is not currently in that range.
- **Internet public IP:** an ISP-routable address on the FRITZ!Box WAN. No such address is assigned to the VM.

All `192.168.x.x` ranges here are private RFC1918 ranges. A floating IP is therefore “public” only in the OpenStack tenant/external sense.

## 4. Current packet flows

### Laptop SSH to the VM

```text
Laptop → SSH ProxyJump through mgmt-01
       → floating IP 192.168.100.13
       → OVN router DNAT
       → fixed IP 192.168.200.195
```

### VM outbound internet access

```text
VM 192.168.200.195
  → OVN router, external 192.168.100.2 / floating 192.168.100.13
  → kolla-nat 192.168.100.1
  → host NAT through Wi-Fi 192.168.1.208
  → FRITZ!Box 192.168.1.1
  → Internet
```

OpenStack NAT provides the fixed/floating mapping. The management host and FRITZ!Box provide the subsequent home/internet transport.

## 5. Tenant networks and floating-IP allocation

OpenStack calls a tenant a **project**. Each project can create self-service networks and subnets with its own DHCP/allocation policy. OVN isolates those logical networks over Geneve rather than assigning a unique physical VLAN to every project. A project also owns its routers, security groups, quotas, VM ports, and floating IPs.

The external provider subnet is different: it is a shared network resource. Projects do **not** automatically receive a dedicated external CIDR or floating range. They allocate individual floating IPs on demand, subject to both:

1. addresses remaining in the external allocation pool; and
2. the project's floating-IP quota.

A floating IP is owned by the project that creates it and is then associated with a VM port in that project. An administrator can request a specific available address or let OpenStack select one. Router external-gateway addresses also consume addresses, so pool planning must include routers as well as VM floating IPs.

### Current admin project versus hypothetical tenants

The deployed `admin` project owns `h0me-test-01` and its mapping:

```text
fixed 192.168.200.195 ↔ floating 192.168.100.13
```

The following examples are **hypothetical, not deployed**:

- Tenant A could own `192.168.210.0/24`, a router at `192.168.100.10`, and a VM floating IP at `192.168.100.11`.
- Tenant B could own `192.168.220.0/24`, a router at `192.168.100.12`, and a VM floating IP at `192.168.100.14`.

Tenant A and B have separate private networks, logical routers, security groups, and quotas. They still share `h0me-external`, `br-ex`, the veth/NAT path, and its limited pool. The examples therefore do not imply that either tenant receives a permanent range or that every VM has its own gateway.

For the current `/28`, remember the roles:

- `.0` network, `.15` broadcast;
- `.1` management-host veth;
- `.2` current admin router;
- `.10`–`.14` allocation pool for routers and VM floating IPs.

### East/west and north/south traffic

Traffic within a project's subnets can use distributed OVN routing. Different projects are isolated by default and require an explicit shared-network/routing/security design before they can communicate. Traffic to or from an external network crosses the logical router and its external NAT path.

These concepts follow OpenStack's [project/provider/self-service networking model](https://docs.openstack.org/neutron/latest/admin/intro-os-networking.html) and [OVN routing](https://docs.openstack.org/neutron/latest/admin/ovn/routing.html).

The [interactive tenant-networking guide](https://lucianhanga.github.io/h0me-cl0ud/openstack-tenant-networking.html) visualizes project ownership, shared-pool allocation, and packet flow. It is one self-contained HTML file with inline CSS and JavaScript, so it works directly from GitHub Pages or a local `file://` URL without a separate web server or external assets.

## 6. Direct home-LAN access

Direct laptop access without ProxyJump is possible but is **not configured** yet. The proposed design adds a FRITZ!Box IPv4 static route:

```text
192.168.100.0/28 via 192.168.1.208
```

It also requires scoped forwarding on `mgmt-01`, home-LAN security-group rules, and a NAT exemption so return traffic preserves the floating-IP source address. This would make the floating range reachable from the home LAN without assigning `192.168.1.x` addresses to VMs.

A different provider-network design could instead use reserved `192.168.1.x` addresses as floating IPs directly on the home LAN. That requires a separate physical/VLAN-to-OVS design and careful DHCP/address management.

See [OpenStack compute and first VM](openstack-compute.md) for the implemented resources and current access commands.
