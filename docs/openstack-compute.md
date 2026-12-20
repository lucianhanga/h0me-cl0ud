# OpenStack compute and first VM

Epic #156 enables the first useful VM on `cmp-01`. Ticket #157 provided the read-only assessment and design. Ticket #158 deploys and validates Nova compute/KVM/libvirt/OVN. **VM images, tenant/external networking, and VMs are not deployed yet; they remain #159/#160.**

## Assessment

On 2026-12-20, `cmp-01` met the first-compute requirements:

| Evidence | cmp-01 |
| --- | --- |
| Operating system | Ubuntu 24.04.5 LTS |
| Virtualization | Four Intel VT-x cores, loaded KVM modules, and `/dev/kvm` present |
| Memory | 15 GiB total, approximately 14 GiB available |
| Local storage | Approximately 214 GiB free on the 238.5 GiB root disk |
| Time | Synchronized |
| Container runtime | Docker absent initially; Kolla bootstrap installs it during #158 |
| Management | `enp1s0.10`, `192.168.10.12/24` |
| Overlay | `enp1s0.20`, `192.168.20.211/24` |
| Storage client | `enp1s0.30`, `192.168.30.211/24` |
| Migration | `enp1s0.50`, `192.168.50.211/24` |
| Recovery | Wi-Fi default route through `192.168.1.1` |

Run from `ansible/`:

```bash
ansible-playbook playbooks/openstack-compute-assessment.yml --limit cmp-01 --private-key ~/.ssh/h0me_cloud_admin
```

The playbook targets only `compute:&current`. It checks capacity, KVM, time, root disk, reviewed VLAN addresses, Wi-Fi recovery routing, and container-runtime presence. Two live runs each reported `ok=13`, `changed=0`, `failed=0`. It installs nothing and changes no network, OVS, RouterOS, NAT/firewall, Ceph, or OpenStack resources.

## Deployed compute

`cmp-01` runs Nova compute, KVM/libvirt, Nova SSH, the OVN controller and metadata agent, OVS, and Kolla common containers. API/management uses `enp1s0.10`, Geneve uses `enp1s0.20`, and migration binds to `enp1s0.50`; migration is configured but not tested with one compute host. Local root storage is used for future VM ephemeral disks.

Apply or converge the reviewed network-node dependency and compute deployment with:

```bash
./h0me-openstack apply cmp-01
```

The wrapper applies `openstack-network-node.yml` on `mgmt-01`, then runs `openstack-compute.yml` only on the requested current compute host. RouterOS VLAN 20 includes the controller `ether2` and compute `ether9`–`ether16` paths. Its declarative configuration was applied with the existing validated API and filtering preserved.

Validate compute and controller state with:

```bash
H0ME_OPENSTACK_TARGET=cmp-01 ./h0me-openstack check
./h0me-openstack check
```

The compute check requires enabled/up `nova-compute`, a live OVN agent, and the `cmp-01` Placement resource provider. The controller check permits only reviewed current compute enrollment and still checks all controller services. Kolla output inside the focused role is hidden because it may contain generated secrets; raw wrapper stages remain available for diagnostics.

Live validation on 2026-12-20 found all 10 compute containers running, none exited/dead/unhealthy, and passing compute (`ok=19`) and controller (`ok=39`) checks. The `cmp-01` baseline/monitoring audit passed with `ok=31`, and the post-overlay `mgmt-01` audit passed with `ok=164`. Management addresses and Wi-Fi default routes remained unchanged. No image, tenant network, external NAT, security group, key pair, or VM was created.

A repeated full `apply cmp-01` completed `ok=18`, `changed=2`, `failed=0` and preserved password/CLI-credential hashes. Raw convergence inspection found only expected upstream operations: apt-cache/Docker mask-start assertions, one-shot libvirt version/image probes, Neutron service-user reconciliation, and the delegated Neutron bootstrap container. The raw deployment completed `ok=103`, `changed=4`, `failed=0`; final compute and controller checks again reported zero changes and no failures. These explained reconciliation tasks must not be mistaken for credential rotation or network drift.

## Selected first-VM design

- **Storage:** Nova local ephemeral disks on `cmp-01`; begin with one vCPU, 1 GiB RAM, and a 10 GiB root disk. Ceph-backed storage and live migration remain separate work.
- **Overlay:** OVN Geneve over VLAN 20. Ticket #158 adds the `mgmt-01` tunnel endpoint at `192.168.20.11/24` and RouterOS VLAN membership while preserving VLAN 10 management and Wi-Fi recovery.
- **Tenant network:** `192.168.200.0/24` with bounded DHCP allocation.
- **External access:** replace the controller-only dummy with a veth pair in #159. `kolla-external` remains unnumbered in OVS; `kolla-nat` uses `192.168.100.1/28`. Neutron receives a bounded external network and floating-IP pool, with scoped forwarding/NAT through the existing management host Wi-Fi.
- **Operator access:** SSH key authentication through the reviewed `mgmt-01` ProxyJump path after the external path is validated.

The full addressing and alternatives are in the [first-VM design](superpowers/specs/2026-12-20-first-vm-design.md). The NAT/forwarding and RouterOS/VLAN changes are **not applied by #157** and require their ticket-specific implementation review.

## Epic sequence

| Ticket | Deliverable | Dependency |
| --- | --- | --- |
| #157 | Read-only assessment and selected design | This ticket |
| #158 | Focused Nova compute/KVM/libvirt/OVN deployment | #157 |
| #159 | Verified image, flavors, tenant/external networking, security group, and SSH key pair | #158 |
| #160 | VM launch and lifecycle/network acceptance | #159 |

Each later ticket must preserve the controller, management addressing, and Wi-Fi recovery. No planned host may be contacted. Local storage does not provide HA, evacuation, shared disks, or live migration. The veth/NAT design supplies laboratory outbound access and floating-IP reachability through `mgmt-01`; it is not production gateway redundancy or a security-certification claim.
