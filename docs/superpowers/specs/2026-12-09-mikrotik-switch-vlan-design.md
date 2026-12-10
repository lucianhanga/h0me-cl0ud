# CRS326 Layer 2 VLAN design

## Intent

Issue #37 converts `sw-01` from the factory flat bridge into a single-switch, Layer 2 VLAN environment managed by Ansible. It does not configure host interfaces, routing, inter-VLAN firewalling, gateways, firmware, or high availability.

## Current state and constraints

- RouterOS 7.20.7, secured `h0me-admin` SSH and restricted `h0me-ansible` API-SSL access.
- Current management is `192.168.88.1/24` on `bridge`; the new management address will be `192.168.10.2/24` on VLAN 10.
- `ether1` is the connected development-management port. `ether2`, `ether3`, `ether4`, and `ether24` are assigned but disconnected.
- Private text and encrypted binary backups exist. Serial recovery is unvalidated and tracked in #81.
- Bridge VLAN filtering remains disabled unless explicitly enabled after the recovery gate is satisfied.

## Approach considered

Use `community.routeros.api_modify` over validated TLS for declarative, idempotent bridge, port, VLAN, management-interface, and address configuration. Raw CLI is retained for recovery only. RouterOS routing is deliberately rejected for this increment because gateway work belongs to epic #6.

## VLAN and subnet plan

| VLAN | Purpose | Subnet | Switch address | Tagged host ports | Untagged ports |
| --- | --- | --- | --- | --- | --- |
| 10 | Management and metrics | `192.168.10.0/24` | `192.168.10.2/24` on `vlan10` | `ether2`–`ether23` | `bridge`, `ether24` |
| 20 | Tenant overlay | `192.168.20.0/24` | None | `ether9`–`ether16` | None |
| 30 | Storage client | `192.168.30.0/24` | None | `ether9`–`ether23` | None |
| 40 | Storage cluster | `192.168.40.0/24` | None | `ether17`–`ether23` | None |
| 50 | Compute migration | `192.168.50.0/24` | None | `ether9`–`ether16` | None |

The FRITZ!Box remains at `192.168.1.1` and connects as an untagged VLAN 10 device on `ether24`. No routing is configured on the switch. Non-management subnets are reserved for the corresponding host tickets and have no switch CPU interface.

**Subnet rule added after #87:** the earlier choice to reuse `192.168.1.0/24` on both Wi-Fi/OOB and VLAN 10 was incorrect. It caused ambiguous connected routes and OOB reachability failures. Never assign an OOB subnet to a wired management VLAN on the same host. VLAN 10 now uses dedicated `192.168.10.0/24`; internet routing to it requires an explicit future gateway design and is not implied by the FRITZ!Box link.

Future wired host addresses are reserved for later issues, not configured here:

- `mgmt-01`: `192.168.10.11/24` on VLAN 10
- `cmp-01`: `192.168.10.12/24` on VLAN 10; `.211` on its role subnets
- `ceph-01`: `192.168.10.13/24` on VLAN 10; `.212` on storage subnets

These assignments do not change the existing Wi-Fi address ledger.

## Port policy

- `ether1`: independent OOB management outside the bridge, retaining `192.168.88.1/24` for direct configuration when the switched network is unreachable.
- `ether2`–`ether8`: management-host trunks; `mgmt-01` currently uses `ether2` with VLAN 10.
- `ether9`–`ether16`: compute-host trunks; `cmp-01` currently uses `ether9` with VLANs 10, 20, 30, and 50.
- `ether17`–`ether23`: Ceph-host trunks; `ceph-01` currently uses `ether17` with VLANs 10, 30, and 40.
- `ether24`: FRITZ!Box internet upstream and management access, PVID 10, untagged-only frames.
- Unassigned range ports and both SFP+ interfaces are disabled but reserved for future Munich-zone devices.
- Every managed bridge port uses ingress filtering. Host trunks use `admit-only-vlan-tagged`; management access ports use `admit-only-untagged-and-priority-tagged`.

## Management migration and legacy cleanup

1. Create `vlan10` on `bridge` and add `192.168.10.2/24` while retaining `192.168.88.1/24` and keeping filtering disabled.
2. Populate all bridge-port and VLAN-table entries before enabling filtering.
3. Disable the factory DHCP client and DHCP server so they cannot assign addresses on the new managed VLANs.
4. Add `192.168.10.14/24` temporarily to the development machine and verify SSH, WinBox, and API-SSL at `192.168.10.2`.
5. Replace the API certificate with one whose SANs include both `192.168.88.1` and `192.168.10.2`, then switch subsequent automation to the new address.
6. Retain `192.168.88.1/24` permanently on the independent `ether1` OOB interface after replacement management succeeds.
7. Enable filtering only in a separate explicitly enabled run after #81 is complete or the user accepts the recovery risk.

## Rollback

Stop on failed management or API verification. Keep the private pre-change exports and encrypted backup. With filtering disabled, restore the legacy address and DHCP state from the reviewed change record; with filtering enabled, use direct `ether1` access and disable filtering before changing anything else. If local recovery fails, restore the same-device encrypted backup using the Keychain recovery password after explicit authorization.

## Verification

- Static configuration tests validate unique VLANs, exact role membership, disabled unused ports, separate switch inventory, and default-off filtering.
- Ansible inventory, syntax, and lint checks pass for all playbooks.
- API check mode is reviewed before mutation.
- Preparatory and final runs are idempotent.
- Read-back confirms PVIDs, tagged/untagged membership, ingress filtering, hardware offload, management address, and disabled legacy DHCP.
- No host or planned-host configuration is changed.
