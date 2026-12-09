# Host Availability and Health Dashboards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add permanent availability history and local host health metrics to the existing Grafana monitoring stack.

**Architecture:** A common-role host collector writes SMART, reboot, update, and freshness metrics atomically for node exporter's textfile collector. Provisioned Grafana JSON adds availability and health views using existing inventory labels.

**Tech Stack:** Bash, smartctl, APT simulation, systemd, node exporter textfile collector, PromQL, Grafana JSON, Ansible, Ruby validation.

**Spec:** `docs/superpowers/specs/2026-12-03-host-health-dashboards-design.md`

## Global Constraints

- Target current hosts only; do not change workloads, firewall rules, alert rules, or planned hosts.
- Use atomic same-directory metric replacement and no sensitive hardware identifiers.
- Current hosts have SATA disks and no NVMe devices; do not add an empty NVMe-utilization panel.
- Keep all new service access local to each host and preserve existing SSH-only management access.

## Review Focus

- Node exporter must never read a partially written metrics file.
- An unhealthy or unrecognized SMART result must produce zero rather than silently omit the device.
- Availability gaps, zero-valued scrapes, retention, and selector behavior must be documented and tested.
- APT collection must use simulation without refreshing repositories or changing packages.
- Timer/service failure and stale metric data must be visible to audits.

---

### Task 1: Atomic host health collector

**Files:**
- Create: `ansible/roles/common/files/h0me-host-metrics`
- Create: `ansible/roles/common/templates/h0me-host-metrics.service.j2`
- Create: `ansible/roles/common/templates/h0me-host-metrics.timer.j2`
- Modify: `ansible/roles/common/tasks/main.yml`
- Modify: `ansible/roles/common/handlers/main.yml`
- Modify: `ansible/roles/node_exporter/templates/prometheus-node-exporter.j2`

**Interfaces:**
- Produces: `h0me_host_smart_healthy`, `h0me_host_reboot_required`, `h0me_host_pending_updates`, and `h0me_host_metrics_last_run_timestamp_seconds` in `/var/lib/h0me-cl0ud/metrics/health.prom`.

- [ ] **Step 1: Run a failing static contract.** Require all metric names, `mktemp` in the target directory, atomic `mv`, APT `-s`, smartctl health parsing, the two-minute timer, and node-exporter textfile configuration. Expected: FAIL because the collector is absent.
- [ ] **Step 2: Implement the script, service, timer, and exporter setting.** Run after boot and every two minutes, generate an immediate sample after installation, and preserve existing node-exporter listening behavior.
- [ ] **Step 3: Verify Bash/YAML contracts and production lint.** Expected: all PASS with no hardware serial/MAC/WWN labels.
- [ ] **Step 4: Commit** `feat: collect local host health metrics`.

### Task 2: Availability and health dashboard panels

**Files:**
- Modify: `ansible/roles/grafana/files/bare-metal-hosts.json`
- Modify: `ansible/roles/grafana/files/bare-metal-resources.json`

**Interfaces:**
- Consumes: Task 1's metric names and existing labels/selectors.

- [ ] **Step 1: Run a failing dashboard contract.** Require state timeline, availability percentage, downtime, transitions, SMART health, reboot status, pending updates, and collector age panels with the existing selectors.
- [ ] **Step 2: Implement the panels.** Use red/green mappings, meaningful units, per-host legends, and `$__range`; use the 15-second scrape interval in the downtime subquery.
- [ ] **Step 3: Verify JSON and production lint.** Expected: valid JSON, 13 overview panels and 14 resource panels, all queries covered.
- [ ] **Step 4: Commit** `feat: add availability history and health views`.

### Task 3: Audits and live rollout

**Files:**
- Modify: `ansible/roles/common/tasks/audit.yml`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`

- [ ] **Step 1: Extend read-only audits.** Check timer state, generated file, metric names, textfile output, current-host labels, and freshness without failing merely because an update or reboot is pending.
- [ ] **Step 2: Apply to `cmp-01`, then all current hosts.** Expected: no failed tasks; the final `site all` run has zero changes.
- [ ] **Step 3: Verify live metrics and dashboard queries.** Require healthy SMART results, finite values, no excluded-host data, fresh timestamps, healthy exporters, and a green full audit.
- [ ] **Step 4: Commit** `feat: audit host health metric collection`.

### Task 4: Documentation, release, and PR

**Files:**
- Modify: `docs/bare-metal-monitoring.md`, `README.md`, `ansible/README.md`, and `docs/host-onboarding.md`
- Modify: `releases/manifest.yml` and `ansible/inventory/hosts.yml`

- [ ] **Step 1: Document the new panels and collector.** Explain availability gaps/retention, metric semantics, APT cache behavior, SMART/NVMe support, collection interval, security, and nonintrusive verification.
- [ ] **Step 2: Publish the next cloud release.** Increment the common role to 0.3.0, add host metrics 0.1.0, update all README badge URLs/alt text, and update current-host release assignments.
- [ ] **Step 3: Converge and validate.** Run `apply all`, `audit all`, release/link/secret checks, and all standard Ansible checks.
- [ ] **Step 4: Commit, review, and open the PR** with `Closes #52`. Do not merge without user approval.
