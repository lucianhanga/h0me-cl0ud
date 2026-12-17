# Offline wired-network validation

Issue #41 provides a read-only audit for the initial single-switch network while the CRS326 has no FRITZ!Box or internet connection. Host internet access remains entirely on Wi-Fi/OOB.

## Run the audit

From `ansible/`, with the RouterOS API password and host SSH key available:

```bash
export H0ME_ANSIBLE_PASSWORD
ansible-playbook playbooks/network-audit.yml --private-key ~/.ssh/h0me_cloud_admin
```

The playbook targets only `current` hosts and switch inventory entries whose `deployment_status` is `current`. It never targets planned hosts and contains no configuration-changing commands.

## Host checks

For `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03`, the audit verifies:

- exactly one IPv4 default route in the main routing table, through the expected Wi-Fi interface and `192.168.1.1`;
- exact IPv4 address sets on every assigned wired VLAN interface;
- switch management at `192.168.10.2`;
- management connectivity from `mgmt-01` to `192.168.10.12`, `192.168.10.13`, `192.168.10.14`, and `192.168.10.15`;
- storage-client connectivity from `192.168.30.211` to `192.168.30.212`, `192.168.30.213`, and `192.168.30.214`, and from each storage host back to the compute host;
- no `enp2s0.30` interface on `mgmt-01`; and
- no `enp1s0.40` interface on `cmp-01`.

## RouterOS checks

The API-SSL audit verifies:

- bridge VLAN filtering and hardware-offloaded active bridge ports;
- exact PVID, frame-type, ingress-filtering, and VLAN membership settings, including the tagged `bridge` CPU port for VLAN 10 management;
- management at `192.168.10.2/24` and independent OOB at `192.168.88.1/24`;
- removal of the retired `192.168.1.209/24` management address;
- disabled unassigned interfaces; and
- no `0.0.0.0/0` route while `routeros_switch_require_offline=true`.

If a future gateway intentionally adds a switch default route, review and change that offline requirement rather than weakening the assertion.

## Validated result

The audit passed on 2026-12-17 with zero changes:

| Target | Result |
| --- | --- |
| `mgmt-01` | PASS |
| `cmp-01` | PASS |
| `ceph-01` | PASS |
| `ceph-02` | PASS |
| `ceph-03` | PASS |
| `sw-01` | PASS |

## Isolation-test limitation

Do not use `ping -I MANAGEMENT_VLAN OTHER_SUBNET_ADDRESS` as proof of VLAN isolation. Linux weak-host and ARP behavior can answer for another local address through the management VLAN, producing a misleading successful ping without any switch VLAN leak.

This audit therefore uses negative control-plane checks: unauthorized host VLAN interfaces must be absent, and the RouterOS VLAN table must contain only the declared memberships. It does not inject raw 802.1Q frames or claim to prove every possible data-plane attack path.

Tenant overlay and migration currently have one compute endpoint, so no second-endpoint traffic test is available. Serial recovery remains tracked in #81, and upstream internet testing remains blocked until the FRITZ!Box is connected.
