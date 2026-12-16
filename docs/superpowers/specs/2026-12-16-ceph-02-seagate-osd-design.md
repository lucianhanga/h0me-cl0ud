# ceph-02 Seagate OSD expansion design

## Intent

Add the healthy 500 GB Seagate ST9500420ASG as ceph-02's third OSD and second HDD OSD, explicitly approved by the user, bringing the existing two-host cluster from five to six OSDs without changing control-plane or pool policy.

## Exact destructive scope

- Device: `/dev/disk/by-path/pci-0000:00:14.0-usb-0:1.2:1.0-scsi-0:0:0:0`.
- Model: ST9500420ASG.
- Exact capacity: 500107862016 bytes.
- CRUSH class: `hdd`.
- Existing NTFS partitions will be permanently erased under the user's explicit initialization request.

No other device may be zapped. The replacement 2 TB disk is excluded because its USB bridge currently fails capacity reads and enumeration, so its identity and health cannot be verified. The internal OS disk remains excluded.

## Safety and acceptance

- Reconfirm the exact path, model, capacity, and unmounted state before destruction.
- Preserve the exact original/approved OSD identity validator, delegated ceph-01 administration, fresh `HEALTH_OK`, unmanaged `osd.default`, and per-device up/in checks.
- Finish at exactly six up/in OSDs with `HEALTH_OK`.
- Keep one MON/MGR and the existing eight-PG, size 2/min-size 1, host-failure-domain pools.
- A repeated apply must report zero changes and skip every zap/create task.

## Approach

Extend only ceph-02's reviewed inventory and expected final count from five to six. Run the existing guarded OSD playbook once for the approved Seagate, then validate the HDD class and object-map behavior read-only. Update current operational documentation after live verification. No new automation framework or pool changes are needed.
