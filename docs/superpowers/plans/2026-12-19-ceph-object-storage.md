# Ceph Object Storage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy three HTTPS Ceph RGW daemons with separate 25 GiB SSD and 250 GiB HDD object-data quotas, guarded operations, monitoring, and owner-controlled lifecycle behavior whose default never moves or expires an object.

**Architecture:** Extend the existing Ceph role and validated device-class pool policy, reconcile the default RGW zone/zonegroup explicitly, and let cephadm run one RGW on each current Ceph host. Keep Ceph administration on ceph-01, secrets in the persistent private archive, and access on management VLAN 10 through a manually selected SSH tunnel. Use curl's existing SigV4 support for real S3 acceptance and the existing MGR/Prometheus/Grafana path for observability.

**Tech Stack:** Ansible, Ceph Tentacle 20.2.5/cephadm/Podman, Ruby 3 standard library/Minitest, Python 3 standard library/unittest, YAML/Jinja2, OpenSSL, curl AWS SigV4, Prometheus/PromQL/Grafana.

**Spec:** `docs/superpowers/specs/2026-12-19-ceph-object-storage-design.md`

## Global Constraints

- Hot is user-facing **SSD / `STANDARD`**; cold is **HDD / `STANDARD_IA`**. New objects default to `STANDARD` and remain there without an owner-created rule.
- Install no lifecycle transition or expiration rule. Ansible never reads for reconciliation, overwrites, or deletes owner bucket lifecycle configuration; only the explicitly ephemeral acceptance bucket is lifecycle-test material.
- Hot/cold logical quotas are exactly `26843545600` and `268435456000` bytes. Adding hosts/disks never changes quotas or RGW placement automatically; refuse a quota below current stored bytes.
- Preserve `h0me-ssd`, `h0me-hdd`, their RBD policy and contents. All new pools use size 2/min-size 1, host failure domain, eight PGs, autoscaler off, and application `rgw`.
- RGW runs only on reviewed current `ceph-01`, `ceph-02`, and `ceph-03`, with HTTPS TCP 9443 bound only to `192.168.10.0/24`; no HTTP, Wi-Fi/OOB, wildcard, or public listener.
- Private material stays under `~/private/h0me-cl0ud/credentials/` with directory mode 0700 and secret files mode 0600. Never print secrets, put them in `.env`/Git/command arguments, or disable TLS/SSH verification.
- Do not initialize disks, change OSD membership, induce host/RGW/MON/OSD failure, or wait for a timed lifecycle transition. Do not contact planned hosts.
- Ceph administration remains delegated to ceph-01. Do not copy its administrator keyring to other hosts or enable `osd.default` management.
- Use existing project dependencies and curl/OpenSSL; do not add AWS CLI, boto3, s3cmd, a duplicate monitoring stack, ingress, HAProxy, or keepalived.

## Review Focus

- **Shrinking a populated pool:** a requested quota below current logical stored bytes must fail before any quota write; Task 1 pins this with unit tests.
- **Default RGW drift:** first startup must not leave undeclared `default.rgw.*` data pools or an incorrect `STANDARD` mapping; Tasks 2 and 5 pin read-back validation and live placement checks.
- **Convergence destroying owner state:** reapplies must not rotate TLS/access keys or modify bucket lifecycle; Tasks 3 and 5 pin task guards, zero-change verification, and disabled-rule API behavior in the ephemeral acceptance bucket.
- **Unsafe endpoint or host selection:** unknown/planned hosts, wildcard listeners, secret-bearing arguments, and disabled TLS verification must fail closed; Tasks 2 and 4 pin rendering and fake-command tests.
- **False monitoring health:** stale scrapes, duplicate active-manager samples, and idle RGW request counters must not fabricate health or capacity; Task 6 pins freshness, deduplication, and metadata-based synthetic tests.

---

### Task 1: Declared RGW Pools and Safe Quotas

**Files:**
- Modify: `ansible/roles/ceph/defaults/main.yml`
- Modify: `ansible/inventory/host_vars/ceph-01.yml`
- Modify: `ansible/roles/ceph/tasks/pools.yml`
- Modify: `ansible/roles/ceph/files/validate_pool_policy.py`
- Test: `ansible/roles/ceph/tests/test_cluster.py`

**Interfaces:**
- Produces: each `ceph_pools` entry retains `name`, `device_class`, `pg_num`, `size`, `min_size`, `pg_autoscale_mode`, and `application`, with optional integer `quota_max_bytes`.
- Produces: `require_safe_quota(declaration: dict, stored_bytes: int) -> None` in `validate_pool_policy.py`, raising `ValueError` when `quota_max_bytes < stored_bytes`.
- Consumes: existing `validate(document, rules_only=False, structure_only=False)` entry point and pool task ordering.

- [ ] **Step 1: Write failing pool/quota tests**

Add tests asserting the original two RBD declarations remain unchanged and the new ordered declarations are:

```text
.rgw.root                    ssd   no quota
h0me-rgw-control            ssd   no quota
h0me-rgw-meta               ssd   no quota
h0me-rgw-log                ssd   no quota
h0me-rgw-buckets-index      ssd   no quota
h0me-rgw-buckets-non-ec     ssd   no quota
h0me-rgw-buckets-hot        ssd   26843545600
h0me-rgw-buckets-cold       hdd   268435456000
```

Add validator cases for exact quota acceptance, wrong/missing declared quota rejection, optional absence on RBD/metadata pools, and `require_safe_quota` rejecting 99 bytes when 100 are stored while allowing 100 or 101. Add a task-source assertion that `ceph df --format json` is read and the guard precedes `ceph osd pool set-quota`.

- [ ] **Step 2: Run the tests and confirm the new cases fail**

Run: `python3 ansible/roles/ceph/tests/test_cluster.py`
Expected: FAIL on missing RGW declarations, quota validation, and `require_safe_quota`.

- [ ] **Step 3: Implement declarations and quota reconciliation**

Add disabled-by-default `ceph_object_storage_enabled: false`, the RGW host/port/network/certificate/user variables from the spec, and enable object storage only on ceph-01. Extend `ceph_pools` with the exact entries above.

In `pools.yml`, read `ceph df --format json`, map pool names to logical `stats.stored`, call `require_safe_quota` locally before quota changes, and apply only differing `quota_max_bytes` values with `ceph osd pool set-quota NAME max_bytes BYTES`. Extend final validation to compare optional quotas without imposing quotas on the existing RBD or metadata pools. Preserve all existing health and structure gates.

- [ ] **Step 4: Run focused validation**

Run: `python3 ansible/roles/ceph/tests/test_cluster.py && python3 -m py_compile ansible/roles/ceph/files/validate_pool_policy.py`
Expected: PASS and no output from compilation.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/ceph ansible/inventory/host_vars/ceph-01.yml
git commit -m "feat: declare guarded Ceph object pools"
```

### Task 2: RGW Placement, TLS, and Service Specification

**Files:**
- Create: `ansible/roles/ceph/tasks/object_storage.yml`
- Create: `ansible/roles/ceph/files/validate_rgw_placement.py`
- Create: `ansible/roles/ceph/templates/rgw-service.yml.j2`
- Modify: `ansible/roles/ceph/tasks/main.yml`
- Test: `ansible/roles/ceph/tests/test_object_storage.py`

**Interfaces:**
- Consumes: the Task 1 pool names and `ceph_object_storage_*` variables.
- Produces: `validate_rgw_placement.py` accepts `{"zonegroup": {...}, "zone": {...}}` on stdin and exits nonzero unless `default-placement` maps `STANDARD` to `h0me-rgw-buckets-hot` and `STANDARD_IA` to `h0me-rgw-buckets-cold`, with the declared index/non-EC pools.
- Produces: a cephadm RGW service spec for service ID `h0me`, exact current-host placement, VLAN 10-only HTTPS 9443, and inline TLS.

- [ ] **Step 1: Write failing placement and service tests**

Test the validator with valid JSON and wrong/missing classes, pools, or default placement. Parse the task YAML and render the service template with all three hosts. Assert:

- placement is read and reconciled before `ceph orch apply`;
- no `PutBucketLifecycleConfiguration`, lifecycle deletion, wildcard, `rgw_frontend_http_port`, or all-hosts placement exists;
- `networks` is exactly `192.168.10.0/24`, `only_bind_port_on_networks` is true, and `ssl` is true;
- SANs contain `localhost`, `127.0.0.1`, `192.168.10.13`, `.14`, and `.15`;
- certificate/key tasks and the inline service spec use `no_log`, generation occurs only when both files are absent, and a half-missing pair fails rather than overwriting the survivor;
- temporary remote key-bearing specs are mode 0600 and removed after application.

- [ ] **Step 2: Run the tests and confirm failure**

Run: `python3 ansible/roles/ceph/tests/test_object_storage.py`
Expected: FAIL because the object-storage tasks, validator, and template do not exist.

- [ ] **Step 3: Implement placement and TLS/RGW tasks**

Include `object_storage.yml` from the Ceph role only when enabled on ceph-01 and not in check mode. Require initial `HEALTH_OK`, exact current RGW inventory, all declared pools, and existing pool health.

Read the default zonegroup/zone before changing them. Create the default single-site objects only if absent. Use supported `radosgw-admin zonegroup placement` and `zone placement` commands to add/modify the exact `STANDARD` and `STANDARD_IA` mappings, index pool `h0me-rgw-buckets-index`, and non-EC pool `h0me-rgw-buckets-non-ec`; read back with the validator. Do not create a realm or multisite period.

Generate the self-signed certificate locally with OpenSSL only when neither TLS file exists. Use the spec's private paths, a 0600 private key, and SANs from the reviewed inventory. Pass a root-only inline-key service spec with `no_log`, remove it immediately after `ceph orch apply`, and redeploy/restart only RGW when placement or service changes require it. Finish with exact three-daemon, listener, and `HEALTH_OK` read-back assertions.

- [ ] **Step 4: Run focused validation**

Run: `python3 ansible/roles/ceph/tests/test_object_storage.py && python3 -m py_compile ansible/roles/ceph/files/validate_rgw_placement.py && cd ansible && ansible-playbook playbooks/ceph.yml --syntax-check`
Expected: tests PASS, compilation succeeds, and syntax check succeeds.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/ceph
git commit -m "feat: configure TLS Ceph object gateways"
```

### Task 3: Protected Object Owner and Real S3 Acceptance Client

**Files:**
- Create: `ansible/roles/ceph/tasks/rgw_credentials.yml`
- Create: `script/ceph-s3-acceptance.py`
- Modify: `ansible/roles/ceph/tasks/object_storage.yml`
- Test: `ansible/roles/ceph/tests/test_object_storage.py`
- Create: `test/ceph_s3_acceptance_test.py`

**Interfaces:**
- Produces: protected `ceph-rgw-h0me-lab-credentials.json` containing the RGW-generated access/secret keys for the existing-or-new `h0me-lab` user; convergence never rotates it.
- Produces: `python3 script/ceph-s3-acceptance.py --endpoint URL --credentials PATH --cacert PATH --bucket-prefix PREFIX`, returning zero only after real signed S3 acceptance and cleanup.
- Consumes: the verified local RGW endpoint and TLS certificate from Task 2.

- [ ] **Step 1: Write failing credential and fake-curl tests**

Statically require `radosgw-admin user info` before `user create`, protected directory/file modes, `no_log` on user/key reads and writes, and no task that updates keys for an existing user.

Use a fake `curl` to test the acceptance client's request sequence and responses. Assert that secrets appear only in a mode-0600 temporary curl configuration, never in argv/stdout/stderr; every call uses `--aws-sigv4` and `--cacert`; no `-k`/`--insecure` occurs. Cover fresh-bucket missing lifecycle, hot/cold PUT and class read-back, disabled lifecycle set/get/delete, object/bucket cleanup, and failure cleanup.

- [ ] **Step 2: Run the tests and confirm failure**

Run: `python3 ansible/roles/ceph/tests/test_object_storage.py && python3 -m unittest test/ceph_s3_acceptance_test.py`
Expected: FAIL on missing credential tasks and acceptance client.

- [ ] **Step 3: Implement protected credentials and the acceptance client**

Include `rgw_credentials.yml` after RGW becomes healthy. Create only an absent `h0me-lab` user, let RGW generate its keys, read them with `no_log`, and write only the required credential JSON locally with mode 0600. Do not log the raw user document or regenerate existing credentials.

Implement the acceptance client with Python standard-library orchestration and the installed curl SigV4 implementation. Use path-style URLs and a unique non-secret bucket name. Verify no lifecycle configuration on a fresh bucket; write/read/list small distinct hot and cold objects and verify their classes; set/read/delete a disabled owner lifecycle rule; then delete objects and bucket. Remove temporary credential configuration and test material on every exit path. Never perform an enabled timed transition.

- [ ] **Step 4: Run focused validation**

Run: `python3 ansible/roles/ceph/tests/test_object_storage.py && python3 -m unittest test/ceph_s3_acceptance_test.py && python3 -m py_compile script/ceph-s3-acceptance.py`
Expected: all tests PASS and compilation succeeds without printing test secrets.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/ceph script/ceph-s3-acceptance.py test/ceph_s3_acceptance_test.py
git commit -m "feat: add protected S3 owner acceptance"
```

### Task 4: Guarded `h0me-ceph` Operations

**Files:**
- Create: `ansible/h0me-ceph`
- Create: `ansible/playbooks/ceph-disk-audit.yml`
- Create: `test/h0me_ceph_test.rb`
- Modify: `ansible/roles/ceph/tests/test_cluster.py`

**Interfaces:**
- Produces: `status`, `pools`, `disks HOST`, `object-tunnel [HOST]`, and `apply-object-storage` actions with no arbitrary command passthrough.
- Consumes: existing inventory, `H0ME_CLOUD_SSH_PRIVATE_KEY`, strict SSH settings, and the Task 2 object-service scope.
- Produces: a read-only disk-audit playbook accepting exactly one current Ceph host through `--limit`.

- [ ] **Step 1: Write failing wrapper and disk-audit tests**

Following `test/h0me_host_dashboard_test.rb`, use fake SSH and Ansible executables to assert exact fixed commands and no invocation on invalid input. Cover default/alternate tunnel destinations `127.0.0.1:9443:MANAGEMENT_IP:9443`, strict SSH, private-key selection, unknown/planned/non-Ceph rejection, and usage text.

Assert `apply-object-storage` runs only `playbooks/ceph.yml --limit ceph-01`; `status`/`pools` use read-only Ceph commands; `disks` runs only `ceph-disk-audit.yml` against the selected host. Parse the disk playbook and require physical by-path resolution, SMART information/health without self-test flags, mount/OSD mapping reads, `changed_when: false`, and no zap/create/delete/reboot command.

- [ ] **Step 2: Run the tests and confirm failure**

Run: `ruby test/h0me_ceph_test.rb && python3 ansible/roles/ceph/tests/test_cluster.py`
Expected: FAIL because the wrapper and disk-audit playbook are absent.

- [ ] **Step 3: Implement the wrapper and read-only disk audit**

Use the existing `h0me-host` environment-loading, inventory, key, and strict-SSH idioms without modifying `h0me-host`. Default `object-tunnel` to ceph-01 and print the endpoint, CA-bundle path, Ctrl+C instruction, and a different current Ceph host for recovery.

The disk playbook resolves each reviewed `ceph_osd_devices` by-path entry, reads exact model/capacity/SMART health/mount state, and delegates a read-only `ceph osd metadata --format json` mapping to ceph-01. It starts no SMART test and makes no changes. The apply action remains an explicit user invocation and never responds automatically to disk/capacity changes.

- [ ] **Step 4: Run focused validation**

Run: `ruby test/h0me_ceph_test.rb && ruby -c ansible/h0me-ceph && python3 ansible/roles/ceph/tests/test_cluster.py && cd ansible && ansible-playbook playbooks/ceph-disk-audit.yml --syntax-check`
Expected: all tests and syntax checks PASS.

- [ ] **Step 5: Commit**

```bash
git add ansible/h0me-ceph ansible/playbooks/ceph-disk-audit.yml ansible/roles/ceph/tests/test_cluster.py test/h0me_ceph_test.rb
git commit -m "feat: add guarded Ceph operations"
```

### Task 5: Supervised Deployment and S3 Acceptance

**Files:**
- Modify: `docs/ceph-cluster.md`

**Interfaces:**
- Consumes: Tasks 1–4 and an initially healthy nine-OSD cluster.
- Produces: a running three-host object service and dated, non-secret deployment/acceptance evidence.

- [ ] **Step 1: Re-run offline gates and inspect the live baseline**

Run all Task 1–4 tests, Ansible syntax checks, and `ansible-inventory --graph`. Read live `ceph status`, `ceph df`, pool details, orchestrator services, and the default RGW zone/zonegroup. Confirm `HEALTH_OK`, nine up/in OSDs, unchanged RBD declarations, and no existing RGW service. Stop on unexpected cluster or configuration drift.

- [ ] **Step 2: Deploy only the reviewed object-storage scope**

Run: `cd ansible && ./h0me-ceph apply-object-storage`
Expected: new declared pools/placement/TLS/RGW/user only; no disk or RBD policy changes. Require final `HEALTH_OK`, three running RGW daemons, exact management-only listeners, quotas, and no surviving undeclared default RGW data pool.

- [ ] **Step 3: Prove idempotence and credential stability**

Record non-secret public certificate and credential-file checksums locally, rerun `./h0me-ceph apply-object-storage`, and require zero changes and identical checksums. Do not print file contents. Verify Ansible did not create or alter any owner bucket lifecycle configuration.

- [ ] **Step 4: Exercise real signed S3 operations**

Run `./h0me-ceph object-tunnel ceph-01` in a dedicated terminal. In another terminal, invoke the Task 3 acceptance client with `https://localhost:9443` and the protected paths. Require PASS for TLS-verified hot/cold writes, reads, class checks, no-default-lifecycle, disabled owner-rule management, and cleanup. Close the tunnel. Do not perform an enabled transition or intentional outage.

- [ ] **Step 5: Record verified behavior and commit**

Update the current-state and operations sections of `docs/ceph-cluster.md` with the date, exact endpoint/access/credential handling, quotas, owner lifecycle semantics, zero-change result, and untested failure/timed-transition boundaries. Do not claim alternate-host recovery was tested.

Run `ruby test/validate_docs_test.rb && ruby script/validate-docs.rb && git diff --check`, then commit:

```bash
git add docs/ceph-cluster.md
git commit -m "docs: record Ceph object storage acceptance"
```

### Task 6: Object Capacity and RGW Observability

**Files:**
- Modify: `ansible/roles/prometheus/templates/host-alerts.yml.j2`
- Modify: `ansible/roles/prometheus/files/ceph-alerts.test.yml`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`
- Modify: `ansible/roles/prometheus/tests/test_ceph_alerts.py`
- Modify: `ansible/roles/grafana/files/ceph-health.json`
- Test: `ansible/roles/ceph/tests/test_object_storage.py`

**Interfaces:**
- Consumes: live metrics from the Task 5 RGW deployment and existing active-MGR scrape labels/freshness expressions.
- Produces: `CephObjectPoolQuotaHigh` at >80% for 15 minutes and `CephRGWMetricsMissing` based on confirmed RGW metadata/health series, plus named hot/cold pool and RGW panels.

- [ ] **Step 1: Discover actual Tentacle metrics and write failing tests**

Read the active MGR `/metrics` output locally without recording credentials or request headers. Confirm exact pool stored/quota and RGW daemon metadata/request/error/queue names. Use only stable series present when RGW is idle for health; do not infer daemon failure from zero request counters.

Add synthetic tests for quota threshold timing/recovery, missing/restored RGW metadata, stale/failed scrapes, and duplicate active-MGR samples. Verify both object alerts render when `ceph_object_storage_enabled` is true and remain absent otherwise. Add Grafana JSON assertions for `{{name}}`/`{{ceph_daemon}}` legends, 25/250 GiB quota display, fresh-data gates, and nonoverlapping panel positions. Update audit expectations with both alert names when object storage is enabled.

- [ ] **Step 2: Run tests and confirm the new cases fail**

Run: `python3 ansible/roles/prometheus/tests/test_ceph_alerts.py && python3 ansible/roles/ceph/tests/test_object_storage.py`
Expected: FAIL on the new alert, dashboard, and audit requirements.

- [ ] **Step 3: Implement freshness-gated alerts and panels**

Render object-service alerts and audit expectations only when reviewed object storage is enabled. Join pool metrics to `ceph_pool_metadata` by `pool_id`, retain `name`, and deduplicate by inventory identity before calculating logical quota percentage. Gate current panels and alerts on a successful scrape less than 60 seconds old. Add named stored/quota/percentage/max-available rows for both object classes and confirmed RGW request/error/queue panels with daemon legends. Add audit checks for exact loaded alerts, fresh pool metrics, and each configured RGW daemon.

- [ ] **Step 4: Apply monitoring and verify live/synthetic behavior**

Run the focused tests, then `cd ansible && ./h0me-host site mgmt-01 && ./h0me-host audit mgmt-01`. Require both commands to succeed, all three MGR targets to remain healthy, fresh object/RGW series to appear, and the complete synthetic suite to pass. Do not fill a pool or stop an RGW to force an alert.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/prometheus ansible/roles/grafana ansible/roles/ceph/tests/test_object_storage.py
git commit -m "feat: monitor Ceph object storage"
```

### Task 7: Architecture, Diagrams, and Final Verification

**Files:**
- Modify: `docs/cloud-architecture.md`
- Modify: `docs/ceph-cluster.md`
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `docs/local-development-environment.md`
- Create: `docs/images/ceph-object-storage.svg`
- Modify: `docs/images/cloud-topology-light.svg` and `docs/images/cloud-topology-dark.svg` only where their existing Ceph labels require the new RGW role
- Modify: `AGENTS.md` validation command list with `ruby -c ansible/h0me-ceph` and the new focused test commands

**Interfaces:**
- Consumes: verified behavior from Tasks 5–6; no speculative capabilities.
- Produces: operator guidance and accessible diagrams matching deployed behavior.

- [ ] **Step 1: Update documentation and diagrams**

Document RGW's role, storage types and shared-capacity relationship, hot/cold S3 names, default-static and owner-managed lifecycle behavior, path-style tunnel access, protected archive backup/recovery, safe capacity review, and quota-change procedure. Include `h0me-ceph` commands and explicitly leave #98 recovery work and #96 RBD client integration separate.

Create an accessible light/dark-capable object-storage SVG showing the operator tunnel, three management-VLAN RGWs, `STANDARD`/hot SSD and `STANDARD_IA`/cold HDD pools, and optional owner lifecycle rules. Render and inspect native-size light/dark output for overlap, contrast, and secrets; update existing topology diagrams only if their current Ceph description would otherwise be stale.

- [ ] **Step 2: Run the complete repository validation**

Run all commands listed in `AGENTS.md`, the focused Ceph/Prometheus/Grafana/wrapper tests, `ruby -c ansible/h0me-ceph`, Python compilation for new scripts, and `git diff --check`. Require zero failures. Check `git status --short` and remove only generated caches/output created by this work, never private archive material.

- [ ] **Step 3: Perform final live read-back**

Run `h0me-ceph status`, `h0me-ceph pools`, and `h0me-ceph disks` for each current Ceph host; run the mgmt-01 audit again. Require `HEALTH_OK`, nine up/in OSDs, active+clean PGs, exact pools/quotas/placement, healthy monitoring, and unchanged RBD policy. Do not repeat destructive, reboot, failover, or enabled lifecycle tests.

- [ ] **Step 4: Commit the completed documentation**

```bash
git add AGENTS.md docs ansible/roles/grafana ansible/roles/prometheus
git commit -m "docs: complete Ceph object storage operations"
```

- [ ] **Step 5: Request independent whole-branch review before PR**

Review the complete diff against the spec, especially secret handling, idempotence, owner lifecycle preservation, pool/quota safety, current-host selection, and evidence accuracy. Resolve all findings relevant to this ticket before opening the PR; merging and worktree/branch cleanup still require the user's explicit approval.
