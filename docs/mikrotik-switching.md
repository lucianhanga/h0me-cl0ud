# MikroTik switching environment

This document records the discovery and initial management bootstrap for [epic #4](https://github.com/lucianhanga/h0me-cl0ud/issues/4), starting with [#44 — Discover and prepare the CRS326 for Ansible management](https://github.com/lucianhanga/h0me-cl0ud/issues/44). VLAN automation is tracked separately in [#37](https://github.com/lucianhanga/h0me-cl0ud/issues/37).

The initial environment is one switch. It does not provide a redundant fabric or production-grade availability.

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
- Keep serial recovery available for management and VLAN changes. The serial console has not yet been validated, so it remains a completion requirement for #44.
- Use RouterOS Safe Mode for manual configuration stages where practical, in small batches below its 100-action history limit. See [Configuration Management](https://help.mikrotik.com/docs/spaces/ROS/pages/328155/Configuration+Management).
- Do not enable bridge VLAN filtering until management access, the complete VLAN table, and recovery have been verified.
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
4. Connect an appropriate RJ45 serial console cable and USB-to-serial adapter to the CONSOLE port. CONSOLE is serial, not Ethernet.

A self-assigned `169.254.x.x` address indicates a link without DHCP; it does not prove that the switch uses `192.168.88.1`.

## Private configuration export

The initial text export was created without `show-sensitive` and downloaded with mode `0600` into the Git-ignored plan workspace. Exports remain local and are never committed.

The equivalent RouterOS command is:

```text
/export file=h0me-before-YYYYMMDD-HHMMSS
```

Download it through the authenticated SSH connection from the repository worktree, with restrictive local permissions:

```bash
umask 077
mkdir -p "$PWD/.superpowers/private"
scp -o ControlPath=/tmp/h0me-sw01-ssh admin@192.168.88.1:h0me-before-YYYYMMDD-HHMMSS.rsc "$PWD/.superpowers/private/"
chmod 600 "$PWD/.superpowers/private/h0me-before-YYYYMMDD-HHMMSS.rsc"
```

Do not print the export into tickets or conversation logs.

An encrypted binary backup is still required. Binary backups contain sensitive configuration and hardware identifiers and are intended for the same device and RouterOS version, not portable configuration. Use an interactively supplied unique encryption password and store the backup privately. See [Backup](https://help.mikrotik.com/docs/spaces/ROS/pages/40992852/Backup).

## Authenticated command channel

The administrator changed the default password interactively with RouterOS `/password` and verified the new password in a separate SSH session. The password was not written to the repository or shared with the automation session.

For subsequent read-only commands, the administrator opened an SSH master connection manually. This lets the automation session reuse authentication without receiving the password.

First prepare a private known-hosts file. On the physically confirmed direct connection, accept only the initially presented key; later key changes require investigation rather than automatic replacement:

```bash
mkdir -p "$HOME/.ssh/h0me-sw01"
chmod 700 "$HOME/.ssh/h0me-sw01"
ssh -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$HOME/.ssh/h0me-sw01/known_hosts" admin@192.168.88.1
chmod 600 "$HOME/.ssh/h0me-sw01/known_hosts"
```

Then open the master connection and leave its terminal open:

```bash
ssh -M -N -S /tmp/h0me-sw01-ssh -o ControlPersist=600 -o UserKnownHostsFile="$HOME/.ssh/h0me-sw01/known_hosts" -o StrictHostKeyChecking=yes admin@192.168.88.1
```

A short socket path such as `/tmp/h0me-sw01-ssh` avoids the macOS Unix-domain socket length limit. Do not use `StrictHostKeyChecking=no` or `UserKnownHostsFile=/dev/null`.

Check and reuse the connection with `BatchMode=yes`, so an absent or expired master fails instead of prompting the automation session for a password:

```bash
ssh -S /tmp/h0me-sw01-ssh -O check admin@192.168.88.1
ssh -S /tmp/h0me-sw01-ssh -o BatchMode=yes admin@192.168.88.1 '/system/resource/print'
```

The control socket is temporary authentication material. Do not copy it into Git or share it.

## SSH public-key authentication

The existing `~/.ssh/h0me_cloud_admin.pub` Ed25519 public key was imported for `admin`. A `.pub` file is a public key, not an SSH certificate.

The public key was uploaded through the authenticated channel and imported with:

```text
/user/ssh-keys/import public-key-file=h0me_cloud_admin.pub user=admin
```

The temporary uploaded public-key file was removed afterward. The private key was not uploaded, printed, copied into the workspace, or exposed to the automation session; only the local OpenSSH client used it for authentication.

Key-only authentication was verified using:

```bash
ssh -i ~/.ssh/h0me_cloud_admin -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$HOME/.ssh/h0me-sw01/known_hosts" admin@192.168.88.1 '/system/identity/print'
```

RouterOS strong SSH cryptography was then enabled and key-only authentication was verified again:

```text
/ip/ssh/set strong-crypto=yes
```

The current `/ip/ssh/print` output reports `always-allow-password-login=no`. With RouterOS's default `password-authentication=yes-if-no-key` behavior, importing a public key for `admin` normally disables password login for that user. Post-import password authentication was not verified and must not be relied on as a recovery path. Keep the authenticated master and key-based access available until replacement administrative and serial recovery have both been verified. See [SSH](https://help.mikrotik.com/docs/spaces/ROS/pages/132350014/SSH).

## Ansible management direction

Normal switch management will use the pinned `community.routeros` collection through RouterOS API-SSL on TCP 8729 with certificate and hostname validation. Plaintext API on TCP 8728 and anonymous Diffie-Hellman TLS must not be used.

SSH public-key authentication and RouterOS API authentication are separate. `community.routeros` API modules require an API username and password; the password must be generated interactively, stored outside Git, and supplied at runtime without appearing in logs. Never store it in `.env`.

The development machine has `community.routeros` 3.23.0 and `librouteros` 3.2.1 installed. The dependency versions must be declared in the Ansible implementation so another administration machine can reproduce the environment.

## Remaining bootstrap work

Issue #44 remains open until all of these are complete:

- validate the serial console and document its recovery procedure;
- create and download an encrypted binary backup;
- create and verify a replacement administrative account before changing default-account access;
- create a dedicated, least-privilege Ansible automation account and protect its API password;
- configure API-SSL with a certificate and CA trust that pass validation;
- verify the development environment can perform read-only API discovery through the secured endpoint;
- restrict unneeded management services only after replacement access is verified, without changing firewall rules in this ticket; and
- record the actual port map and sanitized handoff required by #37.

No VLAN, host-network, routing, firewall, firmware, or boot-OS changes were made during the documented discovery and SSH bootstrap.
