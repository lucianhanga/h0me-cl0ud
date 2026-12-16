# ceph-03 autoinstall preparation design

## Intent

Prepare the ceph-03 Linux installation and make it reproducible from another development environment. ceph-03 remains planned and is never contacted during preparation.

## Existing assignment

- Hostname: `ceph-03`.
- Instance ID: `h0me-cl0ud-ceph-03-001`.
- Static Wi-Fi/OOB address: `192.168.1.207/24` through `192.168.1.1`.
- Private host files: `~/private/h0me-cl0ud/autoinstall/hosts/ceph-03/`.
- Dongle assignment: `~/private/h0me-cl0ud/autoinstall/dongles.yml`.

## Completed preparation

- Created private `user-data` and `meta-data` from the protected existing recovery/Wi-Fi configuration, changing only the hostname, instance ID, and assigned address.
- Validated both files with `autoinstall/validate.rb` against `autoinstall/address-ledger.yml`.
- Confirmed `user-data` starts with `#cloud-config` and only the intentional runtime `REPLACE_WITH_WIFI_INTERFACE` markers remain.
- Updated the seed assignment and operational runbook. No private host files, credentials, hashes, or logs are committed.

## Start from another development environment

1. Clone the repository and run `ruby script/bootstrap-local.rb --host ceph-03` to create the compatibility links and preserve any customized private files.
2. If using the existing shared archive, use its validated ceph-03 files and `autoinstall/dongles.yml` assignment. Otherwise, securely restore the private archive and validate the host again.
3. Create a FAT32 `CIDATA` seed with `user-data` and `meta-data` directly in its root.
4. Prepare the unattended installer USB from `~/private/h0me-cl0ud/autoinstall/images/ubuntu-server-autoinstall.img` and verify the modified GRUB configuration at `~/private/h0me-cl0ud/autoinstall/installer/grub.cfg`.

## Remaining installation and activation steps

1. Confirm the internal OS disk may be erased, disconnect Ethernet and external storage that must not be modified, connect a monitor, and insert both dongles.
2. Boot from the unattended installer and let it erase the internal disk, install Ubuntu, and reboot. Remove both dongles after installation.
3. Use the existing host validator before any other access. If this was an intentional reinstall, physically confirm the host identity before any `h0me-host verify ceph-03 --reset-host-key` operation; never reset trust automatically.
4. Apply the common baseline, discover the wired/Wi-Fi interface names, and only then assign management/storage VLANs and enable the reviewed switch port.
5. Change inventory to `current` only after installation and verification. Do not initialize Ceph disks or change cluster membership without separate review and approval.
