# MikroTik switching environment

This document records the discovery and initial management bootstrap for [epic #4](https://github.com/lucianhanga/h0me-cl0ud/issues/4), completed in [#44 — Discover and prepare the CRS326 for Ansible management](https://github.com/lucianhanga/h0me-cl0ud/issues/44). VLAN automation is tracked separately in [#37](https://github.com/lucianhanga/h0me-cl0ud/issues/37). Serial-console validation is deferred to [#81](https://github.com/lucianhanga/h0me-cl0ud/issues/81) as technical debt.

The initial environment is one switch. It does not provide a redundant fabric or production-grade availability.

![Complete MikroTik lab connection map showing the development laptop on ether1, FRITZ!Box upstream on ether24, five wired host links with VLAN assignments, separate dashed Wi-Fi/OOB recovery paths, and disabled or reserved switch ports.](images/mikrotik-switch-connections.svg)

Solid lines are physical Ethernet links into `sw-01`; dashed lines are Wi-Fi/OOB recovery paths through the FRITZ!Box. Host Wi-Fi/OOB paths use the FRITZ!Box directly and do not pass through the MikroTik. Host default routes remain on Wi-Fi, while the wired VLANs carry their assigned lab traffic.

The detailed implementation design is recorded in [CRS326 Layer 2 VLAN design](superpowers/specs/2026-12-09-mikrotik-switch-vlan-design.md).

## Validated hardware and initial state

The switch identifies as a MikroTik `CRS326-24G-2S+` running RouterOS `7.20.7 (long-term)`. The [official CRS326-24G-2S+RM manual](https://help.mikrotik.com/docs/spaces/UM/pages/17956889/CRS326-24G-2S+RM) describes:

- 24 1G RJ45 Ethernet ports and two 10G SFP+ cages;
- dual-boot RouterOS/SwOS, with RouterOS as the default; and
- an RJ45 serial console using 115200 bit/s, 8 data bits, no parity, and 1 stop bit.

Discovery on 2026-12-02 confirmed the factory-default configuration:

- identity `MikroTik` and address `192.168.88.1/24` on `bridge`;
- all Ethernet and SFP+ ports in one hardware-offloaded bridge;
- `vlan-filtering=no`, PVID 1, and `frame-types=admit-all` on the bridge ports;
- no static bridge VLAN-table entries;
- only the `admin` account, in the `full` group; and
- default FTP, SSH, Telnet, WebFig, WinBox, API, and API-SSL services. API-SSL had no certificate, and WebFig SSL was disabled.

The development machine's direct management link was confirmed on `ether1` at 1 Gbps. `ether2` had no link. Use RouterOS-reported interface names and live link state rather than inferring numbering from the front-panel position.

Do not commit serial numbers, MAC addresses, host-key fingerprints, software IDs, or other hardware identifiers discovered during this work.

## Safety and recovery rules

- Keep the FRITZ!Box and mini-PCs disconnected during initial discovery. Do not connect the temporary direct management link to another network.
- Do not reset the switch, use Netinstall, change the boot OS, or upgrade firmware as part of discovery.
- Preserve stable RouterOS interface `default-name` values. Use comments for functional roles rather than renaming physical interfaces, which can complicate configuration import.
- Never assign the same IP subnet to Wi-Fi/OOB and a wired management VLAN on one host. VLAN tagging does not prevent route ambiguity and ARP failures; each management path needs a distinct layer 3 subnet. VLAN 10 therefore uses `192.168.10.0/24`, separate from the Wi-Fi `192.168.1.0/24` network.
- No USB-to-serial adapter was available during #44, so serial recovery remains unvalidated and is tracked in #81. Direct Ethernet, key-based SSH, WinBox, Safe Mode, and private backups are available but are not equivalent to serial recovery.
- Use RouterOS Safe Mode for manual configuration stages where practical, in small batches below its 100-action history limit. See [Configuration Management](https://help.mikrotik.com/docs/spaces/ROS/pages/328155/Configuration+Management).
- Do not enable bridge VLAN filtering until management access and the complete VLAN table have been verified and #81 is complete or the user has explicitly accepted the remaining recovery risk.
- Do not change host networking or contact planned hosts.

## Direct initial connection

For a switch confirmed to be at factory defaults:

1. Connect the administration machine directly to a known Ethernet port.
2. Identify the local Ethernet interface and its state without recording its hardware address.
3. If no DHCP address arrives, add a temporary address on the direct link. On the current macOS development machine the interface was `en9`:

   ```bash
   sudo ifconfig en9 inet 192.168.88.2 netmask 255.255.255.0 alias
   ping -c 2 192.168.88.1
   ```

   Substitute the actual interface on another machine. The alias does not change Wi-Fi or the default gateway.
4. When an adapter is available for #81, connect an appropriate RJ45 serial console cable and USB-to-serial adapter to the CONSOLE port. CONSOLE is serial, not Ethernet.

A self-assigned `169.254.x.x` address indicates a link without DHCP; it does not prove that the switch uses `192.168.88.1`.

## Private configuration export

The initial text export was created without `show-sensitive` and downloaded with mode `0600` into a Git-ignored plan workspace. Exports are now stored in the persistent `~/private/h0me-cl0ud/recovery/` directory and are never committed.

The equivalent RouterOS command is:

```text
/export file=h0me-before-YYYYMMDD-HHMMSS
```

Download it through the authenticated SSH connection into the persistent recovery directory, with restrictive local permissions:

```bash
umask 077
mkdir -p "$HOME/private/h0me-cl0ud/recovery"
scp -o ControlPath=/tmp/h0me-sw01-ssh h0me-admin@192.168.88.1:h0me-before-YYYYMMDD-HHMMSS.rsc "$HOME/private/h0me-cl0ud/recovery/"
chmod 600 "$HOME/private/h0me-cl0ud/recovery/h0me-before-YYYYMMDD-HHMMSS.rsc"
```

Do not print the export into tickets or conversation logs.

An AES-encrypted binary backup was also created and downloaded with mode `0600`. Its generated recovery password is stored in the macOS Keychain under service `h0me-cl0ud-sw01-backup`; it is not stored in Git or `.env`. Binary backups contain sensitive configuration and hardware identifiers and are intended for the same device and RouterOS version, not portable configuration. Restoration requires explicit authorization and may reboot the switch. See [Backup](https://help.mikrotik.com/docs/spaces/ROS/pages/40992852/Backup).

## Authenticated command channel

The administrator changed the default password interactively with RouterOS `/password` and verified the new password in a separate SSH session. The password was not written to the repository or shared with the automation session.

For subsequent read-only commands, the administrator opened an SSH master connection manually. This lets the automation session reuse authentication without receiving the password.

First prepare a private known-hosts file. On the physically confirmed direct connection, accept only the initially presented key; later key changes require investigation rather than automatic replacement:

```bash
mkdir -p "$HOME/private/h0me-cl0ud/known-hosts"
chmod 700 "$HOME/private/h0me-cl0ud/known-hosts"
ssh -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$HOME/private/h0me-cl0ud/known-hosts/routeros" h0me-admin@192.168.88.1
chmod 600 "$HOME/private/h0me-cl0ud/known-hosts/routeros"
```

Then open the master connection and leave its terminal open:

```bash
ssh -M -N -S /tmp/h0me-sw01-ssh -o ControlPersist=600 -o UserKnownHostsFile="$HOME/private/h0me-cl0ud/known-hosts/routeros" -o StrictHostKeyChecking=yes h0me-admin@192.168.88.1
```

A short socket path such as `/tmp/h0me-sw01-ssh` avoids the macOS Unix-domain socket length limit. Do not use `StrictHostKeyChecking=no` or `UserKnownHostsFile=/dev/null`.

Check and reuse the connection with `BatchMode=yes`, so an absent or expired master fails instead of prompting the automation session for a password:

```bash
ssh -S /tmp/h0me-sw01-ssh -O check h0me-admin@192.168.88.1
ssh -S /tmp/h0me-sw01-ssh -o BatchMode=yes h0me-admin@192.168.88.1 '/system/resource/print'
```

The control socket is temporary authentication material. Do not copy it into Git or share it.

## SSH public-key authentication

The existing `~/.ssh/h0me_cloud_admin.pub` Ed25519 public key was imported for `admin`. A `.pub` file is a public key, not an SSH certificate.

The public key was uploaded through the authenticated channel and imported with:

```text
/user/ssh-keys/import public-key-file=h0me_cloud_admin.pub user=admin
```

The temporary uploaded public-key file was removed afterward. The private key was not uploaded, printed, copied into the workspace, or exposed to the automation session; only the local OpenSSH client used it for authentication.

Key-only authentication was first verified for `admin`. The current equivalent verification command for `h0me-admin` is:

```bash
ssh -i ~/.ssh/h0me_cloud_admin -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$HOME/private/h0me-cl0ud/known-hosts/routeros" h0me-admin@192.168.88.1 '/system/identity/print'
```

RouterOS strong SSH cryptography was then enabled and key-only authentication was verified again:

```text
/ip/ssh/set strong-crypto=yes
```

The current `/ip/ssh/print` output reports `always-allow-password-login=no`. With RouterOS's default `password-authentication=yes-if-no-key` behavior, importing a public key for a user normally disables password login for that user. The same public key was subsequently imported for the new full administrator `h0me-admin`, key-only access was verified, and the default `admin` account was disabled. Use `h0me-admin` for current administrative access. See [SSH](https://help.mikrotik.com/docs/spaces/ROS/pages/132350014/SSH).

## Validated Ansible API-SSL access

The dedicated `h0me-ansible` account belongs to the custom `h0me-switch` group, which grants only `read`, `write`, and `api` policies. It does not grant SSH, WinBox, WebFig, reboot, firewall-policy, sensitive-data, or other administrative privileges.

API-SSL listens on TCP 8729 with certificate `sw-01-api-v4`. The certificate contains SANs for `192.168.88.1`, `192.168.10.2`, `sw-01`, and the retired transition address `192.168.1.209`; the local CA and server certificate include subject and authority key identifiers required by strict TLS clients. The CA private key and server private key remain in protected private storage outside Git. The public CA certificate used for validation is stored at `~/private/h0me-cl0ud/certificates/ca-v2.crt`.

Both direct `librouteros` authentication and a read-only Ansible `community.routeros.api_info` query passed with TLS certificate and hostname validation. The API password is stored in the macOS Keychain under service `h0me-cl0ud-sw01-api` and read only into the process environment. It is not stored in Git or `.env`.

The development machine has `community.routeros` 3.23.0 and `librouteros` 3.2.1 installed. The Ansible implementation in #37 must declare these versions and reuse the validated CA, account, and runtime-secret model. Plaintext API on TCP 8728 and anonymous Diffie-Hellman TLS are prohibited.

## Secured service state

After validating replacement access, FTP, Telnet, WebFig HTTP, and plaintext API were disabled. WebFig SSL remains disabled. SSH, WinBox, and validated API-SSL remain enabled. No firewall rules were changed.

The old API certificate was removed after `sw-01-api-v4` passed authenticated validation. The temporary uploaded public keys, certificates, and private-key files were removed from RouterOS after import.

## Assigned port map

Physical interface names remain unchanged. Functional roles are recorded as comments:

| Port | Assigned role | State during bootstrap |
| --- | --- | --- |
| `ether1` | Development management and validated discovery link | Connected at 1 Gbps |
| `ether2` | `mgmt-01` | Connected for wired management |
| `ether9` | `cmp-01` | Assigned for compute networking |
| `ether17` | `ceph-01` | Assigned for storage networking |
| `ether18` | `ceph-02` | Connected and validated for storage networking |
| `ether19` | `ceph-03` | Connected and validated for storage networking |
| `ether24` | FRITZ!Box uplink | Connected and validated with static upstream |
| `ether5`–`ether8`, `ether10`–`ether16`, `ether20`–`ether23` | Unassigned | Disabled until assigned |
| `sfp-sfpplus1`, `sfp-sfpplus2` | Reserved for future capacity/topology work | No configuration performed |

The host links on `ether2`, `ether9`, `ether17`, `ether18`, and `ether19` are connected and validated. `ether24` is connected to the FRITZ!Box and validated with the static upstream address `192.168.1.209/24`, gateway and DNS `192.168.1.1`. Planned hosts must not be contacted.

## Bootstrap outcome and deferred recovery work

Issue #44 is closed with secure administration, restricted API automation, private text and encrypted binary backups, service hardening, and the assigned port map complete. Serial recovery is explicitly deferred to #81 because no USB-to-serial adapter is available. That ticket is tracked as technical debt in project #20.

No VLAN, host-network, routing, firewall, firmware, or boot-OS changes were made during the discovery and management bootstrap. Enabling VLAN filtering requires the safety checks in #37 and completion of #81 or explicit user acceptance of the recovery risk.

## Layer 2 VLAN configuration

Issue #37 introduces declarative switch management through `ansible/playbooks/switches.yml` and the `routeros_switch` role. The switch is in the separate `switches` inventory group and is never included in the bare-metal `current` group. The role uses `community.routeros` 3.23.0 and `librouteros` 3.2.1 over validated API-SSL, with the password supplied only through the runtime environment.

| VLAN | Purpose | Tagged ports | Untagged ports |
| --- | --- | --- | --- |
| 10 | Management and metrics | `bridge`, `ether2`–`ether23` | `ether24` |
| 20 | Tenant overlay | `ether2`, `ether9`–`ether16` | None |
| 30 | Storage client | `ether9`–`ether23` | None |
| 40 | Storage cluster | `ether17`–`ether23` | None |
| 50 | Compute migration | `ether9`–`ether16` | None |

The management address is `192.168.10.2/24` on `vlan10`, with the secondary static upstream address `192.168.1.209/24` on the same interface rather than directly on the bridge-slave `ether24`. The default gateway and DNS server are `192.168.1.1`. The bridge CPU port (`bridge`) is a **tagged** VLAN 10 member, as required for a VLAN interface on a VLAN-filtering bridge; `ether24` is the untagged VLAN 10 management and FRITZ!Box upstream port. See [MikroTik bridge VLAN filtering](https://help.mikrotik.com/docs/spaces/ROS/pages/328068/Bridging+and+Switching#BridgeVLANFiltering). The independent OOB address `192.168.88.1/24` remains on physical `ether1`, which is removed from the VLAN bridge. The factory DHCP client and server are disabled. `ether3`–`ether8`, `ether10`–`ether16`, and `ether20`–`ether23` are disabled pending future assignments. Both SFP+ interfaces are also disabled.

The role defaults to `routeros_switch_enable_vlan_filtering: false`. Filtering is enabled only with an explicit variable after recovery approval. Preparatory and enabled runs must both be idempotent, and read-back assertions run only after real applies so check mode never mistakes current state for simulated future state.

The current validated configuration has bridge VLAN filtering enabled. `ether1` OOB management and API-SSL remain available independently of filtering. The `192.168.10.2` management path requires an untagged VLAN 10 connection on `ether24` or a tagged VLAN 10 host connection; it is not expected to work through `ether1`.

## Validated host integration

The current hosts were configured through separate role branches and retain their Wi-Fi default routes for internet and recovery. The switch uses its static FRITZ!Box upstream for gateway and DNS reachability.

| Host | Switch port | Wired assignments |
| --- | --- | --- |
| `mgmt-01` | `ether2` | VLAN 10: `192.168.10.11/24`; VLAN 20: `192.168.20.11/24` |
| `cmp-01` | `ether9` | VLAN 10: `192.168.10.12/24`; VLAN 20: `192.168.20.211/24`; VLAN 30: `192.168.30.211/24`; VLAN 50: `192.168.50.211/24` |
| `ceph-01` | `ether17` | VLAN 10: `192.168.10.13/24`; VLAN 30: `192.168.30.212/24`; VLAN 40: `192.168.40.212/24` |
| `ceph-02` | `ether18` | VLAN 10: `192.168.10.14/24`; VLAN 30: `192.168.30.213/24`; VLAN 40: `192.168.40.213/24` |
| `ceph-03` | `ether19` | VLAN 10: `192.168.10.15/24`; VLAN 30: `192.168.30.214/24`; VLAN 40: `192.168.40.214/24` |

Validation completed:

- Switch and host playbooks report zero changes on repeated runs.
- `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03` reach `192.168.10.2` through VLAN 10.
- API-SSL at `192.168.10.2:8729` passes CA and IP SAN verification from `cmp-01`.
- `cmp-01` reaches all three Ceph hosts through storage-client VLAN 30, and each Ceph host reaches `cmp-01`.
- `mgmt-01` reaches `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03` through management VLAN 10.
- `cmp-01` has no `enp1s0.40` interface, and RouterOS restricts VLAN 40 to `ether17`–`ether23`.
- All hosts retain their Wi-Fi addresses and default routes.

Issue #87 moved VLAN 10 from the home-LAN subnet to dedicated `192.168.10.0/24` after the overlapping Wi-Fi and wired connected routes caused ARP and OOB failures. Do not repeat that overlap: each host's Wi-Fi/OOB and wired management paths must use different subnets. The new assignments do not change the Wi-Fi address ledger or require FRITZ!Box address reservations. The FRITZ!Box upstream was validated on 2026-12-19: `ether24` reports `link-ok` at 1 Gbps full-duplex, the switch reaches `192.168.1.1` and `1.1.1.1` with zero packet loss, resolves `example.com`, and accepts verified management access on `192.168.1.209`. Repeated upstream applies report zero changes.

## Complete IP, network, and VLAN summary

### Networks

| Network | VLAN | Subnet | Purpose |
| --- | --- | --- | --- |
| Wi-Fi/home LAN | Untagged Wi-Fi | `192.168.1.0/24` | Host internet access and Wi-Fi/OOB recovery |
| Switch OOB | Outside the bridge | `192.168.88.0/24` | Independent direct management on `ether1` |
| Management | 10 | `192.168.10.0/24` | Switch and wired host management, future management services |
| Tenant overlay | 20 | `192.168.20.0/24` | Compute tenant traffic |
| Storage client | 30 | `192.168.30.0/24` | Compute-to-Ceph traffic |
| Storage cluster | 40 | `192.168.40.0/24` | Ceph replication, recovery, and backfill |
| Compute migration | 50 | `192.168.50.0/24` | VM memory and state transfer |

### Devices and hosts

| Device | Switch port | Wi-Fi/OOB IPv4 | Wired VLAN and IPv4 assignments |
| --- | --- | --- | --- |
| `sw-01` | `ether1` OOB and `ether24` management | `192.168.88.1/24` on `ether1` | VLAN 10: `192.168.10.2/24` on `vlan10` |
| `mgmt-01` | `ether2` | `192.168.1.208/24` | VLAN 10: `192.168.10.11/24`; VLAN 20: `192.168.20.11/24` |
| `cmp-01` | `ether9` | `192.168.1.202/24` | VLAN 10: `192.168.10.12/24`; VLAN 20: `192.168.20.211/24`; VLAN 30: `192.168.30.211/24`; VLAN 50: `192.168.50.211/24` |
| `ceph-01` | `ether17` | `192.168.1.204/24` | VLAN 10: `192.168.10.13/24`; VLAN 30: `192.168.30.212/24`; VLAN 40: `192.168.40.212/24` |
| `ceph-02` | `ether18` | `192.168.1.205/24` | VLAN 10: `192.168.10.14/24`; VLAN 30: `192.168.30.213/24`; VLAN 40: `192.168.40.213/24` |
| `ceph-03` | `ether19` | `192.168.1.207/24` | VLAN 10: `192.168.10.15/24`; VLAN 30: `192.168.30.214/24`; VLAN 40: `192.168.40.214/24` |

All host default routes remain on Wi-Fi. The wired role subnets have no default gateway in this increment. Only the switch has a configured FRITZ!Box upstream; no wired host VLAN receives internet access implicitly.

## Repeatable offline validation

Use [Offline wired-network validation](network-validation.md) for the read-only #41 audit command, current results, and isolation-test limitations. It verifies the host and switch state without requiring a FRITZ!Box or internet connection on the CRS326.

## Backup and recovery validation

Use [Switch backup and recovery](switch-backup-recovery.md) for repeatable private exports, encrypted binary backups, import dry-runs, retention, and the explicitly authorized restore procedure. The #42 validation made no restore, reset, or reboot.
