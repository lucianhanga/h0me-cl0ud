# Backup Health Operations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expose local and Azure backup health through node exporter, low-noise Prometheus alerts, a Grafana dashboard, and complete operational runbooks.

**Architecture:** A standard-library collector reads non-secret backup metadata and systemd service results after each local/offsite run, then atomically writes a node-exporter textfile. Prometheus evaluates failure, 25-hour staleness, and missing-management-metric rules; Grafana visualizes the same samples. Existing audits and synthetic rule tests validate the path without intentionally damaging real backups.

**Tech Stack:** Python 3 standard library, systemd `ExecStopPost`, node exporter textfile collector, Prometheus/promtool, Grafana provisioned JSON, Ansible.

**Spec:** GitHub issue #62; `docs/monitoring-backup-recovery.md` and `docs/bare-metal-monitoring.md`.

## Global Constraints

- Metrics expose only `scope=local|offsite`, timestamps, duration, size, and success; never credentials, object names, paths, hashes, or backup contents.
- Preserve the 24-hour RPO: stale threshold 90000 seconds plus a 30-minute `for` delay; failure and missing-metric alerts also use low-noise delays.
- Collector failure must not change the backup service result; audit/alerts must reveal missing metrics.
- Do not intentionally fail, delete, or corrupt real local or Azure backups for testing.
- Apply to current management hosts only, converge current-host release markers, and never contact planned hosts.
- External notifications remain disabled; alerts are visible in Prometheus, Alertmanager, and Grafana.

## Review Focus

- Missing/corrupt metadata or an unexecuted service: emit available attempt samples, omit unknown values, and keep the collector atomic; Task 1 tests this.
- Private metadata leaking into samples: Task 1 fixtures include fake secrets/object names and assert their absence.
- Alerts firing too early or remaining after recovery: Task 2 tests pending/firing/recovery at exact durations.
- A management host with no backup samples: Task 2 tests per-host missing-metric detection using `unless on(hostname, instance)`.
- Grafana showing a dashboard with no usable data: Task 3 audits provisioning and live Prometheus samples, then verifies through Grafana.

---

### Task 1: Event-driven backup metrics

**Files:**
- Create: `ansible/roles/monitoring_backup/files/h0me-monitoring-backup-metrics`
- Create: `ansible/roles/monitoring_backup/tests/test_metrics.py`
- Modify: `ansible/roles/monitoring_backup/defaults/main.yml`
- Modify: `ansible/roles/monitoring_backup/tasks/main.yml`
- Modify: `ansible/roles/monitoring_backup/handlers/main.yml`
- Modify: `ansible/roles/monitoring_backup/templates/h0me-monitoring-backup.service.j2`
- Modify: `ansible/roles/monitoring_backup/templates/h0me-monitoring-offsite.service.j2`
- Modify: `ansible/roles/monitoring_backup/tasks/audit.yml`

**Interfaces:**
- Produces: `h0me_monitoring_backup_last_success_timestamp_seconds`, `last_attempt_timestamp_seconds`, `last_attempt_success`, `last_duration_seconds`, and `size_bytes`, each with `scope=local|offsite` where applicable.
- Output: `/var/lib/h0me-cl0ud/metrics/monitoring-backup.prom`, mode `0644`, atomically replaced.

- [ ] Write failing subprocess tests with fake systemd output and metadata for healthy, failed, and missing-state cases; assert exact samples, atomic output, and no fake secret/object/path leakage.
- [ ] Implement service-result collection from monotonic start/exit timestamps, metadata parsing, numeric textfile formatting, and safe atomic publication.
- [ ] Install the collector and invoke it with ignored-failure `ExecStopPost` hooks after local/offsite services; reload systemd before handlers and collect initial metrics.
- [ ] Audit file permissions, expected samples, and exported node-exporter values without exposing unrelated metrics.
- [ ] Run all backup tests and Ansible checks; commit with `feat: export monitoring backup health`.

### Task 2: Low-noise alert rules and synthetic tests

**Files:**
- Modify: `ansible/roles/prometheus/templates/host-alerts.yml.j2`
- Create: `ansible/roles/prometheus/files/backup-alerts.test.yml`
- Modify: `ansible/roles/prometheus/tasks/main.yml`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`

**Interfaces:**
- Produces: `MonitoringBackupFailed` after 15 minutes, `MonitoringBackupStale` after 30 minutes beyond 90000 seconds, and `MonitoringBackupMetricsMissing` after 30 minutes.
- All alert annotations link to `/d/h0me-backup-health/backup-health` and include only host/scope labels.

- [ ] Write synthetic series for local/offsite failure, stale/fresh timestamps, missing samples, and recovery; install/run the test first and confirm the new rules are absent.
- [ ] Add the three rules to the existing host-rules group and include their names in audit expectations.
- [ ] Install and run the new promtool test during site and audit; verify all existing alert tests remain green.
- [ ] Commit with `feat: alert on failed and stale backups`.

### Task 3: Grafana backup-health dashboard

**Files:**
- Create: `ansible/roles/grafana/files/backup-health.json`
- Modify: `ansible/roles/grafana/tasks/main.yml`
- Modify: `ansible/roles/grafana/tasks/audit.yml`

**Interfaces:**
- Produces: dashboard UID `h0me-backup-health`, URL `/d/h0me-backup-health/backup-health`.

- [ ] Add tiles for local/Azure age, attempt status, size, duration, and firing backup alerts; add age/status history using only Task 1 metrics.
- [ ] Provision the dashboard and audit its UID plus live local/offsite samples through Prometheus.
- [ ] Validate JSON, Ansible lint, and the live dashboard API after deployment.
- [ ] Commit with `feat: visualize backup health`.

### Task 4: Runbooks, release, deployment, and PR

**Files:**
- Modify: `docs/monitoring-backup-recovery.md`
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `ansible/README.md`
- Modify: `README.md`
- Modify: `releases/manifest.yml`
- Modify: `ansible/inventory/hosts.yml`

- [ ] Consolidate scheduled/manual operation, alert response, SAS rotation, Azure outage, identity loss, retention/deletion, same-host and replacement-host recovery runbooks; document all viewing URLs/commands.
- [ ] Publish `cloud-2026.12.9` and monitoring backup `0.3.0`, update badges/inventory, and validate release consistency.
- [ ] Run the full static suite, deploy `site mgmt-01`, verify healthy live metrics/dashboard/alerts and zero firing backup alerts, then require a zero-change reapply.
- [ ] Converge with `apply all`, run `audit all`, review secrets/artifacts, and open an unmerged PR linked to #62.
