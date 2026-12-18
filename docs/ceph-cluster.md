# Ceph cluster architecture and operations

## Current verified state

Verified on 2026-12-17: `ceph-01`, `ceph-02`, and `ceph-03` are registered in one Ceph Tentacle `20.2.5` cluster through cephadm and Podman with **HEALTH_OK**, one MON, one active MGR, and nine up/in OSDs. The cluster has approximately 5.0 TiB of aggregate raw OSD capacity. Its three pools are the internal `.mgr` pool plus the `h0me-ssd` and `h0me-hdd` workload pools; all 17 PGs were active+clean after reconciliation. The RBD application labels do not provide an RBD client, image, snapshot, or backup by themselves. The MGR `prometheus` module supplies read-only metrics to the existing monitoring stack; CephFS, object gateway, Ceph dashboard, and duplicate cephadm monitoring stack remain undeployed.

| Component | Current implementation |
| --- | --- |
| Control host | `ceph-01` only |
| Registered hosts | `ceph-01` with `_admin`; `ceph-02` and `ceph-03` without `_admin` |
| MON/MGR | One of each on `ceph-01`; no redundant quorum |
| Metrics endpoint | MGR `prometheus` module at `192.168.10.13:9283`; read-only HTTP on management VLAN 10 |
| Public/client network | `192.168.30.0/24`; MON `192.168.30.212`, ceph-02 `192.168.30.213`, ceph-03 `192.168.30.214` |
| Cluster network | `192.168.40.0/24`; OSDs use `192.168.40.212`, `192.168.40.213`, and `192.168.40.214` |
| Recovery/default route | Wi-Fi through `192.168.1.1`; not a Ceph data path |
| OSD service | `osd.default` is unmanaged to prevent automatic future disk consumption |

### OSD and media inventory

| OSD | Host | Disk | Capacity | CRUSH class |
| --- | --- | --- | ---: | --- |
| 0 | `ceph-01` | WD Red WD10JFCX | 1 TB | `hdd` |
| 1 | `ceph-01` | Toshiba MK5061GSY | 500 GB | `hdd` |
| 2 | `ceph-01` | Samsung 860 QVO | 1 TB | `ssd` |
| 3 | `ceph-02` | Samsung 850 EVO | 500 GB | `ssd` |
| 4 | `ceph-02` | WDC WD5000LPVT | 500 GB | `hdd` |
| 5 | `ceph-02` | Seagate ST9500420ASG | 500 GB | `hdd` |
| 6 | `ceph-02` | Seagate ST500LM021 | 500 GB | `hdd` |
| 7 | `ceph-03` | Toshiba MQ01ABD050 | 500 GB | `hdd` |
| 8 | `ceph-03` | Toshiba MQ01ABD050 | 500 GB | `hdd` |

The USB enclosures can report SSDs as rotational. The OSD playbook verifies and explicitly corrects the media class; never infer the class from the enclosure.

### Device-class pools

| Pool | CRUSH placement | PGs | Size/min-size | Autoscaler | Application |
| --- | --- | ---: | --- | --- | --- |
| `h0me-ssd` | `default~ssd`, host failure domain, only SSD-class OSDs | 8 | 2/1 | Off | `rbd` |
| `h0me-hdd` | `default~hdd`, host failure domain, only HDD-class OSDs | 8 | 2/1 | Off | `rbd` |

Ceph reported maximum available capacities of 664 GiB for `h0me-ssd` and 1.7 TiB for `h0me-hdd`; these are more useful for planning than the aggregate raw figure.

Ceph's `create-replicated ... default host CLASS` command creates the class-specific shadow roots shown above. Read-only `ceph osd map` probes confirmed that `h0me-ssd` placed an object on OSDs 2 and 3, while `h0me-hdd` used OSDs 0 and 6, with replicas on different hosts. These empty-pool placement checks do not constitute workload, failure, or recovery testing.

This is a constrained learning deployment. ceph-01 and ceph-02 external OSDs share ASMedia enclosures/hubs using USB 2 high-speed (480 Mb/s); ceph-03's two HDDs share a USB 3 enclosure path negotiated at 5 Gb/s. One MON has no quorum redundancy, host failure domains do not remove shared host/USB dependencies, and Ceph replication is not a backup. OSD memory autotuning is disabled and the target remains 2 GiB per OSD; this target is not a hard memory limit or proof of compliance with hardware guidance. At the seven-OSD verification on 2026-12-16, ceph-02 reported approximately 7.5 GiB total RAM and 4 GiB swap, with 6.7 GiB available memory.

## Ansible operations

Run commands from `ansible/` on the development machine. Playbooks target only inventory hosts that are both `ceph` and `current`; planned hosts are never selected.

### Prerequisites, control plane, and host registration

Apply the initial control plane and pool management on `ceph-01`:

```bash
ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
```

Apply prerequisites and join a reviewed additional host:

```bash
ansible-playbook playbooks/ceph.yml --limit ceph-03 --private-key ~/.ssh/h0me_cloud_admin
```

The role:

- verifies the existing Wi-Fi default route and storage VLAN addresses before changes;
- installs only required packages, without a full host upgrade;
- installs the checksummed cephadm executable and digest-pinned Ceph image;
- creates a dedicated Ed25519 cephadm identity for `cloudadmin` under `/etc/ceph`;
- delegates a read of ceph-01's **public** cephadm key and authorizes it on the joining host without copying any private key;
- requires fresh `HEALTH_OK` and an unmanaged `osd.default` before joining;
- adds a reviewed host through its declared VLAN 30 address only when absent, with no `_admin` label;
- bootstraps only ceph-01 and only when its cluster configuration is absent;
- applies reviewed network, pool, placement, and memory settings only when their current values differ; and
- enables and verifies only the MGR `prometheus` module on ceph-01, with its reviewed management address, port, and scrape interval.

Repeated applies reported zero changes after each expansion, including ceph-03 registration on 2026-12-17. No second cluster, second MON, standby MGR, or automatic OSD specification was created.

### Read-only health and pool checks

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.204
sudo /usr/local/sbin/cephadm shell -- ceph -s
sudo /usr/local/sbin/cephadm shell -- ceph health detail
sudo /usr/local/sbin/cephadm shell -- ceph orch host ls
sudo /usr/local/sbin/cephadm shell -- ceph orch ps
sudo /usr/local/sbin/cephadm shell -- ceph osd tree
sudo /usr/local/sbin/cephadm shell -- ceph osd pool ls detail
sudo /usr/local/sbin/cephadm shell -- ceph osd map h0me-ssd probe
sudo /usr/local/sbin/cephadm shell -- ceph osd map h0me-hdd probe
```

Expect `HEALTH_OK`, all three registered hosts, one MON, one active MGR, and nine up/in OSDs after ceph-03 disk initialization. `HEALTH_WARN` with missing/down OSDs, failed host checks, USB resets, or reduced capacity is not a healthy result. During an intentional PG change, wait for the declared count and return to `HEALTH_OK`; do not disable warnings to hide a real registration or placement problem.

### Prometheus and Grafana observability

Ceph observability uses the existing monitoring stack rather than the Ceph dashboard or a second cephadm-managed Prometheus/Grafana deployment. Only ceph-01 opts in with `ceph_observability_enabled: true`. Its MGR `prometheus` module listens on `192.168.10.13:9283` with a 15-second scrape interval. The endpoint is read-only HTTP on management VLAN 10, exposes no CephX keyring or administrative API, and has the same unauthenticated transport boundary as node exporter. Do not expose it to Wi-Fi/LAN administration or the internet. The role writes the endpoint before initial enablement, disables response caching, and sets `stale_cache_strategy=fail`; a failed collection must fail the scrape rather than replay cached HEALTH_OK data.

Apply the reviewed scopes in order:

```bash
ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
./h0me-host site mgmt-01
```

Prometheus on mgmt-01 scrapes the endpoint as its single `ceph` target with `honor_labels: true`. Open **Ceph health** at **http://localhost:3000/d/h0me-ceph-health/ceph-health** while `./h0me-host tunnel` is running. It covers overall health, scrape freshness, MON quorum, OSD up/in/down/out counts, raw and pool capacity, per-OSD apply/commit latency, recovering PGs, and active health-check history. Every current-state query requires a successful scrape sample less than 60 seconds old; stat panels otherwise show `NO FRESH CEPH DATA`. Seven synthetic-tested alerts cover degraded health, MON quorum loss, down OSDs, raw capacity above 80%, failed scrapes, missing scrape/core-health series, and unexpected OSD daemon versions. See [Bare-metal host monitoring](bare-metal-monitoring.md#alert-rules-and-delivery) for exact thresholds and timing.

Only ceph-01 currently provides cluster-level telemetry. If that host or its MGR is down, no other host takes over metric collection: `CephScrapeFailing` or `CephMetricsMissing` reports the monitoring loss, while host-level telemetry fails independently. The documented one-MON/one-MGR layout does not itself trigger an alert. No RBD client, image, pool, failure-handling, OSD-stop, power, or destructive test is part of this integration.

### Destructive disk initialization

> **Warning:** `playbooks/ceph-osds.yml` permanently erases each approved disk and its previous LVM/BlueStore data. Never run it against a changed enclosure, cable, port, or disk without a fresh inventory and explicit approval.

The role requires an exact per-host approval phrase, physical-port paths, SMART model matches, exact byte capacities, unmounted filesystems, host registration, fresh `HEALTH_OK`, and an unmanaged `osd.default`. `/dev/sda`, the OS disk, is explicitly excluded. All Ceph administration is delegated to ceph-01, including for a non-admin expansion host; local tasks perform only physical disk checks.

For the already initialized ceph-01 disks, the reviewed command was:

```bash
ansible-playbook playbooks/ceph-osds.yml \
  --limit ceph-01 \
  --private-key ~/.ssh/h0me_cloud_admin \
  --extra-vars ceph_osd_approval=initialize-ceph-01-approved
```

For the reviewed ceph-02 Samsung SSD 850 EVO and WDC WD5000LPVT, the command was:

```bash
ansible-playbook playbooks/ceph-osds.yml \
  --limit ceph-02 \
  --private-key ~/.ssh/h0me_cloud_admin \
  --extra-vars ceph_osd_approval=initialize-ceph-02-approved
```

For the two reviewed ceph-03 HDDs, the command was:

```bash
ansible-playbook playbooks/ceph-osds.yml \
  --limit ceph-03 \
  --private-key ~/.ssh/h0me_cloud_admin \
  --extra-vars ceph_osd_approval=initialize-ceph-03-approved
```

Each disk is zapped individually. The role establishes the exact original baseline plus already registered approved devices, refuses unexpected OSD inventory, waits for the current device's own OSD metadata and up/in CRUSH node, and applies the reviewed media class. Existing OSD physical paths are skipped so a rerun cannot intentionally zap an active OSD again. A device zapped but not registered still requires the same explicit approval before retry. The final assertion requires exactly three OSDs for the ceph-01 inventory, exactly seven after ceph-02 expansion, and exactly nine after ceph-03 expansion.

The ceph-02 SSD initially had an old LV mapped to a removed kernel device, causing `EIO` during Ceph's standard zap. Raw-disk reads passed, and only that explicitly approved stale old-cluster LV was removed before retrying the standard playbook. Do not repeat zaps blindly or automate `lvremove`; any similar failure requires fresh physical and LVM evidence.

The separately approved Seagate ST9500420ASG had NTFS partitions that prevented Ceph's candidate inventory from accepting it. After explicit erasure approval, `sgdisk --zap-all` destroyed that partition table and Ceph's standard zap then succeeded. The later ST500LM021 replacement received the same explicitly approved residual-GPT cleanup before its standard zap. Separately, during disk replacement and before Seagate initialization, stale inactive RAID mappings left by the removed 2 TB disk were stopped as non-erasure host cleanup; no RAID data was initialized or erased. Do not automate partition-table or RAID erasure; each future case requires fresh evidence and approval. The replacement 2 TB disk later failed USB enumeration and was not added. The internal OS disk was never initialized.

Never use `ceph orch apply osd --all-available-devices`. Review the target's `host_vars` and repeat physical confirmation before any new initialization. The post-expansion rerun reported zero changes and skipped both zap and create tasks.

### Device-class pool management

`ceph_manage_pools` defaults to false and is enabled only on ceph-01. `ceph_pools` declares the exact names, media classes, PG count, replication policy, autoscaler setting, and application. Pool management reads existing rules and pools before creating anything, validates class-specific shadow roots and numeric rule IDs, and waits for asynchronous PG reconciliation and `HEALTH_OK`.

Do not change pool size/min-size, failure domain, or PG policy to hide a hardware or availability problem. Size 2/min-size 1 is a lab choice, not a guarantee of uninterrupted service.

## Secrets and administrative access

- `/etc/ceph/ceph.client.admin.keyring`: root-only Ceph administrator credential on `ceph-01`.
- `/etc/ceph/cephadm.id_ed25519`: root-only cephadm SSH private key on each host.
- `/etc/ceph/cephadm.id_ed25519.pub`: public key; ceph-01's public key is authorized for ceph-02 and ceph-03 through delegated Ansible reads.
- `/etc/ceph/ceph.conf`: non-secret client configuration; treat its cluster identity as private operational metadata.

Do not print, commit, copy into Git-ignored shared directories, or send private keys/CephX keyrings through chat. Do not give a new storage host the `_admin` label unless it specifically needs the Ceph CLI and its protected admin-keyring path.

## Add a storage host

The ceph-02 expansion is complete: installation, recovery access, common baseline, storage VLANs, cephadm registration, four OSDs, and device-class pools were validated. On 2026-12-17, ceph-03 passed the post-install verifier and received the common baseline, node exporter, VLANs 10/30/40, and non-admin cephadm registration. After a hardware replacement, the new adapter showed no Realtek H2C/power-mode errors. Both reviewed 500 GB HDDs passed SMART and short self-tests with zero CRC growth before explicit erasure approval, then became HDD-class OSDs 7 and 8. The role now supports SAT SMART access and preserves each existing device's actual hostname when validating multi-host baselines. Draining and re-adding ceph-03's crash-daemon-only, OSD-free host registration refreshed a stale device inventory before initialization; no automatic all-available-disks fallback was used. The final rerun skipped every destructive task and reported zero changes. No failure-handling expansion is implied.

For a future host:

1. Complete physical recovery, autoinstall, common baseline, and current-status review.
2. Assign and validate management and storage VLANs while preserving Wi-Fi default routing.
3. Inspect disks/SMART/partitions/LVM read-only and record exact physical-port identity, model, byte capacity, and media class. Existing data requires separate destructive approval.
4. Set its reviewed `ceph_join_existing`, baseline/final OSD counts, and exact device allowlist. Keep `ceph_bootstrap` and `ceph_manage_pools` false.
5. Apply `ceph.yml` for only that host and verify registration before any disk operation.
6. Initialize only separately approved devices with the per-host approval phrase and health gates.

One MON remains a single point of failure. With ceph-03 now registered and healthy, review three MONs, host failure domains, and pool size 3/min-size 2 as a separate migration with health gates and failure tests. Do not claim availability from logical host labels alone.

RBD client integration (#96) and complete backup/recovery operations (#98) remain unfinished. Ceph observability (#97) supplies metrics, dashboards, and alerts but does not complete those workstreams. The pool labels and placement probes do not provide clients or recovery evidence.

## Lifecycle and recovery boundaries

Ceph `20.2.5` is declared in `releases/manifest.yml` with its upstream release and estimated support dates. Upgrades require a new reviewed release, exact image digest, supported upgrade path, and health-gated cephadm rollout; major downgrades are unsupported.

No old-cluster recovery, full-host replacement, OSD restore, or production recovery-time objective has been tested. Backups must cover administrative configuration and the actual workload independently. See [Versioning and component lifecycle](versioning.md) for release rules and [Ceph storage discovery](ceph-storage-discovery.md) for the earlier, different disk-set assessment.
