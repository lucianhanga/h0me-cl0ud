# Ceph cluster architecture and operations

## Current verified state

Verified on 2026-12-11: `ceph-01` runs Ceph Tentacle `20.2.5` through cephadm and Podman with **HEALTH_OK**, one MON, one active MGR, and three up/in OSDs. The cluster has approximately 2.3 TiB of aggregate raw OSD capacity; size-two replication leaves less usable capacity. One internal manager pool exists. No tenant RBD pool, compute client, CephFS, object gateway, Ceph dashboard, or duplicate monitoring stack has been deployed.

| Component | Current implementation |
| --- | --- |
| Control host | `ceph-01` only |
| MON/MGR | One of each; explicit single-host placement |
| Public/client network | `192.168.30.0/24`; MON `192.168.30.212` |
| Cluster network | `192.168.40.0/24`; OSDs use `192.168.40.212` |
| Recovery/default route | Wi-Fi through `192.168.1.1`; not a Ceph data path |
| OSD 0 | WD Red 1 TB, class `hdd` |
| OSD 1 | Toshiba 500 GB, class `hdd` |
| OSD 2 | Samsung 860 QVO 1 TB, class `ssd` |
| Pool policy | OSD failure domain, default size 2/min-size 1 |
| OSD service | `osd.default` is unmanaged to prevent automatic future disk consumption |

The Samsung SSD initially inherited class `hdd` because the USB enclosure reports all devices as rotational. The OSD playbook explicitly verifies and corrects media classes; do not infer actual media type from the enclosure.

This is a constrained learning deployment. All OSDs share one host and an ASMedia enclosure/hub using USB 2 high-speed (480 Mb/s). One MON has no quorum redundancy, one host has no failure tolerance, and one USB path can remove every OSD. Ceph replication is not a backup. Current Ceph hardware guidance exceeds the host's combined MON/OSD RAM recommendation, so OSD memory autotuning is disabled and the initial target is 2 GiB per OSD.

## Ansible operations

Run commands from `ansible/` on the development machine. Playbooks target only inventory hosts that are both `ceph` and `current`; planned hosts are never selected.

### Prerequisites and control plane

```bash
ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
```

The role:

- verifies the existing Wi-Fi default route and storage VLAN addresses before changes;
- installs only required packages, without a full host upgrade;
- installs the checksummed cephadm executable and digest-pinned Ceph image;
- creates a dedicated Ed25519 cephadm identity for `cloudadmin` under `/etc/ceph`;
- bootstraps only when `/etc/ceph/ceph.conf` is absent;
- binds MON/public traffic to VLAN 30 and cluster traffic to VLAN 40;
- disables the dashboard and duplicate monitoring stack; and
- applies reviewed network, pool, placement, and memory settings only when their current values differ.

A rerun skips bootstrap and preserves the existing cephadm identity. It does not rotate CephX keys or create another cluster.

### Read-only health checks

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.204
sudo /usr/local/sbin/cephadm shell -- ceph -s
sudo /usr/local/sbin/cephadm shell -- ceph health detail
sudo /usr/local/sbin/cephadm shell -- ceph orch host ls
sudo /usr/local/sbin/cephadm shell -- ceph orch ps
sudo /usr/local/sbin/cephadm shell -- ceph osd tree
```

Expect `HEALTH_OK`, one MON, one active MGR, and three up/in OSDs. `HEALTH_WARN` with missing/down OSDs, failed host checks, USB resets, or reduced capacity is not a healthy result. After the initial bootstrap, cephadm's stray-daemon check may take one refresh interval to clear; do not disable the warning to hide a real registration problem.

### Destructive disk initialization

> **Warning:** `playbooks/ceph-osds.yml` permanently erases each approved disk and its previous LVM/BlueStore data. The current three disks contained an old cluster, which was intentionally not recovered. Never run this playbook against a changed enclosure, cable, port, or disk without a fresh inventory and explicit approval.

The exact reviewed command used for the current three disks was:

```bash
ansible-playbook playbooks/ceph-osds.yml \
  --limit ceph-01 \
  --private-key ~/.ssh/h0me_cloud_admin \
  --extra-vars ceph_osd_approval=initialize-ceph-01-approved
```

The approval phrase is a safety interlock, not a password. Running without it fails before device discovery. The playbook then requires exact physical-port paths, SMART model matches, exact byte capacities, and no mounted filesystems. `/dev/sda`, the OS disk, is explicitly excluded.

Each disk is zapped individually. The role waits for Ceph to report it available, requires an explicit `Created osd(s)` result, waits for it to be up/in, and applies the reviewed media class. Existing OSD physical paths are skipped during recovery so a partially applied run cannot zap an active OSD again. A device that was zapped but not registered still requires the same explicit approval before a retry.

Never use `ceph orch apply osd --all-available-devices`. `osd.default` is left unmanaged after initialization. Review `ansible/inventory/host_vars/ceph-01.yml` and repeat physical confirmation before any new initialization.

## Secrets and administrative access

- `/etc/ceph/ceph.client.admin.keyring`: root-only Ceph administrator credential on `ceph-01`.
- `/etc/ceph/cephadm.id_ed25519`: root-only cephadm SSH private key.
- `/etc/ceph/cephadm.id_ed25519.pub`: public key that may be authorized for `cloudadmin` on a future current storage host.
- `/etc/ceph/ceph.conf`: non-secret client configuration; treat its cluster identity as private operational metadata.

Do not print, commit, copy into Git-ignored shared directories, or send private keys/CephX keyrings through chat. Do not give a new storage host the `_admin` label unless it specifically needs the Ceph CLI and its protected admin-keyring path.

## Add a storage host

The next expansion is a two-stage learning exercise, not automatic high availability. On 2026-12-14, `ceph-02` completed autoinstall, passed the existing host validator, and reached a zero-change common baseline. Its wired management and storage networking also passed the storage playbook and full network audit. It is not yet a Ceph cluster member, and read-only inspection found only its internal OS disk; no external OSD disks are attached. `ceph-03` remains planned and must not be contacted.

### 1. Onboard and network the host

1. Physically connect the host, confirm independent recovery, and complete the normal autoinstall/common baseline.
2. Change its inventory status to `current` only after it is actually available. Never contact it while planned.
3. Assign VLAN 10 management and VLANs 30/40 storage addresses through the reviewed host variables and switch configuration. The Ceph role reads each host's `storage_interface`, `storage_vlans`, and `ceph_expected_default_route`; it does not assume ceph-01's addresses. Preserve Wi-Fi default routing.
4. Run `playbooks/storage-network.yml` for that host and verify connectivity before Ceph installation.
5. Repeat read-only disk/SMART/partition/LVM discovery. Record a new physical-port allowlist with exact model, byte capacity, and media class. Existing data requires separate destructive approval.

### 2. Establish cephadm access

Authorize only the **public** cephadm key for `cloudadmin` on the new host using the reviewed secure-access process. The public key is `/etc/ceph/cephadm.id_ed25519.pub` on `ceph-01`; the corresponding private key must never leave its protected path.

Apply prerequisites to the newly current host:

```bash
ansible-playbook playbooks/ceph.yml --limit ceph-02 --private-key ~/.ssh/h0me_cloud_admin
```

This installs only local prerequisites and generates the host's orchestrator identity. `ceph_bootstrap` defaults to `false`, so no second cluster is created; only `ceph-01` explicitly enables it. Add the host to the existing cluster in the next step before interpreting its local configuration as cluster membership.

On `ceph-01`, add the new host's VLAN 30 address without `_admin`:

```bash
sudo /usr/local/sbin/cephadm shell -- \
  ceph orch host add ceph-02 <ceph-02-vlan30-address>
```

Then verify `ceph orch host ls`, SSH/orchestrator health, and `ceph -s`. Initialize only that host's separately approved devices and confirm that no OSD specification matches them implicitly. Do not use the current `osd.default` service as a template for another host.

### 3. Expand quorum and pool policy deliberately

With two hosts, one MON remains a single point of failure; a two-MON cluster has no safe majority. Do not claim host-level availability or switch to size 3/min-size 2 yet. A standby MGR can be considered independently of MON quorum.

After a third current storage host is healthy:

- place three MONs on independent hosts and set `ceph_control_plane_counts.mon` to `3` before rerunning the control-plane role; keep `mgr` at the separately reviewed count;
- use host failure domains and pool size 3/min-size 2;
- migrate pool settings with health gates and reviewed capacity/recovery time; and
- perform separately authorized maintenance/failure tests before claiming availability.

These later steps belong to #99. RBD client integration (#96), Ceph observability (#97), and complete backup/recovery operations (#98) remain unfinished and must not be inferred from this initial cluster.

## Lifecycle and recovery boundaries

Ceph `20.2.5` is declared in `releases/manifest.yml` with its upstream release and estimated support dates. Upgrades require a new reviewed release, exact image digest, supported upgrade path, and health-gated cephadm rollout; major downgrades are unsupported.

No old-cluster recovery, full-host replacement, OSD restore, or production recovery-time objective has been tested. Backups must cover administrative configuration and the actual workload independently. See [Versioning and component lifecycle](versioning.md) for release rules and [Ceph storage discovery](ceph-storage-discovery.md) for the earlier, different disk-set assessment.
