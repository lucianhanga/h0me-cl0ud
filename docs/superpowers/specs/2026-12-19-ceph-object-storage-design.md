# Ceph object storage with owner-controlled lifecycle design

## Intent

Issue #143 adds S3-compatible object storage to the existing Ceph Tentacle cluster. The service will provide a small SSD-backed hot tier and a larger HDD-backed cold tier without changing the existing RBD pools or consuming newly added capacity automatically.

The object owner, not the infrastructure playbook, decides lifecycle behavior. By default an object remains in its original storage class indefinitely: the deployment installs no transition or expiration rule. An owner can explicitly choose a storage class when writing an object and can manage S3 lifecycle rules for buckets they own.

This is a constrained home-lab deployment. It does not claim production availability, transparent failover, or backup merely because Ceph replicates data.

## Goals

- Manage RGW pools, placement, service specifications, TLS, and the initial object user through idempotent Ansible tasks.
- Run one RGW daemon on each of `ceph-01`, `ceph-02`, and `ceph-03`, selected explicitly from current inventory.
- Expose `STANDARD` on SSD as the default hot class and `STANDARD_IA` on HDD as an explicitly selectable cold class.
- Apply logical data-pool quotas of **25 GiB hot** and **250 GiB cold**, with no automatic expansion.
- Preserve `h0me-ssd`, `h0me-hdd`, their RBD application labels, and their contents.
- Provide verified HTTPS through an operator-selected SSH tunnel, with no Wi-Fi/OOB or internet listener.
- Let bucket owners manage their own lifecycle configuration through S3; install no lifecycle rule by default.
- Add guarded, discoverable Ceph status, disk-inventory, pool, apply, and object-tunnel commands without weakening existing disk-initialization controls.
- Reuse the existing MGR/Prometheus/Grafana monitoring stack and document capacity growth and failure boundaries.

## Non-goals and anti-goals

- No automatic hot-to-cold transition, expiration, deletion, or lifecycle policy installed by Ansible.
- No Ansible management or reset of owner bucket policies, object tags, object storage-class choices, or lifecycle configurations after RGW deployment.
- No multisite realm, second Ceph cluster, CephFS/MDS deployment, RBD client integration, or new backup system.
- No ingress/HAProxy/keepalived virtual IP, public S3 endpoint, wildcard virtual-host bucket addressing, or transparent client failover.
- No changes to pool size/min-size, failure domain, OSD membership, disk initialization, host power, firewall, or SSH trust outside this reviewed scope.
- No credentials, private keys, object payloads, or lifecycle test data in Git, tickets, logs, or chat.
- No claim that pool quotas reserve physical space or that the separate pool `MAX AVAIL` values are additive.

## Current state and constraints

The cluster has three current Ceph hosts, three MONs, three MGRs, nine up/in OSDs, and approximately 5.0 TiB raw capacity. At the 2026-12-19 read-only check, `h0me-ssd` and `h0me-hdd` both contained 0 B; Ceph reported 664 GiB and approximately 1.7 TiB of `MAX AVAIL`, respectively. Those values describe shared device-class capacity, not independent reservations.

Only `ceph-01` has the administrative Ceph keyring. The `osd.default` service is deliberately unmanaged, and disk initialization has separate exact-identity and explicit-approval gates. Existing workload pools use size 2/min-size 1 and host failure domains. Shared hosts and USB enclosures remain failure and performance limitations.

The deployed Ceph Tentacle documentation supports RGW storage classes and S3 bucket lifecycle configuration. Its RGW service specification supports inline TLS material and generated certificates, but not the newer certificate-manager interface described in the latest upstream documentation. The operator laptop has curl with AWS Signature Version 4 support and OpenSSL; it does not currently have the AWS CLI, s3cmd, or boto3. The implementation will use the existing curl/OpenSSL capabilities rather than add an unreviewed client dependency.

Upstream references:

- [Ceph Tentacle placement targets and storage classes](https://docs.ceph.com/en/tentacle/radosgw/placement/)
- [Ceph Tentacle RGW service deployment](https://docs.ceph.com/en/tentacle/cephadm/services/rgw/)
- [Ceph S3 API compatibility](https://docs.ceph.com/en/latest/radosgw/s3/)

## Approaches considered

### Selected: focused Ansible object-storage tasks plus a guarded `h0me-ceph` wrapper

Keep `h0me-host` generic. Add a Ruby `ansible/h0me-ceph` entry point for Ceph-specific read-only inspection, explicitly selected object-service apply, and SSH forwarding. Keep the desired pools, quotas, storage classes, daemon placement, ports, and certificate paths in reviewed Ansible inventory/defaults.

A focused `roles/ceph/tasks/object_storage.yml` will orchestrate the work and reuse or extend the existing validated pool machinery rather than duplicate it. Smaller task files may separate pool, placement, TLS/user, and audit concerns. All Ceph control operations delegate to `ceph-01`; no administrator keyring is copied to another host.

This gives the operator discoverable commands while keeping Ansible as the source of truth. The wrapper will not expose arbitrary Ceph commands or direct ad-hoc pool changes.

### Rejected: extend `h0me-host` with all Ceph workflows

This would avoid a second entry point but mix generic host lifecycle and recovery operations with storage-service and disk inspection. A separate wrapper makes the trust and scope boundary clearer.

### Rejected: direct Ansible and Ceph commands only

This requires less wrapper code but is less discoverable and makes unsafe ad-hoc pool, quota, and placement changes more likely. Existing disk guards also should not depend on an operator remembering a long command.

### Selected access approach: per-host RGW with manual SSH alternate-host recovery

Deploy RGW on all three current Ceph hosts and let the operator select a host for the local tunnel. If that host fails, stop the tunnel and repeat with another current Ceph host. Active connections are not preserved and clients must retry.

An ingress service with HAProxy/keepalived would add a virtual-IP and failover stack that is unnecessary for the selected lab access model. Direct Wi-Fi/OOB exposure would violate the management boundary.

## Pool and capacity policy

Create dedicated RGW pools with a consistent `h0me-rgw-` naming prefix. Do not place object data in `h0me-ssd` or `h0me-hdd`.

- The `STANDARD` data pool uses only SSD-class OSDs and has a logical `quota_max_bytes` of 25 GiB (`26843545600` bytes).
- The `STANDARD_IA` data pool uses only HDD-class OSDs and has a logical `quota_max_bytes` of 250 GiB (`268435456000` bytes).
- Small RGW root, control, metadata, log, bucket-index, and multipart/non-EC pools use SSD-class OSDs. Their exact Tentacle-required names may be settled by the builder after reading the effective default zone/zonegroup configuration; all must be explicitly declared and validated.
- Every new pool is replicated with size 2/min-size 1, host failure domain, eight initial PGs, autoscaler off, and only the `rgw` application label. Existing RBD declarations remain byte-for-byte equivalent in policy.
- Pool creation and reconciliation require fresh `HEALTH_OK`, exact reviewed current hosts, class-specific CRUSH rules, and final read-back validation. No automatic all-available-device behavior is enabled.

At full quotas and size 2, object data consumes approximately 50 GiB raw SSD and 500 GiB raw HDD, plus metadata and normal Ceph overhead. Quotas cap logical stored bytes; they do not reserve space. Other pools on the same class can still exhaust physical capacity first.

When a host or disk is added, only reviewed inventory and OSD declarations change. Pool quotas and RGW host placement remain unchanged until separately reviewed. A quota increase requires current class usage, free capacity, failure-domain, and recovery-headroom review. A quota decrease below current stored data is refused. Operators inspect the resulting state before applying it; there is no background quota reconciliation outside Ansible.

## Storage classes and owner-controlled lifecycle

The default placement target remains in use, with `STANDARD` mapped to the SSD data pool and `STANDARD_IA` added as the HDD-backed class. These names follow Ceph's guidance for S3 client compatibility. New objects use `STANDARD` unless the owner explicitly supplies `STANDARD_IA` through the S3 storage-class request header or equivalent SDK option.

An owner can move an existing object by an explicit S3 copy/replace operation that selects the other class; a storage-class change is not presented as an in-place metadata edit. Bucket placement and object storage class are different concepts, and this design does not add extra bucket placement targets.

Lifecycle management has the following contract:

1. Ansible creates and verifies RGW infrastructure only. It does not call `PutBucketLifecycleConfiguration` for owner buckets and does not overwrite or remove their lifecycle configuration during convergence.
2. A bucket owner may use the S3 lifecycle API on buckets they own. Rules may cover a whole bucket or select objects by prefix and tags. S3 does not attach an independent lifecycle policy directly to each object.
3. The owner chooses transition and expiration actions. With no owner-created rule, there is no transition and no expiration; the object remains in its current class.
4. Object tags can select an owner-defined lifecycle rule, but tagging alone does not create a transition. Documentation will show this distinction without managing tags as infrastructure configuration.
5. A full destination pool can reject a write or transition. Monitoring and owner-visible errors must remain visible; automation must not silently raise the quota or delete data.

No timed lifecycle transition is required for acceptance. Tests will prove that a new bucket has no default lifecycle configuration, that initial hot/cold selection works, and that an owner can set, read, and delete a **disabled** lifecycle rule without scheduling a real transition.

## RGW placement and network listeners

The RGW service specification explicitly lists `ceph-01`, `ceph-02`, and `ceph-03` from reviewed current inventory. A future Ceph host is not selected automatically.

Each daemon listens for HTTPS on TCP port **9443** on its own management-VLAN address. The service network restriction is `192.168.10.0/24`, with binding limited to that network. No HTTP companion port, wildcard listener, Wi-Fi/OOB listener, or internet exposure is configured. Storage client and replication traffic otherwise retain the existing VLAN 30/40 design.

The operator starts a tunnel from `ansible/`:

```bash
./h0me-ceph object-tunnel ceph-01
```

The wrapper binds only `127.0.0.1:9443`, uses the configured private key and strict SSH host-key checking, and forwards to the selected host's management-VLAN RGW endpoint. The S3 endpoint is `https://localhost:9443`. If the selected host is unavailable, the operator stops the tunnel and repeats with `ceph-02` or `ceph-03`. This is manual recovery, not transparent failover, and deliberate host/RGW failure is not part of routine validation.

Clients use path-style bucket URLs; virtual-host bucket addressing and wildcard DNS are not required.

## TLS and object-user credentials

Ansible will create a self-signed server certificate and private key once in the persistent private archive on the operator machine:

- `~/private/h0me-cl0ud/credentials/ceph-rgw-tls.key` — private key, mode 0600;
- `~/private/h0me-cl0ud/credentials/ceph-rgw-tls.crt` — public certificate, explicitly used as the client's CA bundle;
- `~/private/h0me-cl0ud/credentials/ceph-rgw-h0me-lab-credentials.json` — initial object user's generated access/secret keys, mode 0600.

These are proposed names and the initial user name `h0me-lab` is a design choice, not an additional user requirement. The containing directory remains mode 0700 and is included in the existing private-archive backup/recovery process. Secret values never go in `.env`.

The certificate SAN includes `localhost`, `127.0.0.1`, and every reviewed current RGW management address. This permits normal hostname verification through the tunnel. Clients use `--cacert`/the equivalent CA-bundle setting; disabling TLS verification is forbidden. OpenSSL generation and Ansible handling must not print private material. Temporary remote specs containing the inline key are root-only, passed with `no_log`, and removed after cephadm applies them. The certificate/key are not regenerated on routine applies; rotation is a separate reviewed operation.

The initial RGW user is created only if absent, using RGW-generated access and secret keys returned through a protected, `no_log` read. The credentials are saved to the private archive without printing them. Existing keys are not rotated or reset by convergence. This user owns the validation bucket and its objects; additional users, tenants, and identity federation are outside this ticket.

## Operational commands

The initial `h0me-ceph` surface is deliberately small:

```text
h0me-ceph status                    Read cluster, daemon, and health state
h0me-ceph pools                     Read pool classes, usage, availability, and quotas
h0me-ceph disks HOST                Read physical disk identity, health, mounts, and OSD mapping
h0me-ceph object-tunnel [HOST]      Forward verified local HTTPS to a current RGW host
h0me-ceph apply-object-storage      Run the reviewed Ansible object-storage scope on ceph-01
```

All host arguments reject unknown or planned hosts. Status and disk commands make no configuration changes and start no SMART self-test. Disk initialization remains exclusively in `ceph-osds.yml` with its existing exact approval phrase and device safeguards; `h0me-ceph` neither bypasses nor wraps that destructive action.

`apply-object-storage` is an explicit operator action, not an automatic response to new capacity. It runs health, inventory, pool-policy, and configuration checks before changing RGW. Check/read-only output must not be described as post-apply proof. The exact Ansible task and test helper decomposition is left to the implementation plan.

## Monitoring and auditing

Reuse the active MGR's existing Prometheus endpoint and the mgmt-01 monitoring host. Do not deploy cephadm's duplicate monitoring stack.

- Extend the existing Ceph Grafana view with named hot/cold pool rows, stored bytes, logical quota, percentage used, and maximum available capacity. Every value retains its pool label and freshness gate.
- Add RGW daemon/request/error/queue panels only for metrics confirmed on the deployed Tentacle release. Idle request counters are not treated as proof of daemon failure.
- Add a synthetic-tested warning when a declared object data pool exceeds 80% of its logical quota for 15 minutes, and critical coverage for missing RGW service telemetry using confirmed metadata/health series.
- Extend the audit with exact RGW daemon placement/listeners, effective storage-class-to-pool mappings, pool quotas, HTTPS health, and the absence of unintended HTTP/Wi-Fi listeners.
- Keep existing host, MON, MGR, OSD, capacity, backup, and UPS alerts unchanged except for any explicitly tested shared-template additions.

RGW administrative commands and credential reads use `no_log`; request payloads, authorization headers, and object contents are not collected by monitoring. Prometheus metrics remain on the management VLAN.

## Validation and acceptance

Run the repository's documentation, Ruby, Python, Ansible syntax, inventory, lint, and focused wrapper/pool/monitoring tests. Validate generated certificates for SAN and dates without printing private keys. Run `git diff --check` and the full documentation validator.

Live acceptance is limited to current Ceph hosts and mgmt-01:

1. Begin with `HEALTH_OK`, nine up/in OSDs, the existing RBD pool policy, and no RGW service.
2. Apply through `h0me-ceph apply-object-storage`; verify exact pools, CRUSH classes, quotas, placement, three RGW daemons, management-only HTTPS listeners, and no unintended default RGW data pool.
3. Repeat the apply and require zero changes, including no credential or certificate rotation and no owner lifecycle changes.
4. Open a real object tunnel and use curl's SigV4 support with protected credential configuration and `--cacert`; never pass secret keys as command arguments or use `-k`.
5. Create a private validation bucket, write/read/list/delete small non-secret objects in both `STANDARD` and `STANDARD_IA`, and verify their selected classes and data-pool placement.
6. Verify a fresh bucket reports no lifecycle configuration. Set, read, and delete a disabled owner lifecycle rule; do not wait for or trigger a timed transition.
7. Verify existing RBD pool definitions remain unchanged, all OSDs remain up/in, PGs return to active+clean, and the cluster finishes `HEALTH_OK`.
8. Verify fresh Grafana/Prometheus pool and RGW telemetry and run the synthetic alert tests.
9. Update `docs/ceph-cluster.md`, the architecture/monitoring/private-environment guidance, and relevant existing diagrams with verified behavior, exact access steps, capacity procedures, and limitations.

The acceptance test does not prove timed lifecycle execution, host failure, transparent tunnel failover, OSD recovery, application backup/restore, or production recovery time. Those remain explicit limitations. Issue #98 remains the separate operations/recovery/release-documentation workstream.

## Builder discretion

The implementation plan may choose exact RGW metadata pool names required by Tentacle, Ansible task decomposition, JSON reconciliation helpers, test fixture names, and documentation section placement. It may also choose the safest supported order for initial default-zone placement versus first RGW startup, provided no undeclared default data pool survives.

It may not change the quotas, owner-controlled/default-static lifecycle behavior, existing RBD policy, management-only listener boundary, explicit current-host placement, protected-credential handling, or manual failover claims without further user approval.
