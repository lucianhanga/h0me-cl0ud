# Ubuntu Server autoinstall

`user-data` is a complete NoCloud Autoinstall template for Ubuntu Server 24.04 LTS. It creates the `cloudadmin` account, enables SSH public-key authentication and passwordless sudo, installs administration packages, and configures the FRITZ!Box Wi-Fi connection used for simulated OOB access after reboot.

The template deliberately leaves wired interfaces unconfigured. Their VLANs will be assigned later through Ansible. Each host has one internal disk, so installation uses the automatic `direct` storage layout without a disk-selection prompt.

## Prepare installation media

1. Copy `user-data` and `meta-data` to a separate working directory **outside this repository**. Never commit a customized file containing the Wi-Fi passphrase or recovery-password hash.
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

To generate a recovery-password hash on Ubuntu, install `whois` and run `mkpasswd -m sha-512`.

The checked-in template contains placeholders only. The early command attempts to stop installation if it finds placeholders on the installer or NoCloud media.

## Install

Use a normal Ubuntu Server 24.04 LTS installer together with the `CIDATA` volume. For the first deployment, temporarily connect the host to a FRITZ!Box LAN port so the installer can download packages. **The automatic installation erases and repartitions the host's single internal disk.** Disconnect any external storage that should not be modified.

Configure a FRITZ!Box DHCP reservation for each host's Wi-Fi MAC address. The supplied inventory uses these addresses:

| Host | Wi-Fi DHCP reservation |
| --- | --- |
| `mgmt-01` | `192.168.1.50` |
| `cmp-01` | `192.168.1.51` |
| `cmp-02` | `192.168.1.52` |
| `ceph-01` | `192.168.1.53` |
| `ceph-02` | `192.168.1.54` |

After installation, remove the temporary wired connection and verify the Wi-Fi address and default route:

```bash
ip -br addr
ip route
sudo netplan status
```

Then test SSH and passwordless sudo from the administration machine:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.50
sudo -n whoami
```

The second command must be run on the newly installed host and should print `root`.

Validate `mgmt-01` before reusing the template. Wi-Fi success still depends on a supported chipset, correct credentials, and the FRITZ!Box accepting the connection. This configuration has not been tested on the laboratory hardware.
