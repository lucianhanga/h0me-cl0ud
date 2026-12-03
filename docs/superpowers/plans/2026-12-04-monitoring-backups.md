# Monitoring Backups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create verified, root-only local Grafana and Alertmanager recovery points on current management hosts, scheduled daily and checked by the existing audit.

**Architecture:** A Python standard-library command uses SQLite's online backup API and reads Alertmanager's atomically replaced snapshot files. It writes a checksummed archive in a same-filesystem temporary directory, verifies it, then atomically publishes the archive and `latest.tar.gz` without disturbing earlier recovery points. Ansible installs a hardened oneshot service and persistent daily timer; the audit performs only read-only checks.

**Tech Stack:** Python 3 standard library (`sqlite3`, `tarfile`, `hashlib`, `tempfile`, `unittest`), Ansible, systemd, existing Ruby/Bash validation.

**Spec:** `docs/monitoring-backup-recovery.md`; GitHub issue #58.

## Global Constraints

- Stage backups in `/var/lib/h0me-cl0ud/backups`; archives are mode `0600` and the directory is mode `0700`.
- Run daily at 02:17, with `Persistent=true`; support manual pre-upgrade runs through systemd.
- Do not stop Grafana or Alertmanager, prune archives, transfer off host, restore state, or add alert rules in #58.
- A failure must leave the previous archive, latest pointer, and last-success metadata intact and remove temporary files.
- Never print or commit backup contents, credentials, private keys, logs, or sensitive identifiers.
- Deploy and verify changes on `mgmt-01`, converge all current hosts after release metadata changes, and never contact planned hosts.

## Review Focus

- A source replaced or modified while read: retry stable regular-file reads and reject symlinks; Task 1 tests symlink rejection and missing Alertmanager state.
- Corrupt or missing Grafana SQLite input: fail before publication; Task 1 tests both and checks known-good preservation.
- Malicious or damaged archive members: reject duplicates, unsafe paths, unexpected members, and hash mismatches; Task 1 tests checksum and traversal rejection.
- Failure output containing Grafana secrets: use fixed diagnostic messages; every Task 1 subprocess test asserts fixture secrets are absent from output.
- An old or unsuccessful scheduled backup: Task 2 audits timer state, service result, archive freshness, size, permissions, and full verification.

---

### Task 1: Verified backup command

**Files:**
- Create: `ansible/roles/monitoring_backup/files/h0me-monitoring-backup`
- Create: `ansible/roles/monitoring_backup/tests/test_backup.py`

**Interfaces:**
- Produces: `h0me-monitoring-backup` for creation and `h0me-monitoring-backup --verify-latest` for read-only verification.
- Test overrides: `H0ME_BACKUP_GRAFANA_DB`, `H0ME_BACKUP_GRAFANA_CONFIG`, `H0ME_BACKUP_ALERTMANAGER_DIR`, and `H0ME_BACKUP_DESTINATION`.
- Archive members: `manifest.json`, `grafana/grafana.db`, `grafana/grafana.ini`, `alertmanager/nflog`, and `alertmanager/silences`.

- [ ] Write subprocess-based `unittest` fixtures for successful creation/verification, SQLite integrity, fixed safe member names, matching hashes, private modes, and no secret output.
- [ ] Add failure tests for missing/corrupt SQLite, missing Alertmanager state, symlink sources, archive checksum mismatch, and traversal members; assert known-good files and `latest.tar.gz` survive creation failures.
- [ ] Run `python3 -m unittest discover -s ansible/roles/monitoring_backup/tests -v` and confirm the tests fail because the command is absent.
- [ ] Implement read-only SQLite online backup plus source and destination `PRAGMA integrity_check`, stable Alertmanager snapshot reads with five retries, manifest SHA-256/size records, same-filesystem temporary creation, complete archive verification, atomic no-clobber publication, and atomic latest/metadata updates.
- [ ] Run the unit tests and confirm all pass.
- [ ] Commit the tested command with `test: add monitoring backup command`.

### Task 2: Ansible service, timer, and audit

**Files:**
- Create: `ansible/roles/monitoring_backup/defaults/main.yml`
- Create: `ansible/roles/monitoring_backup/tasks/main.yml`
- Create: `ansible/roles/monitoring_backup/tasks/audit.yml`
- Create: `ansible/roles/monitoring_backup/handlers/main.yml`
- Create: `ansible/roles/monitoring_backup/templates/h0me-monitoring-backup.service.j2`
- Create: `ansible/roles/monitoring_backup/templates/h0me-monitoring-backup.timer.j2`
- Modify: `ansible/playbooks/site.yml`
- Modify: `ansible/playbooks/audit.yml`

**Interfaces:**
- Consumes: the Task 1 command and its two modes.
- Produces: `h0me-monitoring-backup.service` and `.timer`; a successful initial backup runs through a handler after installation.

- [ ] Add a `monitoring_backup` play for `management:&current` after Grafana and import its defaults/audit into the management audit play.
- [ ] Install the command and root-only staging directory, render the hardened oneshot service and persistent `*-*-* 02:17:00` timer, enable the timer, and run the initial backup through a handler.
- [ ] Audit active/enabled timer state, `Result=success`, `ExecMainStatus=0`, directory/archive modes, archive size and age no greater than 90000 seconds, and `--verify-latest` without exposing contents.
- [ ] Run all three Ansible syntax checks and `ansible-lint --profile production`; fix only findings introduced by this branch.
- [ ] Commit the role with `feat: schedule and audit monitoring backups`.

### Task 3: Operational documentation and release

**Files:**
- Modify: `docs/monitoring-backup-recovery.md`
- Modify: `ansible/README.md`
- Modify: `README.md`
- Modify: `releases/manifest.yml`
- Modify: `ansible/inventory/hosts.yml`

**Interfaces:**
- Produces: cloud release `cloud-2026.12.6` and supported SemVer component `monitoring-backup` / `monitoring backup` version `0.1.0` on `mgmt-01`.

- [ ] Document actual archive contents, no-downtime Alertmanager consistency, daily/manual commands, verification, failure behavior, and the remaining #60–#62 boundaries.
- [ ] Change implementation status from design-only to local-backups-operational after host verification; do not claim encryption, off-host protection, retention, or tested recovery.
- [ ] Publish `cloud-2026.12.6`, add the component and README badge, and assign the release to all three current hosts.
- [ ] Run `ruby script/validate-release.rb` and `git diff --check`.
- [ ] Commit documentation and release metadata with `docs: publish monitoring backup release`.

### Task 4: Deployment and delivery evidence

**Files:**
- No new implementation files; only fix defects found by verification.

- [ ] Run the full static validation suite, Python tests, and fixture failure tests.
- [ ] Apply `site.yml` to `mgmt-01`; verify the initial archive, systemd unit state, no leftover temporary objects, and unchanged Grafana/Alertmanager health.
- [ ] Reapply to `mgmt-01` and require zero changes; run the read-only audit on all current hosts.
- [ ] Converge release markers with `h0me-host apply all`, then rerun `h0me-host audit all` and release validation.
- [ ] Review the complete diff and secret exposure, request independent code review, address valid findings, and open a non-merged PR linked to #58.
