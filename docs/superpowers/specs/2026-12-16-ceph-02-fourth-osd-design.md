# ceph-02 fourth-OSD expansion design

## Intent

Add the healthy Seagate ST500LM021-1KJ152 as ceph-02's fourth OSD and third HDD OSD, explicitly approved by the user. This brings the two-host cluster from six to seven OSDs without changing control-plane or pool policy.

## Exact destructive scope

- Device: `/dev/disk/by-path/pci-0000:00:14.0-usb-0:1.3:1.0-scsi-0:0:0:0`.
- Model: ST500LM021-1KJ152.
- Exact capacity: 500107862016 bytes.
- CRUSH class: `hdd`.
- The residual GPT entry will be permanently erased under the user's explicit approval.

No other disk may be zapped. Current OSDs, the internal OS disk, and unverified replacements are excluded.

## Safety and acceptance

- Reconfirm exact path, model, capacity, and unmounted state before destruction.
- Preserve the exact original/approved OSD validator, delegated ceph-01 administration, fresh `HEALTH_OK`, unmanaged `osd.default`, and per-device up/in checks.
- Finish at exactly seven up/in OSDs and `HEALTH_OK`.
- Keep one MON/MGR and existing eight-PG, size 2/min-size 1, host-failure-domain pools.
- A repeated apply must report zero changes and skip every zap/create task.

## Approach

Extend ceph-02's reviewed inventory and final count from six to seven. Clear only the explicitly approved residual GPT entry if it prevents Ceph inventory, then use the existing guarded OSD playbook and read-only placement checks. Update current operational documentation after live verification.
