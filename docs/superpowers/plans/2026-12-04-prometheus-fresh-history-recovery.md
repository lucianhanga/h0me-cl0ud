# Prometheus Fresh-History Recovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finalize and verify configuration-only Prometheus recovery with fresh metrics history, explicit 15-day retention, and no TSDB backup or unsafe administration API.

**Architecture:** Ansible already recreates Prometheus packages, scrape configuration, rules, and Alertmanager integration. This change pins the existing retention default as reviewed configuration and extends the read-only audit to prove runtime retention, configuration reload health, corruption-free operation, and disabled admin/lifecycle APIs. Documentation defines the rebuild and accepted data loss; #60 and #61 retain responsibility for off-host private state and full recovery drills.

**Tech Stack:** Ansible, Prometheus status APIs, existing Ruby/Python/shell validation, Markdown.

**Spec:** `docs/monitoring-backup-recovery.md`; GitHub issue #59 and the approved fresh-history decision in the conversation.

## Global Constraints

- Do not back up, snapshot, delete, stop, or restore the live TSDB in #59.
- Preserve the existing 15-day retention and loopback-only listener.
- Keep `web.enable-admin-api` and `web.enable-lifecycle` disabled; never test an admin mutation endpoint.
- Configuration and rules remain recoverable from Git/Ansible; historical metrics are intentionally lost after disaster recovery.
- Do not implement Grafana/Alertmanager restoration, off-host transfer, retention pruning, or new alert rules.
- Apply Ansible changes to `mgmt-01`, verify idempotence and health, and converge release markers on all current hosts.

## Review Focus

- The runtime default changing independently of Git: Task 1 pins and audits `--storage.tsdb.retention.time=15d`.
- An operator enabling a dangerous API outside Ansible: Task 1 checks both the runtime flags and effective listener without invoking mutations.
- A successful service start with a bad last reload or corrupted storage: Task 1 asserts `reloadConfigSuccess` and `corruptionCount == 0`.
- Documentation implying history survives a dead host: Task 2 explicitly records total TSDB history loss and the monitoring gap.
- TSDB size being mistaken for backup size: Task 2 records the observed 203 MB live TSDB as excluded local runtime data, not an off-host backup requirement.

---

### Task 1: Explicit retention and recovery audit

**Files:**
- Modify: `ansible/roles/prometheus/defaults/main.yml`
- Modify: `ansible/roles/prometheus/templates/prometheus-default.j2`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`

**Interfaces:**
- Produces: `prometheus_tsdb_retention: 15d`, rendered as `--storage.tsdb.retention.time=15d`.
- Consumes: existing loopback Prometheus status endpoints on port 9090.

- [ ] Add the retention default and audit assertions for the configured flag, runtime `storageRetention`, `reloadConfigSuccess`, zero `corruptionCount`, and disabled admin/lifecycle APIs.
- [ ] Run `h0me-host audit mgmt-01` before rendering the new flag and confirm the new configured-retention assertion fails while the host remains unchanged.
- [ ] Render the explicit retention argument through the existing `/etc/default/prometheus` template and handler.
- [ ] Run all Ansible syntax checks and the production lint profile.
- [ ] Commit with `feat: pin Prometheus fresh-history recovery`.

### Task 2: Recovery documentation and cloud release

**Files:**
- Modify: `docs/monitoring-backup-recovery.md`
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `ansible/README.md`
- Modify: `README.md`
- Modify: `releases/manifest.yml`
- Modify: `ansible/inventory/hosts.yml`

**Interfaces:**
- Produces: cloud release `cloud-2026.12.7`; no new component because Prometheus remains the same upstream version.

- [ ] Replace provisional wording with the final #59 decision: Git/Ansible configuration recovery, fresh history, no TSDB backup, and total historical-data loss after host/site disaster.
- [ ] Document explicit 15-day retention, observed local TSDB size of about 203 MB at validation time, zero TSDB bytes in backups, expected monitoring interruption, and the autoinstall → SSH verification → `site mgmt-01` → private-state restore (#60/#61) → audit sequence.
- [ ] Update monitoring documentation from an implicit package default to an Ansible-managed retention flag and document the new nonintrusive runtime checks.
- [ ] Publish `cloud-2026.12.7`, update the cloud badge and all current-host assignments, and run release validation and `git diff --check`.
- [ ] Commit with `docs: define Prometheus fresh-history recovery`.

### Task 3: Deployment and delivery

**Files:**
- No new implementation files; only fix defects found by verification.

- [ ] Run the full static suite and existing Python tests.
- [ ] Apply `site mgmt-01`; confirm the one intended Prometheus restart, preserved TSDB directory and samples, healthy targets/rules, and explicit runtime retention.
- [ ] Reapply and require zero changes; run `h0me-host audit all` after converging release markers with `h0me-host apply all`.
- [ ] Confirm the admin and lifecycle APIs remain disabled and no TSDB archive or snapshot was created.
- [ ] Review the complete diff, open a PR linked to #59, and leave it unmerged pending user approval.
