# Offsite Monitoring Backup and Recovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver encrypted Azure Blob recovery points with seven-daily/four-weekly retention and prove isolated and controlled Grafana/Alertmanager recovery while Prometheus starts fresh history.

**Architecture:** Extend the existing monitoring-backup role with an offsite command using Python's standard library and age v1.4.0 post-quantum public-key encryption. A root-only SAS file remains on the management host; the private age identity remains on the operator laptop. A recovery command verifies and safely extracts archives, starts isolated services on loopback temporary ports, and has a separately gated controlled-apply mode with fresh rollback state.

**Tech Stack:** Python 3 standard library, Ruby `h0me-host` wrapper, age v1.4.0, Azure Blob REST API, Ansible, systemd, existing monitoring services.

**Spec:** `docs/monitoring-backup-recovery.md`; GitHub issues #60 and #61; approved Azure/age design in the conversation.

## Global Constraints

- Azure container: `https://h0mecl0ud.blob.core.windows.net/h0me-cl0ud-backups`; objects use `de-muc-1/HOST/monitoring/YYYY/MM/` prefixes.
- Store `.tar.gz.age` objects and ciphertext SHA-256 files; never upload the plaintext archive or Prometheus TSDB.
- SAS tokens never enter Git, `.env`, process arguments, output, issues, metrics, or logs. Store only in root-owned mode-`0600` `/etc/h0me-cl0ud/monitoring-backup/azure-backup.sas` on the management host.
- The age private identity remains outside Git and outside monitored hosts; use age v1.4.0 post-quantum keys and require `AGE_PQC_REQUIRED=YES` for encryption/decryption.
- Retain the latest seven UTC daily recovery points and the latest four ISO-weekly points, plus the current latest; never delete unrecognized objects or the last known-good remote object.
- Any collection, encryption, listing, transfer, verification, or retention failure preserves known-good state and produces a nonzero service result without exposing secrets.
- Isolated recovery uses temporary directories and loopback ports and does not modify live services. Controlled recovery requires the existing explicit user approval, a fresh backup, rollback state, and measured service interruption.
- This stacked branch is based on `feat/prometheus-recovery` until PR #65 merges. Do not merge either PR without user approval.

## Review Focus

- SAS leakage through URLs, exceptions, process listings, or test output: Tasks 1–2 read it only from a protected file and test captured output.
- Partial Azure listing causing deletion: Task 2 follows pagination and aborts retention on any incomplete/error response.
- Unrelated or malformed objects deleted by pruning: Task 2 tests fixed prefixes, exact filename parsing, daily/weekly union, and last-known-good protection.
- Malicious archive extraction or unsafe service flags: Task 3 uses fixed verified members and loopback temporary listeners without admin/lifecycle APIs.
- Controlled recovery overwriting newer state or failing without a way back: Task 3 takes a fresh local backup and copies current files before replacement, then restores on failure and audits on success.

---

### Task 1: Age toolchain and protected credential setup

**Files:**
- Modify: `ansible/h0me-host`
- Modify: `ansible/README.md`
- Modify: `ansible/roles/monitoring_backup/defaults/main.yml`
- Modify: `ansible/roles/monitoring_backup/tasks/main.yml`
- Create: `ansible/roles/monitoring_backup/templates/h0me-monitoring-offsite.service.j2`
- Create: `ansible/roles/monitoring_backup/templates/h0me-monitoring-offsite.timer.j2`

**Interfaces:**
- Produces: `h0me-host offsite-setup mgmt-01`, which generates an offline age identity if absent, prompts without echo for the SAS, and writes only the public recipient and SAS to protected host files.
- Produces: pinned age v1.4.0 commands and an offsite systemd service/timer at 02:37.

- [ ] Test Ruby and Ansible syntax; inspect the official age artifact and pin its architecture-specific SHA-256.
- [ ] Implement hidden SAS setup without storing the token on the laptop or printing it; validate that a pasted URL matches the approved Azure container.
- [ ] Install the pinned age toolchain, recipient/credential paths, hardened offsite oneshot service, and persistent timer; defer the initial run until both inputs exist.
- [ ] Run syntax/lint checks and commit with `feat: configure protected offsite backup inputs`.

### Task 2: Encrypted Azure sync and retention

**Files:**
- Create: `ansible/roles/monitoring_backup/files/h0me-monitoring-offsite`
- Create: `ansible/roles/monitoring_backup/tests/test_offsite.py`
- Modify: `ansible/roles/monitoring_backup/tasks/audit.yml`
- Modify: `ansible/playbooks/audit.yml` only if additional variables require it

**Interfaces:**
- Produces: `h0me-monitoring-offsite` (sync/prune), `--verify-latest`, and `--download-latest` binary-safe ciphertext output.
- Environment overrides for tests: source, state, recipient, credential, age command, container URL, host, and region.

- [ ] Write failing tests with a local HTTP Azure fixture for successful upload/readback, no overwrite, pagination, exact daily/weekly retention, unrelated-object safety, failed-transfer preservation, and secret-free output.
- [ ] Implement age encryption, no-clobber PUT, ciphertext readback verification, complete XML listing, safe retention/deletion, atomic non-secret success metadata, and ciphertext-only latest download.
- [ ] Add read-only audit checks for offsite timer/service results, freshness, metadata, and remote ciphertext verification without printing the SAS.
- [ ] Run tests, syntax checks, and production lint; commit with `feat: add encrypted Azure monitoring backups`.

### Task 3: Isolated and controlled recovery

**Files:**
- Create: `ansible/roles/monitoring_backup/files/h0me-monitoring-restore`
- Create: `ansible/roles/monitoring_backup/tests/test_restore.py`
- Create: `script/monitoring-recovery.rb`
- Modify: `ansible/h0me-host`
- Modify: `ansible/roles/monitoring_backup/tasks/main.yml`

**Interfaces:**
- Produces: `h0me-host recovery-test mgmt-01` for isolated restoration and `h0me-host recover mgmt-01 --approve` for controlled service recovery.
- Host command: `h0me-monitoring-restore --archive PATH --isolated` and `--archive PATH --apply`.

- [ ] Write failing fixture tests for safe extraction, SQLite integrity, missing/corrupt members, Grafana/Alertmanager restoration mapping, rollback preservation, and secret-free output.
- [ ] Implement local ciphertext download through SSH, offline age decryption, secure transfer to a temporary host directory, and cleanup in both modes.
- [ ] Implement isolated Grafana, Alertmanager, and fresh-history Prometheus instances on temporary loopback ports; verify authentication, provisioned dashboards/data sources, Alertmanager state, Prometheus rules/targets/new samples, and clean shutdown.
- [ ] Implement controlled recovery with explicit approval, a fresh local backup, current-state rollback copies, correct ownership/modes, service restart, health checks, and measured duration. Never restore Prometheus TSDB.
- [ ] Run fixture tests and syntax/lint checks; commit with `feat: prove monitoring restoration`.

### Task 4: Live verification, documentation, and release

**Files:**
- Modify: `docs/monitoring-backup-recovery.md`
- Modify: `ansible/README.md`
- Modify: `README.md`
- Modify: `releases/manifest.yml`
- Modify: `ansible/inventory/hosts.yml`

- [ ] Replace the old `ceph-01` initial destination with Azure, document object format, credential rotation, retention, isolated/controlled commands, actual results, and remaining #62 alerting work.
- [ ] Publish the next cloud release and monitoring-backup component update/badges; converge all current-host release assignments.
- [ ] Run the full static suite, configure the protected SAS through hidden input, apply `site mgmt-01`, and verify a real encrypted Azure object and readback.
- [ ] Run isolated recovery, then the explicitly approved controlled recovery with a fresh backup; record actual interruption/RPO/RTO and run `audit all` after a zero-change reapply and release convergence.
- [ ] Review the complete diff and secret exposure, open a stacked PR linked to #60/#61, and leave it unmerged.
