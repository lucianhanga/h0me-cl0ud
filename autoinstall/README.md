# Ubuntu Server autoinstall

`user-data` is a complete NoCloud Autoinstall template for Ubuntu Server 24.04 LTS. It creates the `cloudadmin` account, enables SSH public-key authentication and passwordless sudo, installs administration packages, and configures the FRITZ!Box Wi-Fi connection used for simulated OOB access after reboot.

The template deliberately leaves wired interfaces unconfigured. Their VLANs will be assigned later through Ansible. Each host has one internal disk, so installation uses the automatic `direct` storage layout without a disk-selection prompt.

## Prepare installation media

1. Copy `user-data` and `meta-data` to a per-host working directory such as `autoinstall/hosts/mgmt-01`. The `autoinstall/hosts/` tree is Git-ignored. Never commit a customized file containing the Wi-Fi passphrase or recovery-password hash.
2. Replace every `REPLACE_WITH_` placeholder in both files:
   - host name and a unique instance ID;
   - SHA-512-crypt hash for the local recovery password;
   - SSH public key; and
   - FRITZ!Box SSID and Wi-Fi password.
3. Put the customized files on a NoCloud seed volume labelled `CIDATA`:

   ```text
   CIDATA/
   ├── user-data
   └── meta-data
   ```

### Customize the placeholders

Use the following values, replacing every placeholder in the per-host working copies:

| Placeholder | Where it appears | Value to supply |
| --- | --- | --- |
| `REPLACE_WITH_UNIQUE_HOST_INSTANCE_ID` | `meta-data` | A unique, stable identifier for this host installation. For `mgmt-01`, for example, use `h0me-cl0ud-mgmt-01-001`. Use a different identifier for every host; changing it later makes cloud-init treat the system as a new instance. |
| `REPLACE_WITH_HOSTNAME` | Both `user-data` and `meta-data` | The same short host name in both files: `mgmt-01`, `cmp-01`, `cmp-02`, `ceph-01`, or `ceph-02`. |
| `REPLACE_WITH_STATIC_IPV4_ADDRESS` | `user-data` | The host's static Wi-Fi IPv4 address without a prefix, such as `192.168.1.201` for `mgmt-01`. The template appends `/24` and uses `192.168.1.1` for the default gateway and DNS server. |
| `REPLACE_WITH_REAL_SHA512_CRYPT_PASSWORD_HASH` | `user-data` | The **complete output** of `mkpasswd -m sha-512`, including the leading `$6$`. This hashes the local `cloudadmin` recovery password; do not paste the plaintext password. Keep the surrounding single quotes. |
| `REPLACE_WITH_YOUR_REAL_PUBLIC_KEY` | `user-data` | The key material from `~/.ssh/h0me_cloud_admin.pub`, not the private key. The template already contains `ssh-ed25519` and the `cloudadmin` comment, so replace the placeholder with the long base64 key between those fields. Alternatively, replace the entire list item with the complete contents of the `.pub` file. |
| `REPLACE_WITH_FRITZBOX_WIFI_SSID` | `user-data` | The exact, case-sensitive wireless network name broadcast by the FRITZ!Box, for example `FRITZ!Box 7590 XY`. Keep the surrounding double quotes. |
| `REPLACE_WITH_FRITZBOX_WIFI_PASSWORD` | `user-data` | The WPA Wi-Fi passphrase used to join that wireless network—not the FRITZ!Box web-interface administrator password. Keep the surrounding double quotes and escape any embedded double quote or backslash for YAML. |

For `mgmt-01`, the resulting `meta-data` should look like this:

```yaml
instance-id: h0me-cl0ud-mgmt-01-001
local-hostname: mgmt-01
```

On Ubuntu, install `whois` and generate the recovery-password hash interactively:

```bash
mkpasswd -m sha-512
```

If the SSH key does not already exist, create it on the administration machine and then display the **public** half:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/h0me_cloud_admin -C cloudadmin
cat ~/.ssh/h0me_cloud_admin.pub
```

A populated SSH entry has this form, with the abbreviated example replaced by the full key from your file:

```yaml
- 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI...full-key... cloudadmin'
```

After customization, run:

```bash
grep -n 'REPLACE_WITH_[A-Z]' user-data meta-data
```

This command should produce **no output**. A plain `grep REPLACE` also finds the intentional `early-commands` safety check; that guard line remains in the completed file.

### Validate the host files

`address-ledger.yml` records each host's instance ID and assigned static IPv4 address. Keep it updated whenever an address is assigned or changed.

From the repository root, run the validator with the per-host directory:

```bash
autoinstall/validate.rb autoinstall/hosts/mgmt-01
```

The validator uses Ruby's standard YAML library and requires no additional gems. It checks YAML syntax, unresolved placeholders, host identity, SSH key presence, recovery-password hash format, Wi-Fi settings, and static network configuration against the ledger. It does not print credentials. A successful check prints:

```text
Valid mgmt-01: user-data and meta-data match the address ledger (192.168.1.201/24).
```

### Prepare a USB NoCloud seed medium

Use a small USB flash drive as the NoCloud seed medium, separate from the Ubuntu installer USB. It must contain a FAT32 filesystem with the volume label `CIDATA`; the label is how cloud-init finds the seed. Copy the files directly into the filesystem root, without a containing folder and without adding `.yaml` or `.txt` extensions.

> **Warning:** The formatting commands below erase the selected USB device or partition. Identify the correct device carefully and replace every example device name before running a command.

#### macOS

Insert the USB drive and identify its external disk number:

```bash
diskutil list external
```

Erase the selected disk as FAT32 with the `CIDATA` label, replacing `/dev/diskN` with the correct external disk:

```bash
diskutil eraseDisk MS-DOS CIDATA MBRFormat /dev/diskN
```

From the directory containing the customized files, copy them and eject the medium:

```bash
cp user-data meta-data /Volumes/CIDATA/
ls -l /Volumes/CIDATA/
diskutil eject /dev/diskN
```

#### Linux

Identify the USB partition with `lsblk`. This example assumes the drive already has one partition; replace `/dev/sdX1` with that partition:

```bash
lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINTS
sudo umount /dev/sdX1
sudo mkfs.vfat -F 32 -n CIDATA /dev/sdX1
sudo mkdir -p /mnt/cidata
sudo mount /dev/sdX1 /mnt/cidata
```

Copy the customized files from their working directory, then flush and unmount the medium:

```bash
sudo cp user-data meta-data /mnt/cidata/
ls -l /mnt/cidata/
sync
sudo umount /mnt/cidata
```

Before removing the USB drive, confirm that:

- its volume label is exactly `CIDATA`;
- the root directory contains the required filenames `user-data` and `meta-data`;
- `user-data` starts with `#cloud-config`;
- `identity.hostname` and `local-hostname` contain the intended host name;
- `instance-id` is unique for that installation; and
- `grep -n 'REPLACE_WITH_[A-Z]' user-data meta-data` produces no output.

To reuse the medium for another host, replace the files with versions customized for that host and eject it again. The FAT32 seed is not encrypted: anyone who can read it can obtain the Wi-Fi passphrase and recovery-password hash. Keep the medium under physical control and remove the customized files when they are no longer needed.

The checked-in template contains placeholders only. The early command attempts to stop installation if it finds placeholders on the installer or NoCloud media.

## Install

Use a normal Ubuntu Server 24.04 LTS installer together with the `CIDATA` volume. For the first deployment, temporarily connect the host to a FRITZ!Box LAN port so the installer can download packages. **The automatic installation erases and repartitions the host's single internal disk.** Disconnect any external storage that should not be modified.

The template configures static Wi-Fi IPv4 addresses with a `/24` prefix and uses `192.168.1.1` as the default gateway and DNS server. Ensure that no other client can receive each static address from the FRITZ!Box, either by keeping it outside the dynamic DHCP pool or by reserving it. The hosts themselves do not request DHCP leases. The supplied inventory uses these addresses:

| Host | Wi-Fi static IPv4 address |
| --- | --- |
| `mgmt-01` | `192.168.1.201` |
| `cmp-01` | `192.168.1.202` |
| `cmp-02` | `192.168.1.203` |
| `ceph-01` | `192.168.1.204` |
| `ceph-02` | `192.168.1.205` |

After installation, remove the temporary wired connection and verify the Wi-Fi address and default route:

```bash
ip -br addr
ip route
sudo netplan status
```

Then test SSH and passwordless sudo from the administration machine:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.201
sudo -n whoami
```

The second command must be run on the newly installed host and should print `root`.

Validate `mgmt-01` before reusing the template. Wi-Fi success still depends on a supported chipset, correct credentials, and the FRITZ!Box accepting the connection. This configuration has not been tested on the laboratory hardware.
