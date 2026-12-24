# Current cloud state

**Verified on 2026-12-20 at 09:34 CET.** This is a dated snapshot, not a live dashboard and not continuously updated. It records read-only Ceph and Prometheus checks, current inventory/release declarations, documented switch evidence, and current GitHub issue state. For live health and metrics, open [Cloud health in Grafana](http://localhost:3000/d/h0me-cloud-health/cloud-health) through the monitoring tunnel.

## Executive summary

| Area | Verified state |
| --- | --- |
| Current hosts | Five: `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, `ceph-03`; all five had `up=1` in Prometheus |
| Planned hosts | `mgmt-02` and `cmp-02`; not deployed, contacted, or included in current health |
| Switching | `sw-01` is current; the documented FRITZ!Box upstream on `ether24` was validated on 2026-12-19 |
| Ceph | `HEALTH_OK`; three MONs in quorum, three MGRs, nine up/in OSDs, three RGWs, 17 pools, and 129 active+clean PGs after the later OpenStack-pool reconciliation |
| Active alert | One critical `HostServiceFailed` alert: `nut-monitor.service` failed on `mgmt-01`; this needs investigation and is not hidden by the otherwise healthy infrastructure |
| Monitoring backups | Latest successful local recovery point: 2026-12-20 02:17 CET; offsite: 02:37 CET, both on `mgmt-01` |
| UPS | Utility power online (`on_battery=0`); fresh collection at 09:34 CET; estimated runtime was 2351 seconds (about 39 minutes), not a measured full-load guarantee |
| Cloud release | `cloud-2026.12.11`, declared in the [release manifest](../releases/manifest.yml) |

![Current cloud state snapshot showing five current hosts, sw-01, healthy Ceph with 5.0 TiB raw capacity, hot and cold object tiers, monitoring, fresh backups, UPS, one active mgmt-01 service alert, and the documented failure and availability limitations.](images/cloud-current-state.svg)

## Infrastructure and access

The authoritative host, role, region, zone, and current/planned assignments are in [the Ansible inventory](../ansible/inventory/hosts.yml). The current region is `de-muc-1` with simulated zone `de-muc-1a`; these logical labels do not create independent physical failure domains. Timișoara remains planned with no deployed hosts.

| Role | Current | Planned |
| --- | --- | --- |
| Management/monitoring | `mgmt-01` | `mgmt-02` |
| Compute | `cmp-01` | `cmp-02` |
| Ceph storage and object gateway | `ceph-01`, `ceph-02`, `ceph-03` | None currently declared |
| Switching | `sw-01` | None currently declared |

Use the existing SSH-forwarded interfaces rather than exposing them on Wi-Fi/OOB or the internet:

- [Monitoring access and dashboard links](bare-metal-monitoring.md#3-forward-the-management-interfaces-through-ssh)
- [Native Ceph dashboard](ceph-cluster.md#native-ceph-dashboard)
- [S3 object storage](ceph-cluster.md#s3-compatible-object-storage)

## Storage options

| Type | Purpose | Status | Fixed allocation or limit |
| --- | --- | --- | --- |
| Hot S3 objects | Faster access to application objects, files, and images | **Ready** through three RGWs | 25 GiB logical quota in `h0me-rgw-buckets-hot` using S3 `STANDARD` |
| Cold S3 objects | Capacity-oriented object storage | **Ready** through the same RGWs | 250 GiB logical quota in `h0me-rgw-buckets-cold` using S3 `STANDARD_IA` |
| RBD block storage | Virtual disks for compute workloads | **OpenStack validated** with scoped CephX for Glance, Cinder, and Nova; direct NBD client access also validated on `cmp-01` | Dedicated SSD pools for images, volumes, and new VM disks; shared SSD/HDD capacity remains for other pools |
| VM images | Virtual-machine images and disks | New Glance uploads use RBD; the existing image remains readable and `h0me-test-01` stays on local ephemeral storage | `h0me-openstack-images`, `h0me-openstack-volumes`, and `h0me-openstack-vms`; no existing-VM migration |
| CephFS filesystem | Shared POSIX-style files and directories | **Not deployed**; requires MDS design and deployment | None currently |

[Issue #96](https://github.com/lucianhanga/h0me-cl0ud/issues/96) completed RBD client readiness and disposable NBD acceptance on 2026-12-23. Later that day, epic #169 validated a disposable Ceph-backed image, VM root disk, Cinder attachment, console/DHCP, and complete cleanup while preserving the original VM. These later updates do not change the other observations' timestamps.

An object starts in hot `STANDARD` unless its owner explicitly selects cold `STANDARD_IA`. There is no automatic transition or expiration. The owner may create S3 lifecycle rules for a bucket or selected prefixes/tags. See [Owner-controlled object lifecycle](ceph-cluster.md#s3-compatible-object-storage).

## Capacity

Read-only `ceph status`/`ceph df` reported:

| Device class or measure | Raw capacity | Raw used at verification |
| --- | ---: | ---: |
| SSD | 1.4 TiB | 499 MiB |
| HDD | 3.6 TiB | 386 MiB |
| **Total** | **5.0 TiB** | **886 MiB** |

Ceph's planning estimates were approximately **663 GiB for SSD pools** and **1.7 TiB for HDD pools**. These values are shared by every pool using the same device class and are **not additive**. The hot/cold quotas are limits, not reserved physical space. RBD, object storage, and any future CephFS deployment consume the same underlying disks.

### What replication means

The current workload pools use **size 2 / min-size 1**:

- Ceph places two copies of the data on **different hosts**, rather than maintaining a fixed mirrored pair of disks.
- A 10 GiB virtual disk consumes approximately **20 GiB of raw space** before Ceph overhead.
- `min_size 1` allows I/O with one available copy. This is a constrained lab choice, not production-grade protection.
- Replication can help with some disk/host failures, but deletion or corruption can affect every copy. **Replication is not a backup.** Important workload data still needs separate backups and recovery procedures.

## Monitoring, backup, power, and switching

- **Monitoring:** all five current hosts supplied healthy node-exporter scrapes. Ceph uses all three MGR endpoints, with only the active manager supplying cluster series. Object monitoring includes named hot/cold quotas and per-host RGW metadata. See [Bare-metal monitoring](bare-metal-monitoring.md).
- **Backup:** monitoring state has verified local and encrypted offsite recovery points on `mgmt-01`. That does not provide Ceph workload-data backup. See [Monitoring backup and recovery](monitoring-backup-recovery.md).
- **Power:** the Eaton UPS reports utility power online and fresh telemetry. Its runtime estimate is not a measured guarantee, and the active `nut-monitor.service` alert on `mgmt-01` remains visible. See [UPS power protection](ups-power-protection.md).
- **Switching:** the CRS326 has documented OOB, dedicated management, storage, and FRITZ!Box upstream assignments. The static upstream was validated on 2026-12-19; no switch contact was performed for this snapshot. See [MikroTik switching](mikrotik-switching.md).

## Unfinished work and limitations

- [Issue #98: Ceph operations, recovery, and release tracking](https://github.com/lucianhanga/h0me-cl0ud/issues/98) remains open.
- [Issue #99: broader Ceph failure handling](https://github.com/lucianhanga/h0me-cl0ud/issues/99) remains open.
- A supervised MGR-only failover was tested successfully. Host failure, MON quorum loss, OSD recovery, and transparent client/tunnel failover remain untested.
- Shared USB enclosures, size 2/min-size 1, the single monitoring host, and the single switch remain lab constraints.
- No CephFS, production-grade availability, independent-region, or SCS-certification claim is made.

For architecture concepts, see [Cloud architecture](cloud-architecture.md). For operational details, use the linked guides rather than treating this snapshot as a runbook.
