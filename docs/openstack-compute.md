# OpenStack compute and first VM

Epic #156 enables the first useful VM on `cmp-01`. Ticket #157 provides only a read-only assessment and the reviewed design. **Nova compute, VM networking, images, and VMs are not deployed yet.**

## Assessment

On 2026-12-20, `cmp-01` met the first-compute requirements:

| Evidence | cmp-01 |
| --- | --- |
| Operating system | Ubuntu 24.04.5 LTS |
| Virtualization | Four Intel VT-x cores, loaded KVM modules, and `/dev/kvm` present |
| Memory | 15 GiB total, approximately 14 GiB available |
| Local storage | Approximately 214 GiB free on the 238.5 GiB root disk |
| Time | Synchronized |
| Container runtime | Docker and Podman absent |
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

## Selected first-VM design

- **Storage:** Nova local ephemeral disks on `cmp-01`; begin with one vCPU, 1 GiB RAM, and a 10 GiB root disk. Ceph-backed storage and live migration remain separate work.
- **Overlay:** OVN Geneve over VLAN 20. Ticket #158 must add the reviewed `mgmt-01` tunnel endpoint at `192.168.20.11/24` and its RouterOS VLAN membership while preserving VLAN 10 management and Wi-Fi recovery.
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
