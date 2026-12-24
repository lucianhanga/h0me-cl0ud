# OpenStack compute and first VM

Epic #156 enables the first useful VM on `cmp-01`. Tickets #157–#160 provide assessment/design, validated Nova compute/KVM/libvirt/OVN, VM resources/networking, and a running end-to-end-tested VM. **`h0me-test-01` is ACTIVE with one floating IP; it remains available for inspection.**

For visual explanations of physical VLANs, Neutron subnets, floating IPs, and home/public addressing, see [OpenStack IP ranges and lab networking](openstack-networking.md) and the [interactive tenant-networking guide](https://lucianhanga.github.io/h0me-cl0ud/openstack-tenant-networking.html). For declarative VM provisioning with OpenTofu and optional later Ansible configuration over SSH, see [OpenTofu first-VM provisioning](openstack-opentofu.md).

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

`cmp-01` runs Nova compute, KVM/libvirt, Nova SSH, the OVN controller and metadata agent, OVS, and Kolla common containers. API/management uses `enp1s0.10`, Geneve uses `enp1s0.20`, Ceph uses `enp1s0.30`, and migration binds to `enp1s0.50`; migration is configured but not tested with one compute host. New VM root disks use `h0me-openstack-vms` through RBD. The existing `h0me-test-01` deliberately remains on local root storage.

Apply or converge the reviewed network-node dependency and compute deployment with:

```bash
./h0me-openstack apply cmp-01
```

The wrapper applies `openstack-network-node.yml` on `mgmt-01`, then runs `openstack-compute.yml` only on the requested current compute host. RouterOS VLAN 20 includes the controller `ether2` and compute `ether9`–`ether16` paths; VLAN 30 is tagged on controller `ether2` for the Ceph-facing controller services. The compute playbook's `openstack_ceph` role reconciles protected configuration and builds only Nova compute/libvirt with Tentacle clients before Kolla deployment.

Validate compute and controller state with:

```bash
H0ME_OPENSTACK_TARGET=cmp-01 ./h0me-openstack check
./h0me-openstack check
```

The compute check requires enabled/up `nova-compute`, a live OVN agent, and the `cmp-01` Placement resource provider. The controller check permits only reviewed current compute enrollment and still checks all controller services. Kolla output inside the focused role is hidden because it may contain generated secrets; raw wrapper stages remain available for diagnostics.

Live validation on 2026-12-20 found all 10 compute containers running, none exited/dead/unhealthy, and passing compute (`ok=19`) and controller (`ok=39`) checks. The `cmp-01` baseline/monitoring audit passed with `ok=31`, and the post-overlay `mgmt-01` audit passed with `ok=164`. Management addresses and Wi-Fi default routes remained unchanged. No image, tenant network, external NAT, security group, key pair, or VM was created.

A repeated full `apply cmp-01` completed `ok=18`, `changed=2`, `failed=0` and preserved password/CLI-credential hashes. Raw convergence inspection found only expected upstream operations: apt-cache/Docker mask-start assertions, one-shot libvirt version/image probes, Neutron service-user reconciliation, and the delegated Neutron bootstrap container. The raw deployment completed `ok=103`, `changed=4`, `failed=0`; final compute and controller checks again reported zero changes and no failures. These explained reconciliation tasks must not be mistaken for credential rotation or network drift.

## VM resources and external network

Provision or reconcile everything needed before launch with:

```bash
./h0me-openstack resources
```

This converges the persistent external service on `mgmt-01`, downloads and verifies the image, then reconciles resources through the Kolla toolbox. It never creates a server or assigns a floating IP.

| Resource | Reviewed state |
| --- | --- |
| Image | Private, active `h0me-cirros-0.6.3`; official [CirrOS 0.6.3](https://download.cirros-cloud.net/0.6.3/) x86_64 disk with SHA256 `7d6355852aeb6dbcd191bcda7cd74f1536cfe5cbf8a10495a7283a8396e4b75b` from [SHA256SUMS](https://download.cirros-cloud.net/0.6.3/SHA256SUMS) |
| Flavor | `h0me-small`: 1 vCPU, 1 GiB RAM, 10 GiB disk |
| Tenant | `h0me-tenant` / `h0me-tenant-subnet`, `192.168.200.0/24`, gateway `.1`, DHCP `.100`–`.200`, DNS `192.168.1.1` |
| External | `h0me-external` / `h0me-external-subnet`, flat `physnet1`, `192.168.100.0/28`, host gateway `.1`, floating pool `.10`–`.14` |
| Router | `h0me-router`, external fixed IP `192.168.100.2`, tenant interface `192.168.200.1` |
| Security group | `h0me-vm-access`: inbound SSH and ICMP only from `192.168.100.1/32` |
| Key pair | `h0me-admin`; private key `~/private/h0me-cl0ud/credentials/h0me-openstack-vm` mode `0600` |

The persistent `h0me-openstack-external` service maintains `kolla-external` as a veth in `br-ex`, `kolla-nat` at `192.168.100.1/28`, IPv4 forwarding, and dedicated `H0ME_OS_EXT` filter/NAT chains. Only the external `/28` is forwarded between `kolla-nat` and Wi-Fi; management, physical trunk, and Wi-Fi interfaces are never added to OVS. OVN reports its router HA attribute as enabled, but one network node provides no failover and no HA claim is made.

A temporary OVS-attached namespace verified outbound ICMP, DNS through `192.168.1.1`, and HTTPS (`HTTP/2 200`), then was removed. The OVN gateway `192.168.100.2` responds with zero packet loss. Resource convergence completed `ok=13`, `changed=0`, `failed=0`; OpenStack credentials and the private VM key hashes were unchanged. Direct reconciliation reported no duplicate creates, and server/floating-IP lists were empty. Controller (`ok=39`) and compute (`ok=19`) health remained green.

## First running VM

| Property | Value |
| --- | --- |
| Server | `h0me-test-01`, ACTIVE on `cmp-01` |
| Image/flavor | `h0me-cirros-0.6.3` / `h0me-small` |
| Fixed address | `192.168.200.195/24` through DHCP |
| Floating IP | `192.168.100.13` on `h0me-external` |
| Access | `cirros` user with the protected `h0me-admin` key |

Create/converge and check without lifecycle disruption:

```bash
./h0me-openstack vm
./h0me-openstack vm-check
```

Explicit lifecycle tests are separate commands, never part of normal convergence:

```bash
./h0me-openstack vm-reboot   # soft-reboot only the VM
./h0me-openstack vm-recover  # restart nova_compute on cmp-01 and recheck the VM
```

SSH from the development machine:

```bash
ssh -o "ProxyCommand=ssh -i ~/.ssh/h0me_cloud_admin -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -W %h:%p cloudadmin@192.168.1.208" \
  -i ~/private/h0me-cl0ud/credentials/h0me-openstack-vm \
  -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile=~/private/h0me-cl0ud/known-hosts/openstack-vms \
  cirros@192.168.100.13
```

The acceptance tool uses `StrictHostKeyChecking=accept-new` only to add a previously unseen VM key to the dedicated known-host file; existing keys are never automatically replaced. For Horizon, run `./h0me-openstack tunnel`, open **http://localhost:8080**, and inspect the instance and console.

Verified live on 2026-12-20:

- ACTIVE scheduling on `cmp-01`, exactly one server and one associated floating IP; repeated `vm`/`vm-check` created no duplicates and preserved the private key.
- CirrOS console boot, DHCP address/default route, EC2-style metadata identity, SSH key access, external DNS, and certificate-verified HTTPS with the image's installed CA bundle.
- Soft reboot reset uptime from 459 seconds to 39 seconds and restored every check.
- Nova compute container restart recovered with the VM still ACTIVE and accessible. No host was rebooted or shut down.
- Controller `ok=39`, compute `ok=19`, management audit `ok=164`, and compute audit `ok=31`, all with zero changes/failures.

The VM uses local ephemeral storage and one laboratory NAT path. It remains running; no deletion or automatic cleanup is part of the workflow. This does not prove persistent Ceph storage, live migration, evacuation, HA, or production availability.

## Selected first-VM design

- **Storage:** the preserved `h0me-test-01` uses a local ephemeral disk on `cmp-01`, with one vCPU, 1 GiB RAM, and a 10 GiB root disk. Ticket #96 separately validates scoped RBD/NBD client access. Epic #169 enables RBD only for new Nova disks; it does not migrate this VM or implement live migration.
- **Overlay:** OVN Geneve over VLAN 20. Ticket #158 adds the `mgmt-01` tunnel endpoint at `192.168.20.11/24` and RouterOS VLAN membership while preserving VLAN 10 management and Wi-Fi recovery.
- **Tenant network:** `192.168.200.0/24` with bounded DHCP allocation.
- **External access:** a persistent veth pair connects Neutron to the management host. `kolla-external` remains unnumbered in OVS; `kolla-nat` uses `192.168.100.1/28`. Neutron uses the bounded external network and floating-IP pool above, with scoped forwarding/NAT through the existing management host Wi-Fi.
- **Operator access:** SSH key authentication through the reviewed `mgmt-01` ProxyJump path after the external path is validated.

The full addressing and alternatives are in the [first-VM design](superpowers/specs/2026-12-20-first-vm-design.md). The #157 assessment applied none of these changes; #159 implements the reviewed NAT/forwarding path without touching management VLAN assignments.

## Disposable Ceph acceptance

Run from `ansible/` only after controller and compute checks pass:

```bash
./h0me-openstack ceph-accept
```

This is an explicitly mutating test, not a dry run. It verifies that the existing file-backed image remains readable, saves and SHA256-verifies its own copy for the upload rather than relying on prior toolbox `/tmp` state, uploads `h0me-cirros-ceph-0.6.3`, creates `h0me-ceph-test-01` without a floating IP, and attaches `h0me-ceph-volume-01`. It checks the image, root disk, and volume objects in their exact RBD pools plus the disposable VM's console and tenant DHCP evidence. It then detaches the volume, deletes the VM, waits for volume deletion, deletes the uploaded image, and verifies all three are absent. An `ensure` guard runs cleanup after success, failures, and interruption, preserving the original error if cleanup also fails. It never targets `h0me-test-01`, the existing image, or network resources. The playbook refuses check mode; use the normal `check` and `vm-check` commands for non-mutating validation.

Verified on 2026-12-23: the complete workflow finished `ok=3`, `failed=0`, including all three exact pool assertions and final cleanup. Repeat management/compute image builds reported `changed=0`. The preserved VM passed its complete health check afterward, and compute enrollment, OVN, Placement, and Ceph health remained green.

## Epic sequence

| Ticket | Deliverable | Dependency |
| --- | --- | --- |
| #157 | Read-only assessment and selected design | This ticket |
| #158 | Focused Nova compute/KVM/libvirt/OVN deployment | #157 |
| #159 | Verified image, flavors, tenant/external networking, security group, and SSH key pair | #158 |
| #160 | VM launch and lifecycle/network acceptance | #159 |

Each later ticket must preserve the controller, management addressing, and Wi-Fi recovery. No planned host may be contacted. The preserved local disk provides no shared-storage behavior; Ceph replication and one compute host do not provide backup, evacuation, live migration, or HA. The veth/NAT design supplies laboratory outbound access and floating-IP reachability through `mgmt-01`; it is not production gateway redundancy or a security-certification claim.
