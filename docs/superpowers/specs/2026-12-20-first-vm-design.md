# First OpenStack VM design

## Intent and scope

Epic #156 enables the first useful VM on `cmp-01` while preserving the existing controller and recovery paths. Ticket #157 records the assessment and selects interfaces for compute deployment (#158), VM resources/networking (#159), and VM acceptance (#160). This ticket is read-only: it does not install Docker/KVM containers, change Netplan/OVS/RouterOS/NAT, upload images, or create workloads.

## Assessed evidence

On 2026-12-20, `cmp-01` reported:

- Ubuntu 24.04.5 LTS, four Intel VT-x cores, loaded KVM modules, and `/dev/kvm` present.
- 15 GiB RAM with approximately 14 GiB available, 4 GiB unused swap, and 214 GiB free root disk on a 238.5 GiB local disk.
- Synchronized time; Docker and Podman absent.
- Management `enp1s0.10` at `192.168.10.12/24`, overlay `enp1s0.20` at `192.168.20.211/24`, storage `enp1s0.30` at `192.168.30.211/24`, and migration `enp1s0.50` at `192.168.50.211/24`.
- Wi-Fi default route through `192.168.1.1`; chrony, node exporter, and sysstat active.

The wired role VLANs intentionally have no gateway. Only the switch has a validated FRITZ!Box upstream. Assigning the Wi-Fi subnet to a wired interface or attaching management/Wi-Fi to OVS would violate existing safety requirements.

## Approaches

- **Selected: local ephemeral storage, OVN Geneve overlay, and a dedicated veth/NAT external path.** This meets the first-VM acceptance path without attaching physical management/trunk or Wi-Fi interfaces to OVS. It requires later, explicit host forwarding/NAT and VLAN changes.
- **Rejected: isolated VM only.** It could prove scheduling but would not satisfy SSH-key and external-connectivity acceptance without additional access plumbing.
- **Rejected: provider network on the home LAN or management VLAN.** It risks subnet overlap, ARP/default-route ambiguity, and management loss.
- **Deferred: Ceph-backed images/ephemeral disks and live migration.** They require separate CephX/RBD integration and at least two tested compute hosts.

## Compute and storage interfaces

Use `enp1s0.10` for OpenStack API/management and `enp1s0.20` for the OVN Geneve tunnel. Add the reviewed controller tunnel endpoint on `mgmt-01` as `enp2s0.20` at `192.168.20.11/24` during #158, and extend RouterOS VLAN 20 membership to the management host port without changing its management VLAN 10 address. Keep storage VLAN 30 unused by the first local-storage VM. VLAN 50 remains reserved; live migration is not tested.

Kolla `network_interface`, `tunnel_interface`, and `migration_interface` are assigned in each inventory host entry. A global `network_interface` would override compute inventory values. The Kolla `baremetal` children include compute so bootstrap installs Docker/SDK dependencies. The compute wrapper converges the network-node dependency before running the serial compute playbook; RouterOS continues through its separately validated API-SSL automation.

Use the existing root filesystem for Nova ephemeral disks. Reserve host capacity and begin with a small flavor of one vCPU, 1 GiB RAM, and 10 GiB disk. Do not claim thin-provisioned capacity guarantees, HA, evacuation, or live migration.

## Tenant and external networking

Create a Geneve tenant subnet `192.168.200.0/24` in #159, with gateway `192.168.200.1` and a bounded DHCP allocation range. Connect it to an OVN router.

Replace the controller-only dummy external interface during #159 with a reviewed veth pair:

- `kolla-external`: unnumbered OVS-bridge end used by Kolla/Neutron.
- `kolla-nat`: host/NAT end on `mgmt-01`, addressed `192.168.100.1/28`.
- Neutron external network: `192.168.100.0/28`, gateway `192.168.100.1`, router gateway `192.168.100.2`, and a bounded floating-IP pool `192.168.100.10`–`192.168.100.14`.
- Scoped forwarding/NAT only between `kolla-nat` and the existing Wi-Fi interface; preserve the default route through `192.168.1.1` and do not expose management services.

This path supplies outbound DNS/internet and floating-IP access through `mgmt-01`. Operators can SSH to the VM using `mgmt-01` as the reviewed ProxyJump path. The #159 implementation applies the scoped NAT/forwarding service; #157 applied no host changes. OVN reports its router HA attribute as enabled, but one network node provides no failover or HA claim.

## Safety and acceptance interfaces

- #158 must provide a current-compute-only playbook, re-enable libvirt deliberately, verify `nova-compute` enabled/up, and preserve controller and host audits.
- #159 must verify image checksums, keep private keys outside Git, create bounded resources idempotently, and prove the NAT/external path before VM creation.
- #160 implements ACTIVE status, console/boot, DHCP, metadata, SSH-key access, DNS/external connectivity, VM reboot, and compute-service recovery without host shutdown; the tested VM remains running.
- Every stage must retain Wi-Fi recovery and management VLAN addresses, avoid planned hosts, and document rollback. No Ceph, live-migration, HA, or production-readiness claim is implied.
