# ceph-02 cluster expansion and device-class pools design

## Intent

Expand the existing healthy ceph-01 cluster to include ceph-02 and create separate SSD and HDD pools for later cloud workloads. The user explicitly requested ceph-02 disk initialization and cluster configuration on 2026-12-15 after reviewing the disk assessment. This is a constrained home-lab expansion, not a claim of production availability.

## Approved destructive scope

Erase and initialize only these two ceph-02 devices, one at a time:

- `/dev/disk/by-path/pci-0000:00:14.0-usb-0:1.1:1.0-scsi-0:0:0:0`: Samsung SSD 850 EVO 500GB, exactly 500107862016 bytes, class `ssd`.
- `/dev/disk/by-path/pci-0000:00:14.0-usb-0:1.4:1.0-scsi-0:0:0:0`: WDC WD5000LPVT-08G33T1, exactly 500107862016 bytes, class `hdd`.

Both currently contain old metadata. The Samsung SSD contains an old Ceph LVM/BlueStore layout. Do not touch the internal OS disk, the Seagate ST9500420ASG disk with NTFS partitions, or the failing Seagate ST2000DM001 disk with Linux RAID members. Do not contact planned hosts.

## Constraints and safety

- The current cluster must be healthy before host join and before every disk operation.
- `osd.default` must already be unmanaged before ceph-02 joins, so joining cannot automatically consume disks.
- Read ceph-01's public cephadm key by an Ansible task delegated to ceph-01 and authorize that public key for `cloudadmin` on ceph-02. Never read or copy ceph-01's private cephadm key or CephX keyring into another host or the repository.
- Join ceph-02 through `192.168.30.213`, derived from its existing VLAN 30 host variables. Do not assign `_admin`.
- Revalidate physical path, exact SMART model, exact byte capacity, and unmounted state immediately before every zap. Preserve the existing active-OSD skip protection.
- Run only physical disk inspection on ceph-02. Delegate every Ceph administration command—including health, registration, metadata, unmanaged checks, zap, availability, OSD creation, and CRUSH changes—to ceph-01. Delegation works with `--limit ceph-02` and must use explicit inventory variables rather than gathered ceph-01 facts.
- Before destruction, prove orchestrator registration and require exactly the three original OSDs plus any already-registered approved ceph-02 devices. On retries, wait for the current device's own OSD identity rather than using a loop index against the preexisting cluster total.
- Require fresh `HEALTH_OK` before host addition and before every zap. Read and require `osd.default.unmanaged == true`; never issue an unconditional set-unmanaged merely to make progress.
- Generalize the OSD approval interlock to require `initialize-<hostname>-approved` and add an exact expected final cluster OSD count. ceph-01 remains three; this expansion ends at exactly five.
- Confirm ceph-02's actual memory and swap before OSD creation. Preserve the 2 GiB per-OSD target with autotuning disabled, but do not describe that target as a hard memory limit or proof of hardware compliance.
- Keep one MON and one active MGR. Two MONs cannot form a safer majority; do not change quorum or claim host-level availability.
- Both ceph-02 disks and all existing OSDs share constrained USB paths. Ceph replication is not a backup.

## Pool design

Use Ceph's existing `ssd` and `hdd` CRUSH device classes. Do not use RAID, erasure coding, cache tiering, or a clustered filesystem.

Create two replicated CRUSH rules rooted at `default`, choosing `host` failure domains and restricted to their respective device class:

- `h0me-ssd` selects only `ssd` devices.
- `h0me-hdd` selects only `hdd` devices.

Create two pools with the same names, each with eight PGs, size 2, min-size 1, and the `rbd` application label. Disable PG autoscaler changes for these deliberately small lab pools. The application label prepares future RBD use but does not implement clients, images, snapshots, or backup.

The SSD class will contain ceph-01's Samsung 860 QVO and ceph-02's Samsung 850 EVO. The HDD class will contain ceph-01's WD Red and Toshiba disks plus ceph-02's WD disk. Host-level CRUSH placement separates replicas where possible, but one MON and shared USB/host dependencies still limit availability.

## Approaches considered

1. **Device-class CRUSH rules and replicated pools (selected).** Native Ceph behavior, understandable failure domains, no additional hardware or software, and direct support for SSD/HDD workload separation.
2. **One mixed pool with automatic classes only.** Simpler, but does not let a workload select SSD or HDD storage, so it does not satisfy the request.
3. **RAID/erasure-coded/cache-tiered storage.** Unsuitable for this two-host, mixed-media, shared-USB lab and unnecessarily complex.

## Automation boundaries

- Extend the existing `ceph` role for secure cluster join and idempotent pool management; only ceph-01 manages pools.
- Extend the existing `ceph_osd` role rather than introducing automatic all-available-device discovery.
- Run ceph-02 prerequisites/join first, initialize the SSD and HDD sequentially, then apply pools from ceph-01.
- Repeated runs must make no changes and must verify host registration, media classes, pool rules, size/min-size, PG count, application labels, and `HEALTH_OK`.

## Documentation and later work

Update the current cluster architecture, exact disk/pool inventory, operational commands, safety warnings, and limitations after live verification. Do not alter historical specifications to pretend they described this later state. RBD client integration, Ceph observability, backup/recovery, a third MON, and size 3/min-size 2 remain separate work.
