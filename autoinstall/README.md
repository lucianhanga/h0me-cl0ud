# Headless Ubuntu Server provisioning

This guide creates a keyboard-free Ubuntu Server 24.04 LTS installation using two USB drives:

- an **unattended installer USB** with `autoinstall` in its GRUB kernel command line; and
- a **NoCloud seed USB** labelled `CIDATA`, containing the host-specific `user-data` and `meta-data` files.

The installation creates the `cloudadmin` account, enables SSH public-key authentication and passwordless sudo, installs administration packages, and configures static Wi-Fi addressing for simulated out-of-band access. Wi-Fi is the only network configured during installation and in the installed system. Wired interfaces remain unconfigured until their VLANs are assigned through Ansible.

> **Hardware status:** Unattended GRUB boot, automatic continuation without a keyboard, post-install Wi-Fi, SSH, and host verification have been validated on the laboratory mini-PC. Monitoring is not part of autoinstall; it is applied afterward through Ansible and verified separately on each current host.
>
> **Data-loss warning:** The automatic installation erases and repartitions the host's single internal disk. Creating either USB also erases the selected USB device. Always verify device names before writing or formatting.

## Provisioning at a glance

![Headless Ubuntu provisioning flow: the ISO becomes an unattended installer USB, host values and the address ledger are validated into a CIDATA seed, and both USB drives plus FRITZ!Box Wi-Fi produce an installed mini-PC with static Wi-Fi and cloudadmin SSH access.](../docs/images/autoinstall-flow.svg)

The installer applies the static Wi-Fi configuration before downloading packages. The installed host retains that same Wi-Fi-only configuration.

## Before you begin

You need:

- two USB flash drives: one for the Ubuntu installer and a smaller one for `CIDATA`;
- the official [Ubuntu Server 24.04 LTS AMD64 installer](https://releases.ubuntu.com/24.04/), or an existing bootable installer USB;
- a monitor for visual status checks, but no keyboard;
- FRITZ!Box Wi-Fi access during installation; and
- an SSH key, local recovery password, Wi-Fi credentials, and a static address for the host.

Run repository commands from the repository root. Local working files belong under `autoinstall/hosts/`, which is Git-ignored. **Never commit customized `user-data`, recovery-password hashes, private keys, or Wi-Fi credentials.**

The idempotent `ruby script/bootstrap-local.rb` setup links this path to `~/private/h0me-cl0ud/autoinstall/hosts/` and creates the private `~/private/h0me-cl0ud/autoinstall/dongles.yml` assignment file. Installer images, GRUB files, and logs remain in that persistent archive rather than disposable worktrees. Setup never writes a dongle or host disk. See [Local development environment](../docs/local-development-environment.md) for fresh startup, migration, and private-data backup.

## 1. Prepare the host configuration

The examples below provision `mgmt-01`. Repeat them with a unique hostname, instance ID, and address for each additional host.

### 1.1 Create private working copies

```bash
mkdir -p autoinstall/hosts/mgmt-01
install -m 600 autoinstall/user-data autoinstall/hosts/mgmt-01/user-data
install -m 600 autoinstall/meta-data autoinstall/hosts/mgmt-01/meta-data
```

On Linux, `install` is available from GNU coreutils. On macOS, the command above is also supported.

### 1.2 Supply host and credential placeholders

Edit the copies, not the checked-in templates:

```bash
nano autoinstall/hosts/mgmt-01/user-data
nano autoinstall/hosts/mgmt-01/meta-data
```

| Placeholder | Where it appears | Value to supply |
| --- | --- | --- |
| `REPLACE_WITH_UNIQUE_HOST_INSTANCE_ID` | `meta-data` | A unique, stable identifier for this installation. For `mgmt-01`, use `h0me-cl0ud-mgmt-01-001`. Changing it later makes cloud-init treat the system as a new instance. |
| `REPLACE_WITH_HOSTNAME` | Both files | The same short hostname in both files: `mgmt-01`, `mgmt-02`, `cmp-01`, `cmp-02`, `ceph-01`, `ceph-02`, or `ceph-03`. |
| `REPLACE_WITH_STATIC_IPV4_ADDRESS` | `user-data` | The static Wi-Fi IPv4 address without a prefix, such as `192.168.1.208`. The template appends `/24` and uses `192.168.1.1` for the gateway and DNS. |
| `REPLACE_WITH_WIFI_INTERFACE` | `user-data` | Leave this placeholder unchanged. The first early command detects exactly one wireless device and renders its name into `/autoinstall.yaml` before Subiquity applies Netplan. Zero or multiple wireless devices stop with a clear error. Wi-Fi with the `networkd` backend must still be named directly; wildcard `match:` rules are not supported. |
| `REPLACE_WITH_REAL_SHA512_CRYPT_PASSWORD_HASH` | `user-data` | The complete SHA-512-crypt hash, including one leading `$6$`. Do not paste the plaintext recovery password. |
| `REPLACE_WITH_YOUR_REAL_PUBLIC_KEY` | `user-data` | Only the long base64 key material from `~/.ssh/h0me_cloud_admin.pub`, or replace the entire list item with the complete public-key line. Never use the private key. |
| `REPLACE_WITH_FRITZBOX_WIFI_SSID` | `user-data` | The exact, case-sensitive Wi-Fi name. Keep the surrounding double quotes. |
| `REPLACE_WITH_FRITZBOX_WIFI_PASSWORD` | `user-data` | The WPA passphrase, not the FRITZ!Box administrator password. Escape embedded double quotes and backslashes for YAML. |

For `mgmt-01`, the completed `meta-data` is:

```yaml
instance-id: h0me-cl0ud-mgmt-01-001
local-hostname: mgmt-01
```

The recovery-password line must have exactly one `$6$` prefix:

```yaml
password: '$6$generated-salt$generated-hash'
```

Generate the hash interactively so the plaintext password does not enter shell history.

macOS with OpenSSL:

```bash
openssl passwd -6
```

Ubuntu with the `whois` package installed:

```bash
mkpasswd -m sha-512
```

If the SSH key does not exist, create it and display only its public half:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/h0me_cloud_admin -C cloudadmin
cat ~/.ssh/h0me_cloud_admin.pub
```

A completed authorized-key entry has this form:

```yaml
- 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI...full-key... cloudadmin'
```

### 1.3 Validate before writing USB media

`address-ledger.yml` is the record of host instance IDs and assigned addresses. Keep it updated whenever an assignment changes. Wireless device names are intentionally absent: the installer detects the single wireless device at runtime instead of relying on model-specific names such as `wlp3s0` or `wlp2s0`.

```bash
autoinstall/validate.rb autoinstall/hosts/mgmt-01
```

The validator uses Ruby's standard YAML library and checks YAML syntax, unresolved host and credential placeholders, runtime wireless-device detection, host identity, SSH key presence, recovery-password hash structure, installer/target Wi-Fi consistency, Wi-Fi-only installer and target networking, and static network configuration against the ledger. The intentional `REPLACE_WITH_WIFI_INTERFACE` placeholder is allowed only for runtime rendering. The validator sanitizes errors and does not print credentials.

Expected output:

```text
Valid mgmt-01: user-data and meta-data match the address ledger (192.168.1.208/24).
```

Also check for unresolved placeholders:

```bash
grep -n 'REPLACE_WITH_[A-Z]' \
  autoinstall/hosts/mgmt-01/user-data \
  autoinstall/hosts/mgmt-01/meta-data | grep -v 'REPLACE_WITH_WIFI_INTERFACE'
```

This must produce no output. `REPLACE_WITH_WIFI_INTERFACE` remains intentionally for runtime detection. The early-command safety check still rejects it if rendering did not occur.

## 2. Create the CIDATA dongle

The seed must be a FAT32 filesystem labelled exactly `CIDATA`, with both files directly in its root:

```text
CIDATA/
├── user-data
└── meta-data
```

Do not add a containing folder or `.yaml`/`.txt` extensions.

### macOS

Identify the small seed USB carefully:

```bash
diskutil list external
```

Replace `/dev/diskN` with the **seed USB**, not the installer USB:

```bash
diskutil eraseDisk MS-DOS CIDATA MBRFormat /dev/diskN
cp autoinstall/hosts/mgmt-01/user-data /Volumes/CIDATA/user-data
cp autoinstall/hosts/mgmt-01/meta-data /Volumes/CIDATA/meta-data
```

Verify the copies before ejecting:

```bash
cmp autoinstall/hosts/mgmt-01/user-data /Volumes/CIDATA/user-data
cmp autoinstall/hosts/mgmt-01/meta-data /Volumes/CIDATA/meta-data
head -n 1 /Volumes/CIDATA/user-data
grep -n 'REPLACE_WITH_[A-Z]' /Volumes/CIDATA/user-data /Volumes/CIDATA/meta-data | grep -v 'REPLACE_WITH_WIFI_INTERFACE'
```

Both `cmp` commands and the filtered placeholder check must produce no output. The first line of `user-data` must be `#cloud-config`; only the runtime Wi-Fi placeholder may remain.

```bash
diskutil eject /dev/diskN
```

### Linux

Identify the seed partition and replace `/dev/sdX1` with the correct device:

```bash
lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINTS
sudo umount /dev/sdX1
sudo mkfs.vfat -F 32 -n CIDATA /dev/sdX1
sudo mkdir -p /mnt/cidata
sudo mount /dev/sdX1 /mnt/cidata
sudo cp autoinstall/hosts/mgmt-01/user-data autoinstall/hosts/mgmt-01/meta-data /mnt/cidata/
ls -l /mnt/cidata/
sync
sudo umount /mnt/cidata
```

The seed is not encrypted. Anyone who reads it can obtain the Wi-Fi passphrase and recovery-password hash. Keep it under physical control. To reuse it, validate the next host's files and replace both files on the seed.

## 3. Create the unattended boot dongle

A normal Ubuntu Server installer can discover `CIDATA` but still ask:

```text
Continue with autoinstall? (yes|no)
```

A keyboard-free installation needs `autoinstall` in the GRUB kernel command line. The steps below create a new image without changing the original ISO until you explicitly write it to USB.

### 3.1 Install the ISO build tool

macOS with Homebrew:

```bash
brew install xorriso
```

Ubuntu:

```bash
sudo apt update
sudo apt install xorriso
```

### 3.2 Choose the installer source

Set a working directory in the ignored tree:

```bash
PRIVATE_ROOT="$HOME/private/h0me-cl0ud"
INSTALLER_DIR="$PRIVATE_ROOT/autoinstall/installer"
UNATTENDED_IMAGE="$PRIVATE_ROOT/autoinstall/images/ubuntu-server-autoinstall.img"
mkdir -p "$INSTALLER_DIR" "$PRIVATE_ROOT/autoinstall/images"
```

Use **one** of these sources:

**Option A — an official ISO already on the administration machine:**

```bash
INSTALLER_SOURCE="$HOME/Downloads/ubuntu-24.04.5-live-server-amd64.iso"
```

Adjust the filename for the downloaded 24.04 LTS point release.

**Option B — an existing bootable installer USB:**

Copy the **whole device**, not only its first partition. The whole-device image contains the BIOS/UEFI boot records that `xorriso` must preserve.

```bash
INSTALLER_SOURCE="$PRIVATE_ROOT/autoinstall/images/ubuntu-server-full.img"
diskutil list external
sudo dd if=/dev/rdiskN of="$INSTALLER_SOURCE" bs=4m
sudo chown "$(id -u):$(id -g)" "$INSTALLER_SOURCE"
```

Replace `/dev/rdiskN` with the installer USB. This reads approximately 8 GB and does not modify the USB.

Keep `INSTALLER_SOURCE` and `UNATTENDED_IMAGE` set in the same shell for the remaining commands.

### 3.3 Add autoinstall to GRUB

Extract the boot configuration:

```bash
xorriso -osirrox on \
  -indev "$INSTALLER_SOURCE" \
  -extract /boot/grub/grub.cfg "$INSTALLER_DIR/grub.cfg"
chmod u+w "$INSTALLER_DIR/grub.cfg"
nano "$INSTALLER_DIR/grub.cfg"
```

Add `autoinstall` before `---` on both kernel lines:

```grub
menuentry "Try or Install Ubuntu Server" {
        set gfxpayload=keep
        linux   /casper/vmlinuz autoinstall ---
        initrd  /casper/initrd
}
menuentry "Ubuntu Server with the HWE kernel" {
        set gfxpayload=keep
        linux   /casper/hwe-vmlinuz autoinstall ---
        initrd  /casper/hwe-initrd
}
```

Leave the other GRUB settings unchanged. The default menu entry starts automatically after its timeout, so no Enter key is needed.

### 3.4 Build and verify the image

```bash
xorriso \
  -indev "$INSTALLER_SOURCE" \
  -outdev "$UNATTENDED_IMAGE" \
  -boot_image any replay \
  -update "$INSTALLER_DIR/grub.cfg" /boot/grub/grub.cfg
```

Verify that BIOS/UEFI boot records remain present and both kernel entries changed:

```bash
xorriso -indev "$UNATTENDED_IMAGE" \
  -report_el_torito plain -report_system_area plain

xorriso -osirrox on \
  -indev "$UNATTENDED_IMAGE" \
  -extract /boot/grub/grub.cfg "$INSTALLER_DIR/verify-grub.cfg"

grep -n 'linux.*autoinstall.*---' "$INSTALLER_DIR/verify-grub.cfg"
```

The final command must print both kernel lines. The boot report must include BIOS and UEFI El Torito images.

### 3.5 Write the unattended installer USB

**This erases the selected USB.** Identify it again rather than reusing an old disk number:

```bash
diskutil list external
```

Replace `/dev/diskN` and `/dev/rdiskN` with the installer USB:

```bash
diskutil unmountDisk /dev/diskN
sudo dd if="$UNATTENDED_IMAGE" of=/dev/rdiskN bs=4m
sync
diskutil eject /dev/diskN
```

If macOS does not auto-mount an installer created this way, that is not necessarily an error. To inspect it read-only:

```bash
sudo mkdir -p /Volumes/ubuntu-installer
sudo mount -t cd9660 -o rdonly /dev/diskNs1 /Volumes/ubuntu-installer
open /Volumes/ubuntu-installer
```

Use the correct main-partition identifier reported by `diskutil list external`.

## 4. Install without a keyboard

The first `early-commands` entry detects exactly one wireless device through `/sys/class/net` and replaces `REPLACE_WITH_WIFI_INTERFACE` in `/autoinstall.yaml`. Subiquity reloads that file after early commands, so installer, target, and error-handler references all receive the detected name. The renderer is idempotent across the guarded Subiquity restart and stops without changing the file when zero or multiple wireless devices are present. The remaining early commands install `wpasupplicant` from the installer ISO before Netplan starts, preventing the Netplan WPA service from failing with `203/EXEC` while Subiquity installs the package in parallel. They also bind-mount a compatibility copy of Probert's `nl80211.py` that retries interrupted dump requests up to five times and retains an outer `NetlinkDumpInterrupted` guard; the current installer otherwise crashes after Wi-Fi association while retrieving scan results. A one-time guarded Subiquity restart then loads the patched module without creating a restart loop. The rendered top-level `autoinstall.network` section then applies Wi-Fi before package installation. A second guarded compatibility patch adds a bounded, condition-based wait to Subiquity's mirror selection: after Netplan returns, it waits up to ten seconds for the network model to observe the configured address. This prevents a fast Wi-Fi address update from arriving just after Subiquity has selected the CD-ROM-only installation path. The `apt` section explicitly registers `http://archive.ubuntu.com/ubuntu` instead of relying on Subiquity's early connectivity probe, which can otherwise leave APT with only the CD-ROM when Wi-Fi is still associating. The `late-commands` write only the Wi-Fi configuration to the installed system and restrict its file permissions. The post-install verifier detects the wireless device through SSH rather than reading a stored interface name.

1. Confirm that the mini-PC's internal disk can be completely erased.
2. Connect a monitor. Leave Ethernet disconnected.
3. Disconnect any external storage that must not be modified.
4. Insert both the unattended installer USB and the `CIDATA` dongle.
5. Boot the mini-PC from the installer USB.
6. If GRUB appears, wait for its timeout. Do not press Enter.
7. The installer should proceed without the `Continue with autoinstall?` prompt, erase the internal disk, install Ubuntu, and reboot.
8. Remove the installer USB at the final reboot so the host starts from its internal disk. The `CIDATA` dongle can also be removed after installation.

The current and planned static addresses are:

| Host | Wi-Fi static IPv4 address | Status |
| --- | --- | --- |
| `mgmt-01` | `192.168.1.208` | Current |
| `cmp-01` | `192.168.1.202` | Current |
| `ceph-01` | `192.168.1.204` | Current |
| `cmp-02` | `192.168.1.203` | Planned |
| `ceph-02` | `192.168.1.205` | Current; installed and verified |
| `mgmt-02` | `192.168.1.206` | Planned |
| `ceph-03` | `192.168.1.207` | Current; installed and verified |

On 2026-12-14, ceph-02's private `user-data` and `meta-data` passed `autoinstall/validate.rb` against the address ledger, and the user completed installation and removed both dongles. `ansible/h0me-host verify ceph-02` then passed every host check, and the common baseline reached zero changes on its repeated apply. Its wired storage networking was validated separately; installation and networking do not make it a Ceph cluster member.

On 2026-12-16, ceph-03's private `user-data` and `meta-data` were created in the shared private archive and passed the same validator. The seed assignment points to those files. ceph-03 subsequently installed and passed the post-install verifier on 2026-12-17; its wired networking, current inventory status, and Ceph onboarding were completed separately. To start from another environment, restore the private archive if one exists, then run `ruby script/bootstrap-local.rb --host ceph-03` and validate the files. Without an archive, customize the newly created private templates before validation. Follow the complete [CIDATA procedure](#2-create-the-cidata-dongle) and verify the actual unattended image's GRUB entries and BIOS/UEFI boot records in the [installer procedure](#3-create-the-unattended-boot-dongle) before writing either dongle.

Ensure these addresses cannot be assigned to another client, either by keeping them outside the FRITZ!Box dynamic DHCP pool or by reserving them. The hosts themselves do not request DHCP leases.

## 5. Verify the installed host

With Ethernet disconnected, validate the Wi-Fi connection from the administration machine:

```bash
ping 192.168.1.208
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208
```

On the installed host:

```bash
ip -br addr
ip route
resolvectl status
sudo netplan status
sudo -n whoami
```

Expected results:

- Wi-Fi address `192.168.1.208/24`;
- default route through `192.168.1.1`;
- DNS server `192.168.1.1`; and
- `sudo -n whoami` prints `root`.

### Run the post-install verifier

From the repository root, run:

```bash
autoinstall/verify-host.rb
```

The verifier reads the address ledger and checks SSH key access, hostname, `cloudadmin`, passwordless sudo, static address, default route, DNS, SSH and WPA services, the hardening drop-in, public-key-only SSH authentication, and required packages. It also confirms that cloud-init completed successfully or was intentionally disabled by Subiquity after the first boot (`boot_status_code: disabled-by-marker-file`). It prints `PASS`, `FAIL`, and `INFO` lines and exits nonzero if any check fails.

After a reinstallation, the host's SSH host key changes. Remove the stale entry for that host only and rerun the checks:

```bash
autoinstall/verify-host.rb mgmt-01 --reset-host-key
```

A successful run ends with:

```text
All host verification checks passed for mgmt-01 (192.168.1.208).
```

Validate `mgmt-01` completely before reusing the template for other hosts. Wi-Fi success still depends on a supported chipset, correct credentials, and the FRITZ!Box accepting the connection.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `Continue with autoinstall? (yes\|no)` appears | The installer is missing `autoinstall` in `/boot/grub/grub.cfg`. Rebuild the boot image and verify both kernel lines before writing it again. |
| `Replace all autoinstall placeholders first` appears | Run `autoinstall/validate.rb` against the host directory, correct every placeholder, recopy both files, and compare them with `cmp`. |
| Normal interactive installer screens appear | Confirm the seed label is exactly `CIDATA`, both filenames are exact, both files are in its root, and the unattended installer USB was selected at boot. |
| macOS does not show the USB | Check `diskutil list external`. No external disk means a physical connection/detection problem; an unmounted ISO9660 partition can be inspected read-only using the mount command above. |
| `networkd backend does not support wifi with match:` appears | Do not add a wildcard `match:` rule. Keep `REPLACE_WITH_WIFI_INTERFACE` in both Wi-Fi blocks so the early command supplies the detected device name before Netplan runs. |
| `Expected exactly one Wi-Fi interface` appears | The renderer found zero or multiple wireless devices and left the seed unchanged. Check the hardware and `ip-link.log`; support for selecting among multiple wireless devices requires an explicit policy. |
| `pyroute2.netlink.exceptions.NetlinkDumpInterrupted` appears | Probert crashed while retrieving Wi-Fi scan results after association. Keep the compatibility patch in `early-commands`; it retries the interrupted dump and leaves Netplan/WPA unchanged. |
| `netplan-wpa-...service` exits with `203/EXEC` | `wpasupplicant` was not installed before Netplan started. Keep `apt-get install --yes wpasupplicant` in `early-commands` so it is installed from the ISO first. |
| `Package 'iw' has no installation candidate` appears | APT is using only the CD-ROM source; this does not mean the package name is wrong. Check WPA and Wi-Fi association first. If `has_network False` and `Skipping mirror check since network is not available` appear in the Subiquity debug log, use the updated `early-commands` that call `probe_default_routes()` before mirror selection, replace the seed's `user-data`, and verify it. The route probe prevents a stale route-watch flag from suppressing archive downloads. |
| `/target/etc/apt/sources.list` contains only `file:///cdrom` despite working ping | Subiquity skipped mirror detection while Wi-Fi was not ready. Keep the explicit `apt.mirror-selection` archive entry so the target also uses the Ubuntu archive. |
| `netplan apply` returns exit status 1 | Let the installer finish its error handler, then inspect `installer-logs` on the `CIDATA` dongle as described below. Do not guess from the exit status alone. |
| SSH fails after installation | Use the monitor and local recovery account to check `ip -br addr`, `ip route`, and `sudo netplan status`. Check Wi-Fi credentials, chipset support, and address conflicts. |

### SSH authentication and host identity

For `Permission denied (publickey,password)`, compare the public half of the configured private key with `/home/cloudadmin/.ssh/authorized_keys` on the host. With local access, verify the account, key fingerprint, ownership, modes (`0700` for `.ssh`, `0600` for `authorized_keys`), effective `sshd` policy, account expiration, and SSH logs. `passwordauthentication no` is intentional, and a commented stock `PubkeyAuthentication yes` line still uses the enabled default.

For `REMOTE HOST IDENTIFICATION HAS CHANGED`, first capture the presented fingerprint and address mapping with `ssh-keyscan` and `arp`. Do not silently disable host-key checking or automatically replace cached keys. Normal package updates and reboots do not regenerate host keys; repeated changes may indicate a reinstall, another installation, or an IP address conflict.

After physically confirming an intentional reinstall, run `./h0me-host verify HOSTNAME --reset-host-key` from the `ansible/` directory to remove only that host's stale entry and verify the current host. This wrapper action honors the same `.env` private-key override as the other host-management actions. Reserve static addresses in the FRITZ!Box and investigate any recurring fingerprint or MAC-address change before resetting trust again.

See `ansible/README.md` for the equivalent `h0me-host` workflow and detailed local diagnostic commands.

## Collect installer logs without a keyboard

When installation fails, `error-commands` mounts the `CIDATA` volume if necessary and creates a separate directory for that run. Sessions no longer overwrite one another:

```text
CIDATA/
└── installer-logs/
    └── 20261127-160252/
        ├── installer/             # Subiquity logs, when available
        ├── crash/                 # Installer crash reports, when available
        ├── netplan-debug.log      # Detailed Netplan failure output
        ├── netplan-effective.yaml
        ├── wpa-status.log
        ├── wpa-journal.log
        ├── network-services.log
        ├── network-check.log
        ├── apt-sources.list
        ├── processes.log
        ├── waiting-jobs.log
        ├── storage.log
        └── journal-tail.log
```

Find the newest run on macOS:

```bash
ls -lt /Volumes/CIDATA/installer-logs
open /Volumes/CIDATA/installer-logs
```

Use this table to choose where to look first:

| Failure area | Diagnostic files |
| --- | --- |
| Netplan and Wi-Fi association | `netplan-debug.log`, `network-services.log`, `wpa-status.log`, `wpa-journal.log` |
| Address, route, DNS, and external connectivity | `ip-address.log`, `ip-route.log`, `dns-status.log`, `network-check.log` |
| APT sources and package downloads | `apt-sources.list`, `sources.list.d/`, `curtin-install.log` under `installer/` |
| Idle or waiting installer processes | `processes.log`, `waiting-jobs.log`, `journal-tail.log` |
| Disk and storage problems | `storage.log`, `disk-space.log` |
| Subiquity and Probert crashes | `subiquity-traceback.txt` and the timestamped files under `crash/` |

The handler copies symlinked logs as regular files for FAT compatibility and unmounts the seed after synchronizing it. Remove the dongle only after the error handler finishes.

The logs may contain the same sensitive configuration as the seed, including Wi-Fi credentials and password hashes. Keep them private and remove them securely when they are no longer needed. If no new timestamped directory appears, check the screen for `Unable to write installer logs to the CIDATA volume`.

### Archive and clear old logs

After troubleshooting, move logs off the dongle so it remains a reusable provisioning medium and does not accumulate credentials. This example creates a verified compressed archive in the Git-ignored local workspace and then removes the logs from `CIDATA`:

```bash
set -e
umask 077
LOG_ARCHIVE="$HOME/private/h0me-cl0ud/autoinstall/logs/mgmt-01-$(date +%Y%m%d-%H%M%S).tar.gz"
mkdir -p "$HOME/private/h0me-cl0ud/autoinstall/logs"
tar -czf "$LOG_ARCHIVE" -C /Volumes/CIDATA installer-logs
tar -tzf "$LOG_ARCHIVE" >/dev/null
rm -rf /Volumes/CIDATA/installer-logs
diskutil eject /Volumes/CIDATA
```

Keep the archive private and delete it when it is no longer needed. The archive directory is outside the repository, so Git cannot include it in a commit.

## Provision another host

The unattended installer USB is reusable. For each additional host:

1. Add or confirm its instance ID and unique static address in `address-ledger.yml`. Leave the Wi-Fi device placeholder for runtime detection.
2. Create and customize `autoinstall/hosts/HOSTNAME/`.
3. Run `autoinstall/validate.rb autoinstall/hosts/HOSTNAME`.
4. Replace both files on the `CIDATA` dongle and verify them.
5. Install and validate that host before proceeding to the next one.
