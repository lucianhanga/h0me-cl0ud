# Initial ceph-01 cluster design

## Intent

Issues #92–#95 create the first Ceph host on the existing Ubuntu/Ansible baseline, initialize the three reviewed external disks for a new cluster, and document how later storage hosts join. RBD client integration (#96), Ceph observability (#97), full backup/recovery operations (#98), and additional hosts (#99) remain separate work.

## Current constraints

- Only `ceph-01` is current; `ceph-02` and `ceph-03` remain planned and must not be contacted.
- ceph-01 has four CPU threads and approximately 12 GB RAM. Current Ceph guidance totals approximately 12.7 GiB for two OSDs and one MON before MGR/OS overhead, so this is an explicitly constrained learning deployment.
- The three external disks share an ASMedia enclosure and AS2107 hub using USB 2 high-speed (480 Mb/s). This is an accepted lab limitation, not a production storage design.
- The current disks are a 1 TB WD Red HDD, a 500 GB Toshiba HDD, and a 1 TB Samsung 860 QVO SSD. All contain old BlueStore/LVM metadata from one previous cluster. They are not empty and no old cluster recovery is intended.
- Wi-Fi remains the default internet and recovery route. VLAN 30 (`192.168.30.0/24`) carries Ceph public/client traffic; VLAN 40 (`192.168.40.0/24`) carries cluster replication/recovery traffic.
- No host, disk, USB, quorum, power, switch, or site redundancy is claimed.

## Approaches

1. **Pinned cephadm with separate control-plane and OSD playbooks (selected).** This matches the project's lifecycle model and Ceph's supported orchestration path. It gives a reproducible baseline while keeping destructive disk work behind a separate approval gate.
2. **Distribution packages and manual Ceph configuration.** Rejected because Ubuntu's packages do not provide the selected release and manual daemon configuration would be harder to repeat and upgrade safely.
3. **Recover the previous cluster found on the disks.** Rejected by the requested new-cluster scope. Existing metadata will be destroyed only after device reconfirmation and explicit initialization approval.

## Release and orchestration

- Ceph Tentacle `20.2.5`, released upstream on 2026-11-02 with estimated support through 2027-06-01.
- cephadm downloaded from `https://download.ceph.com/rpm-tentacle/el9/noarch/cephadm` with SHA-256 `4cc603527d44ad8e753e1ed8a8e65cdcc05584fed74d1407425e0ae17ae13f55`.
- Container image `quay.io/ceph/ceph:v20.2.5@sha256:4337ac8ac81d40df136e5eac92ca53bb52360a5e039f3d1f7935e729eb5ef42c`.
- Podman, Chrony, LVM2, smartmontools, curl, CA certificates, Python 3, and systemd satisfy prerequisites without a full host upgrade.

## Control plane

Bootstrap only `ceph-01` with MON address `192.168.30.212`, public network `192.168.30.0/24`, and cluster network `192.168.40.0/24`. Use `--single-host-defaults`; initial pools therefore use OSD failure domains, size two, and min-size one. These settings allow a degraded single-host lab and provide no host-level availability.

Disable Ceph's dashboard and its duplicate monitoring stack. The existing #97 ticket will integrate Ceph metrics with the established monitoring system. Do not expose Ceph administration through Wi-Fi or the internet.

Create a dedicated Ed25519 cephadm key under `/etc/ceph` with restrictive permissions for the `cloudadmin` orchestrator user. Store CephX/admin keyrings only on the required host paths with root-only access. Never print or commit private keys, keyring contents, or bootstrap output.

Disable OSD memory autotuning and set an initial per-OSD target of 2 GiB. Measure actual use before changing it. Do not present this as meeting production hardware guidance.

## Destructive OSD initialization

Use only the three physical-port paths recorded in `ansible/inventory/host_vars/ceph-01.yml`. Each entry includes an expected model and exact byte capacity. A separate playbook requires `ceph_osd_approval=initialize-ceph-01-approved` and, for every device:

1. Resolve its physical-port path and reject the OS disk or any unexpected device.
2. Require the expected model and byte capacity from SMART/lsblk.
3. Reject mounted filesystems or ambiguous/non-USB paths.
4. Zap only that explicit disk with `--force`, then create one OSD through cephadm.
5. Wait for the expected number of registered/up/in OSDs before continuing.

Do not use `--all-available-devices`. After initialization, mark `osd.default` unmanaged so later disk attachment cannot silently create another OSD. Any path or hardware change requires a new review and explicit approval.

## Expansion model

A new storage host must first be physically available, marked current, onboarded through the common baseline, and assigned the required VLANs. Repeat read-only disk discovery and approve its exact devices separately. Add the host to cephadm, then expand MON/MGR and OSD placement with health gates.

The three-host target changes quorum and pool policy deliberately: three MONs on independent hosts and host failure-domain pools of size three/min-size two. Migrate pool policy only after all three hosts and their OSDs are healthy. Never infer availability from host count alone; controlled maintenance/failure evidence belongs to #99.

## Recovery and lifecycle

Document administrative access, health checks, safe host addition, destructive-operation recovery, and limitations. Ceph replication is not a backup. No old-cluster recovery, full-host replacement, binary restore, or production RTO is claimed.

After deployment, publish a new CalVer cloud release and mark Ceph `20.2.5` supported on `ceph-01`; never alter an existing published release in place.
