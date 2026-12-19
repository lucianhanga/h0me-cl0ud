# Wired-network and upstream validation

Issue #41 provides the read-only audit for the initial offline single-switch network. The switch now has a separately validated static FRITZ!Box upstream. Host wired interfaces still receive no implicit gateway, so their internet and recovery access remains on Wi-Fi/OOB.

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
- preservation of OOB and validated management addresses, including the reviewed static upstream when enabled;
- disabled unassigned interfaces; and
- the intended offline or upstream route state without silently adding a default route.

The static FRITZ!Box upstream is configured separately by `switch-upstream.yml`. Its default is `routeros_switch_require_offline: false` because the reviewed upstream now exists; an offline-only audit must set the requirement back to true explicitly.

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

## FRITZ!Box upstream validation

The focused playbook assigns `192.168.1.209/24` on `vlan10`, adds the default route through `192.168.1.1`, and configures that address as the DNS server. It preserves management at `192.168.10.2/24` and independent OOB at `192.168.88.1/24`. Repeated applies report zero changes.

Start the API-SSL tunnel through `cmp-01` and leave it running:

```bash
ssh -N -L 18729:192.168.10.2:8729 \
  -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.202
```

In another shell, from the repository root:

```bash
H0ME_ANSIBLE_PASSWORD=$(security find-generic-password -s h0me-cl0ud-sw01-api -w) \
  ruby script/with-local-env.rb ansible-playbook ansible/playbooks/switch-upstream.yml
```

The API connection uses the pinned `community.routeros` collection, the existing CA certificate, and an explicit IP-SAN verification for `192.168.10.2`. The hostname check inside `librouteros` is disabled only for the `127.0.0.1` tunnel endpoint; it is not a blanket CA or certificate bypass.

On 2026-12-19, the playbook reported zero changes on its second run. `ether24` was `link-ok` at 1 Gbps full-duplex, gateway and `1.1.1.1` pings had zero loss, and `example.com` resolved and responded with zero loss. Direct SSH management through `192.168.1.209` also passed with the dedicated host-key store.

## Isolation-test limitation

Do not use `ping -I MANAGEMENT_VLAN OTHER_SUBNET_ADDRESS` as proof of VLAN isolation. Linux weak-host and ARP behavior can answer for another local address through the management VLAN, producing a misleading successful ping without any switch VLAN leak.

This audit therefore uses negative control-plane checks: unauthorized host VLAN interfaces must be absent, and the RouterOS VLAN table must contain only the declared memberships. It does not inject raw 802.1Q frames or claim to prove every possible data-plane attack path.

Tenant overlay and migration currently have one compute endpoint, so no second-endpoint traffic test is available. Serial recovery remains tracked in #81. The static upstream and its gateway, internet, and DNS checks are now verified.
