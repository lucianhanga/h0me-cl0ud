# Ceph cluster architecture and operations

## Current verified state

Verified on 2026-12-23: `ceph-01`, `ceph-02`, and `ceph-03` are registered in one Ceph Tentacle `20.2.5` cluster through cephadm and Podman with **HEALTH_OK**, three MONs in quorum, three MGRs (one active and two standbys), nine up/in OSDs, and three RGW object gateways. The cluster has approximately 5.0 TiB of aggregate raw OSD capacity. Its 17 pools include the internal `.mgr` pool, the `h0me-ssd` and `h0me-hdd` RBD pools, three dedicated OpenStack RBD pools, and dedicated RGW data/metadata pools; all 129 PGs were active+clean after reconciliation. `cmp-01` has a validated least-privilege RBD client, but pool labels and client access do not provide production images, snapshots, backups, or OpenStack integration by themselves. The MGR `prometheus` modules supply read-only metrics to the existing monitoring stack, and the native Ceph dashboard provides a separate SSH-forwarded management interface. CephFS and the duplicate cephadm monitoring stack remain undeployed.

| Component | Current implementation |
| --- | --- |
| Administrative control host | `ceph-01` only; joining hosts receive no `_admin` label or administrator keyring |
| Registered hosts | `ceph-01` with `_admin`; `ceph-02` and `ceph-03` without `_admin` |
| MON/MGR | One MON and one MGR on each current Ceph host; three MONs in quorum and one active/two standby MGRs |
| Metrics endpoints | MGR `prometheus` modules at `192.168.10.13:9283`, `192.168.10.14:9283`, and `192.168.10.15:9283`; read-only HTTP on management VLAN 10 |
| Dashboard endpoints | Native HTTPS dashboard at `192.168.10.13:8443`, `192.168.10.14:8443`, and `192.168.10.15:8443`; SSH-forwarded access only |
| Object endpoints | RGW HTTPS at `192.168.10.13:9443`, `192.168.10.14:9443`, and `192.168.10.15:9443`; SSH-forwarded path-style S3 access only |
| Public/client network | `192.168.30.0/24`; MON `192.168.30.212`, ceph-02 `192.168.30.213`, ceph-03 `192.168.30.214` |
| Cluster network | `192.168.40.0/24`; OSDs use `192.168.40.212`, `192.168.40.213`, and `192.168.40.214` |
| Recovery/default route | Wi-Fi through `192.168.1.1`; not a Ceph data or dashboard-listener path |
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
| `h0me-openstack-images` | `default~ssd`, host failure domain, only SSD-class OSDs | 8 | 2/1 | Off | `rbd` |
| `h0me-openstack-volumes` | `default~ssd`, host failure domain, only SSD-class OSDs | 8 | 2/1 | Off | `rbd` |
| `h0me-openstack-vms` | `default~ssd`, host failure domain, only SSD-class OSDs | 8 | 2/1 | Off | `rbd` |

Ceph reported maximum available capacities of 664 GiB for `h0me-ssd` and 1.7 TiB for `h0me-hdd`; these are more useful for planning than the aggregate raw figure.

Ceph's `create-replicated ... default host CLASS` command creates the class-specific shadow roots shown above. Read-only `ceph osd map` probes confirmed that `h0me-ssd` placed an object on OSDs 2 and 3, while `h0me-hdd` used OSDs 0 and 6, with replicas on different hosts. These empty-pool placement checks do not constitute workload, failure, or recovery testing.

This is a constrained learning deployment. ceph-01 and ceph-02 external OSDs share ASMedia enclosures/hubs using USB 2 high-speed (480 Mb/s); ceph-03's two HDDs share a USB 3 enclosure path negotiated at 5 Gb/s. Three MONs provide quorum across the current hosts, but host failure domains do not remove shared host/USB dependencies, pool size 2/min-size 1 remains a lab choice, and Ceph replication is not a backup. OSD memory autotuning is disabled and the target remains 2 GiB per OSD; this target is not a hard memory limit or proof of compliance with hardware guidance. At the seven-OSD verification on 2026-12-16, ceph-02 reported approximately 7.5 GiB total RAM and 4 GiB swap, with 6.7 GiB available memory.

## RBD compute client on cmp-01

Ticket #96 validates direct block-storage access from `cmp-01` over VLAN 30. The client does not alter the existing pools or integrate Glance, Cinder, or Nova; `h0me-test-01` remains on local ephemeral storage.

| Setting | Reviewed implementation |
| --- | --- |
| Client identity | `client.cmp-01` with an `aes256k` key |
| Monitor capability | `profile rbd` |
| OSD capabilities | `profile rbd pool=h0me-ssd` and `profile rbd pool=h0me-hdd`, with no RGW or wildcard pool access |
| Client packages | `ceph-common` and `rbd-nbd` 20.2.5 from Ceph's signed `debian-20.2.5` Noble repository |
| Configuration | `/etc/ceph/ceph.conf`, non-secret mode `0644` |
| Keyring | `/etc/ceph/ceph.client.cmp-01.keyring`, root-only mode `0600` |
| Network | `192.168.30.211/24` on VLAN 30; Wi-Fi recovery remains unchanged |

The official Tentacle client is required because the cluster permits only `aes256k`. RBD-NBD provides user-space mapping without downgrading the cluster cipher policy, installing an unsupported legacy client, or requiring a kernel upgrade and reboot. NBD validation does not claim kernel-RBD compatibility.

Apply, check, and explicitly test the client from `ansible/`:

```bash
./h0me-ceph apply-rbd-client
./h0me-ceph check-rbd
./h0me-ceph accept-rbd
```

Setup delegates only CephX administration to `ceph-01`. It preserves the key when capabilities already match, validates exact pool scope, installs the protected keyring with its required trailing newline, and confirms both approved pools list successfully while `h0me-rgw-buckets-hot` returns `Operation not permitted`. Repeated apply and dry-run checks both reported zero changes.

`accept-rbd` is separate because it mutates a disposable image. Each run creates a unique 16 MiB format-2 image with only `layering`, maps it through NBD, resolves the exact device from the mapping inventory, writes and reads 1 MiB, and compares SHA-256 checksums. Cleanup rediscovers the device, unmaps it, requires zero matching mappings, deletes only that exact image, and verifies absence. Three explicit acceptance runs passed. A failed early mapping attempt was also cleaned up through Ansible after verifying no mapping remained.

Final Ceph status remained `HEALTH_OK` with nine up/in OSDs and 105 active+clean PGs. The compute check reported `ok=19`, and the existing VM passed console, DHCP, metadata, SSH, DNS, and HTTPS checks. RBD supports block devices directly, so MDS and CephFS are not required. Glance/Cinder/Nova storage integration, persistent workload backups, live migration, and availability testing remain separate work; #98 and #99 still cover recovery operations and host failure, MON quorum loss, and OSD recovery.

## OpenStack RBD integration

Epic #169 connects the existing Kolla-Ansible deployment to three dedicated SSD pools without changing RGW resources, global cipher policy, tenant networks, the existing image, or `h0me-test-01`. All three pools use host failure domains, eight PGs, size 2/min-size 1, autoscaler off, and application `rbd`.

| OpenStack service | Pool | Identity and exact OSD scope |
| --- | --- | --- |
| Glance | `h0me-openstack-images` | `client.glance`: `profile rbd pool=h0me-openstack-images` |
| Cinder | `h0me-openstack-volumes` | `client.cinder`: `profile rbd pool=h0me-openstack-volumes` |
| Nova | `h0me-openstack-vms`, plus Cinder attachment | `client.nova`: `profile rbd pool=h0me-openstack-vms`, `profile rbd pool=h0me-openstack-volumes` |

Each identity has `mon 'profile rbd'` and an `aes256k` key, with no wildcard, RGW, MDS, or manager-administration capability. The `openstack_ceph` role preserves keys when capabilities already match, reconciles drift, and writes protected custom configuration under `~/private/h0me-cl0ud/openstack/config/`. The management host reaches Ceph over VLAN 30 at `192.168.30.11/24`.

The stock Squid clients cannot authenticate to this cluster. Ansible therefore builds only Glance/Cinder images on mgmt-01 and Nova compute/libvirt images on cmp-01 from pinned official digests with exact Tentacle `20.2.5` packages. Other OpenStack images retain their standard tag. The custom libvirt image remains `USER root`, matching the stock startup contract. Glance file storage stays enabled for the existing image; Ceph is the default for new uploads. Cinder backup is disabled, and existing local Nova disks are not migrated.

After controller and compute convergence, use `./h0me-openstack ceph-accept` from `ansible/` for the explicit disposable lifecycle test described in [OpenStack compute and first VM](openstack-compute.md#disposable-ceph-acceptance). Use `./h0me-openstack vm-check` and `./h0me-ceph status` for non-mutating health checks. Do not disable the RBD backends while retained non-disposable Ceph-backed resources exist; migrate or delete those resources explicitly first.

On 2026-12-23, that acceptance completed `ok=3`, `failed=0`: Glance, Nova, and Cinder objects appeared in their exact pools, the disposable VM passed console/DHCP, and the image/VM/volume were all removed. The existing image remained readable, `h0me-test-01` passed its complete health check, and the cluster remained `HEALTH_OK` with 17 pools and 129 active+clean PGs.

## S3-compatible object storage

Three cephadm-managed RGW daemons serve the same default single-site realm/zone on the current Ceph hosts. They listen only on their management-VLAN addresses at TCP `9443`, with no HTTP, Wi-Fi/OOB, wildcard, ingress, or public listener. Objects use path-style S3 URLs and one of two storage classes:

| User-facing tier | S3 storage class | Dedicated data pool | CRUSH class | Logical quota |
| --- | --- | --- | --- | ---: |
| Hot | `STANDARD` | `h0me-rgw-buckets-hot` | SSD | 25 GiB |
| Cold | `STANDARD_IA` | `h0me-rgw-buckets-cold` | HDD | 250 GiB |

![Object owner using a verified SSH tunnel to three RGW daemons, with hot STANDARD SSD and cold STANDARD_IA HDD pools, existing monitoring, and optional owner lifecycle rules.](images/ceph-object-storage.svg)

New objects default to hot `STANDARD`. An owner selects cold storage explicitly with the S3 storage-class request header or equivalent SDK setting. An existing object can be moved deliberately with an S3 copy/replace operation selecting the other class.

**Objects do not transition or expire by default.** Ansible manages RGW infrastructure, not owner lifecycle policies. A bucket owner may use the S3 lifecycle API to create rules for a whole bucket or for objects selected by prefix/tags. Tags select matching rules; tagging alone does not transition anything. Without an owner-created rule, the object stays in its current tier. Lifecycle rules are bucket configuration, not independent policies embedded in each object.

The quotas cap logical stored bytes and are not physical reservations. At size 2, full hot/cold quotas correspond to approximately 50 GiB raw SSD and 500 GiB raw HDD plus metadata/overhead. Other pools on the same classes share that physical capacity. Adding a host or disk never raises these quotas or changes RGW placement automatically. Review current class usage, recovery headroom, and failure domains before changing a quota; a reduction below current stored bytes is refused.

Pool declarations cover the dedicated hot/cold/index/non-EC and support pools, `.rgw.root`, and the Tentacle runtime `default.rgw.control`, `default.rgw.meta`, and `default.rgw.log` pools. All use size 2/min-size 1, host failure domains, eight PGs, autoscaler off, and the `rgw` application label. Existing RBD pool policy and contents are not changed by object-storage reconciliation.

### Apply and inspect object storage

From `ansible/`:

```bash
./h0me-ceph apply-object-storage
./h0me-ceph status
./h0me-ceph pools
./h0me-ceph disks ceph-01
```

The apply action runs only the reviewed `ceph.yml` scope on ceph-01. The other commands are read-only. `disks` accepts one current Ceph host and verifies physical-port identity, exact model/capacity, SMART health, unmounted device state, and OSD mapping without starting self-tests. It offers no disk initialization, zap, or arbitrary Ceph command. Use the separately approved `ceph-osds.yml` process for destructive disk work.

### Connect an S3 client

Start a tunnel to a current Ceph host:

```bash
./h0me-ceph object-tunnel ceph-01
```

Keep it open and use **https://localhost:9443**. The wrapper prints the public CA-bundle path and an alternate-host command. If the selected host fails, stop the tunnel and repeat manually with `ceph-02` or `ceph-03`; active connections are not preserved, and alternate-host failure has not been tested.

The self-signed server certificate includes `localhost`, `127.0.0.1`, and all three management addresses as SANs. Configure the S3 client to trust `~/private/h0me-cl0ud/credentials/ceph-rgw-tls.crt`; do not disable TLS verification. The initial owner is `h0me-lab`, with its RGW-generated keys in `~/private/h0me-cl0ud/credentials/ceph-rgw-h0me-lab-credentials.json`. The directory is mode 0700 and secret files are mode 0600. Do not print or commit the private key or access/secret keys, and do not put them in `.env`.

With the tunnel running, the repository's acceptance client uses curl's SigV4 implementation without adding an AWS SDK dependency:

```bash
python3 ../script/ceph-s3-acceptance.py \
  --endpoint https://localhost:9443 \
  --credentials ~/private/h0me-cl0ud/credentials/ceph-rgw-h0me-lab-credentials.json \
  --cacert ~/private/h0me-cl0ud/credentials/ceph-rgw-tls.crt
```

It creates a unique private bucket, writes and reads hot/cold objects, verifies storage classes and listing, confirms that a fresh bucket has no lifecycle configuration, sets/reads/deletes a disabled owner rule, and cleans up its objects and bucket. It never enables a timed transition.

Verified on 2026-12-19: three RGWs ran on the exact management endpoints, real signed S3 acceptance and cleanup passed, and a repeated apply reported **zero changes** with identical certificate and credential checksums. Timed lifecycle execution, host/RGW failure, and transparent tunnel failover remain untested.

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
- applies reviewed network, pool, control-plane placement, and memory settings only when their current values differ;
- configures the local RGW realm/zone, hot/cold placement, quotas, TLS, three explicit RGW daemons, and the protected initial object owner without managing bucket lifecycle configuration;
- requires the explicit three-host MON/MGR placement, three MONs in quorum, and one active/two standby MGRs before continuing;
- configures and verifies the MGR `prometheus` module on all three current Ceph hosts with per-daemon management addresses, port 9283, and a 15-second scrape interval; and
- configures the native HTTPS dashboard on all three MGRs, including protected admin credentials, self-signed TLS, management-only per-daemon listeners, standby HTTP 503 behavior, and non-GET API auditing without payload logging.

Repeated applies reported zero changes after each expansion and again after dashboard deployment on 2026-12-18. No second cluster, unreviewed MON/MGR placement, or automatic OSD specification was created. Deliberate node or MON outage was not tested; the supervised MGR failover evidence is recorded below.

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

Expect `HEALTH_OK`, all three registered hosts, three MONs in quorum, one active/two standby MGRs, nine up/in OSDs, and 17 active+clean PGs. `HEALTH_WARN` with missing/down OSDs, failed host checks, USB resets, or reduced capacity is not a healthy result. During an intentional PG change, wait for the declared count and return to `HEALTH_OK`; do not disable warnings to hide a real registration or placement problem.

### Prometheus and Grafana observability

Ceph observability uses the existing monitoring stack rather than a second cephadm-managed Prometheus/Grafana deployment. All three current Ceph hosts opt in with `ceph_observability_enabled: true`. Their MGR `prometheus` modules listen on `192.168.10.13:9283`, `192.168.10.14:9283`, and `192.168.10.15:9283` with a 15-second scrape interval. These endpoints are read-only HTTP on management VLAN 10, expose no CephX keyring or administrative API, and have the same unauthenticated transport boundary as node exporter. Do not expose them to Wi-Fi/LAN administration or the internet. The role writes per-daemon endpoints, disables response caching, and sets `stale_cache_strategy=fail`; a failed collection must fail the scrape rather than replay cached HEALTH_OK data.

Apply the reviewed scopes in order:

```bash
ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
./h0me-host site mgmt-01
```

Prometheus on mgmt-01 scrapes all three endpoints as labeled targets in one `ceph` job with `honor_labels: true`. Only the active MGR supplies cluster metrics; standbys return successful empty responses. Open **Ceph health** at **http://localhost:3000/d/h0me-ceph-health/ceph-health** while `./h0me-host tunnel` is running. It covers overall health, scrape freshness, MON quorum, OSD up/in/down/out counts, raw and pool capacity, per-OSD apply/commit latency, recovering PGs, and active health-check history. Every current-state query requires a successful scrape sample less than 60 seconds old; stat panels otherwise show `NO FRESH CEPH DATA`. Seven synthetic-tested alerts cover degraded health, MON quorum loss, down OSDs, raw capacity above 80%, failed scrapes, missing scrape/core-health series, and unexpected OSD daemon versions. See [Bare-metal host monitoring](bare-metal-monitoring.md#alert-rules-and-delivery) for exact thresholds and timing.

`CephScrapeFailing` identifies an unavailable manager endpoint, while `CephMetricsMissing` fires only when no active manager supplies core health. All three targets and at least one fresh active core-health sample were verified on 2026-12-18. After the supervised MGR failover described below, Prometheus returned fresh core health from the new active ceph-03 manager and no Ceph alert fired. Host-level telemetry remains independent. No RBD client, image, pool, OSD-stop, power, or destructive test is part of this integration.

### Native Ceph dashboard

The native Ceph dashboard and Grafana's **Ceph health** dashboard are two web interfaces with different purposes, not two independent monitoring stacks. The native dashboard is the Ceph management interface; Grafana visualizes metrics from the existing MGR/Prometheus path. There is no embedded Grafana iframe, duplicate cephadm monitoring stack, public load balancer, or direct Wi-Fi/OOB dashboard listener.

From `ansible/`, start a forwarding-only SSH session to the currently active MGR host (ceph-01 is the default):

```bash
./h0me-host dashboard ceph-01
```

Keep that session open and open **https://localhost:8443**. Sign in as `admin` with the password in the operator laptop's protected file `~/private/h0me-cl0ud/credentials/ceph-dashboard-admin-password`. The credentials directory is mode 0700 and the password file is mode 0600. A root-only mode-0600 copy at `/etc/ceph/ceph-dashboard-admin-password` on ceph-01 supplies the initial account setup; routine applies do not reset an existing password. Never print or commit either file, and do not place the password in `.env`, command arguments, tickets, logs, or chat. Rotation requires a separate reviewed operation.

The generated certificate is self-signed with CN `ceph-dashboard` and no `localhost` subject alternative name. A browser opening the local URL can therefore warn about both an untrusted certificate and a hostname mismatch. This is an explicit lab limitation, not a reason to disable TLS verification or SSH host-key checking. A trusted internal CA or replacement certificate with an appropriate SAN requires separate reviewed work.

A standby MGR is configured with `standby_behaviour=error` and HTTP **503**, rather than redirecting the browser to an unreachable management address. If the selected host fails or returns 503, press Ctrl+C and repeat the command manually with another current Ceph host:

```bash
./h0me-host dashboard ceph-02
# or
./h0me-host dashboard ceph-03
```

Use read-only Ceph status to identify the active manager when the administrative control host is available; never force a manager transition to make a selected endpoint work. The exact dashboard destinations are `192.168.10.13:8443` for ceph-01, `192.168.10.14:8443` for ceph-02, and `192.168.10.15:8443` for ceph-03. The wrapper binds the laptop listener to `127.0.0.1`, uses strict SSH host-key checking and the configured private key, rejects non-Ceph/unknown/planned hosts, and changes neither routes nor trust.

The deployed topology, active-host SSH forwarding and HTTPS login, authenticated read-only health inspection, exact management listeners, current standby HTTP 503 responses, and zero-change applies were verified on 2026-12-18. After the supervised MGR failover, a real `h0me-host dashboard ceph-03` session returned HTTPS 200 with TLS verification. Wrapper tests with fake SSH also cover alternate-host argument and endpoint selection. No host outage was induced; alternate-host recovery is manual and operator-visible, not transparent application failover. Non-GET management API auditing is enabled and payload logging is disabled.

### Supervised MGR failover evidence

On 2026-12-18, with an initially healthy cluster, three MONs in quorum, nine up/in OSDs, and three healthy MGR scrape targets, the operator-approved test issued `ceph mgr fail ceph-01.brblpu`. This intentionally failed only the active manager; no host, MON, OSD, disk, or power operation was performed.

Ceph changed the active manager from ceph-01 to ceph-03 at `2026-12-18T16:40:01.872954+0000`, approximately 3.9 seconds after the command. ceph-01 and ceph-02 remained as standbys. The cluster stayed `HEALTH_OK` with nine up/in OSDs and 17 active+clean PGs. Prometheus returned a fresh `ceph_health_status=0` sample from ceph-03, and no Ceph alert fired. A real `h0me-host dashboard ceph-03` tunnel then returned HTTPS 200 from the dashboard with TLS verification result 0 using the exported public certificate. The tunnel was closed after the check.

This proves manager active/standby switching, fresh telemetry from the new active manager, and operator-selected dashboard access through another current Ceph host. It does **not** prove host failure, MON quorum loss, OSD recovery, transparent tunnel failover, or application availability under those untested conditions. The test required explicit approval; do not repeat it as a routine health check.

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
- `/etc/ceph/ceph.client.cmp-01.keyring`: root-only mode-0600 scoped RBD credential on `cmp-01`, restricted to `h0me-ssd` and `h0me-hdd` with an `aes256k` key.
- `~/private/h0me-cl0ud/openstack/config/{glance,cinder,nova}/`: mode-0600 service CephX keyrings and normalized non-secret Ceph configuration used by Kolla; no private key material is stored in Git.
- `~/private/h0me-cl0ud/credentials/ceph-dashboard-admin-password`: initial native-dashboard admin password on the operator laptop, in a mode-0700 directory with file mode 0600.
- `/etc/ceph/ceph-dashboard-admin-password`: root-only mode-0600 initial-password input on ceph-01; the dashboard private key remains inside Ceph's protected configuration.
- `~/private/h0me-cl0ud/credentials/ceph-rgw-tls.key`: RGW TLS private key, generated once locally with mode 0600 and never printed.
- `~/private/h0me-cl0ud/credentials/ceph-rgw-tls.crt`: public RGW certificate/CA bundle with localhost, loopback, and current management-address SANs.
- `~/private/h0me-cl0ud/credentials/ceph-rgw-h0me-lab-credentials.json`: RGW-generated S3 access/secret keys for the initial `h0me-lab` owner, mode 0600. Routine applies do not rotate it.

Do not print, commit, copy into Git-ignored shared directories, or send private keys/CephX keyrings/dashboard passwords through chat. Do not give a new storage host the `_admin` label unless it specifically needs the Ceph CLI and its protected admin-keyring path.

## Add a storage host

The ceph-02 expansion is complete: installation, recovery access, common baseline, storage VLANs, cephadm registration, four OSDs, and device-class pools were validated. On 2026-12-17, ceph-03 passed the post-install verifier and received the common baseline, node exporter, VLANs 10/30/40, and non-admin cephadm registration. After a hardware replacement, the new adapter showed no Realtek H2C/power-mode errors. Both reviewed 500 GB HDDs passed SMART and short self-tests with zero CRC growth before explicit erasure approval, then became HDD-class OSDs 7 and 8. The role now supports SAT SMART access and preserves each existing device's actual hostname when validating multi-host baselines. Draining and re-adding ceph-03's crash-daemon-only, OSD-free host registration refreshed a stale device inventory before initialization; no automatic all-available-disks fallback was used. The final rerun skipped every destructive task and reported zero changes. No failure-handling expansion is implied.

For a future host:

1. Complete physical recovery, autoinstall, common baseline, and current-status review.
2. Assign and validate management and storage VLANs while preserving Wi-Fi default routing.
3. Inspect disks/SMART/partitions/LVM read-only and record exact physical-port identity, model, byte capacity, and media class. Existing data requires separate destructive approval.
4. Set its reviewed `ceph_join_existing`, baseline/final OSD counts, and exact device allowlist. Keep `ceph_bootstrap` and `ceph_manage_pools` false.
5. Apply `ceph.yml` for only that host and verify registration before any disk operation.
6. Initialize only separately approved devices with the per-host approval phrase and health gates.

Three MONs and three MGRs now span the current Ceph hosts, and the supervised MGR failover above verified manager switching and alternate-host dashboard access. RGW placement is likewise an explicit three-host list; adding a storage host does not add an RGW or change object quotas until separately reviewed. Deliberate MON quorum loss, host failure, and OSD recovery remain untested. Host failure domains and the three-host control plane do not remove shared USB dependencies or prove application availability; the workload pools retain size 2/min-size 1. Review any pool-policy migration separately with health gates and approved failure tests. Do not claim availability from logical host labels alone.

RBD client integration (#96) is validated on `cmp-01` through the scoped NBD workflow above, and epic #169 supplies the separate OpenStack service integration. Complete backup/recovery operations (#98) and the remaining failure tests (#99) remain unfinished. Ceph observability (#97) supplies metrics, dashboards, and alerts but does not complete those workstreams. Pool labels, placement probes, and client I/O do not provide recovery evidence.

## Lifecycle and recovery boundaries

Ceph `20.2.5` is declared in `releases/manifest.yml` with its upstream release and estimated support dates. Upgrades require a new reviewed release, exact image digest, supported upgrade path, and health-gated cephadm rollout; major downgrades are unsupported.

No old-cluster recovery, full-host replacement, OSD restore, or production recovery-time objective has been tested. Backups must cover administrative configuration and the actual workload independently. See [Versioning and component lifecycle](versioning.md) for release rules and [Ceph storage discovery](ceph-storage-discovery.md) for the earlier, different disk-set assessment.
