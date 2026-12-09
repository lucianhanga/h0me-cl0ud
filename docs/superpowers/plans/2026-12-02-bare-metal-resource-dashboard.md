# Bare-Metal Resource Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a linked, provisioned Grafana dashboard for detailed bare-metal resource saturation and hardware/network health.

**Architecture:** Reuse the existing Prometheus datasource, labels, file provider, and selectors. Keep the current overview unchanged except for a drill-down link to a second ten-panel resource dashboard.

**Tech Stack:** Grafana 13.3.2 JSON, Prometheus/node exporter, PromQL, Ansible, Ruby standard-library validation.

**Spec:** `docs/superpowers/specs/2026-12-02-bare-metal-resource-dashboard-design.md`

## Global Constraints

- Use UID `h0me-bare-metal-resources` and existing `hostname`, `region`, and `availability_zone` selectors.
- Use only live-verified metrics; no process-running/blocked or SMART claims.
- Apply only to `mgmt-01`, preserve zero-change idempotence, and do not change credentials or host roles.

## Review Focus

- Load must be normalized per CPU core rather than compared raw across machines.
- Idle disks must not produce misleading negative or infinite latency/IOPS values.
- Missing management-only services on non-management hosts must not be treated as failures.
- Excluded-host queries must return no data, and reciprocal links must preserve time and variables.

---

### Task 1: Resource dashboard and drill-down links

**Files:**
- Create: `ansible/roles/grafana/files/bare-metal-resources.json`
- Modify: `ansible/roles/grafana/files/bare-metal-hosts.json`
- Modify: `ansible/roles/grafana/tasks/main.yml`

**Interfaces:**
- Produces: dashboard UID `h0me-bare-metal-resources` and reciprocal links with `includeVars: true` and `keepTime: true`.

- [ ] **Step 1: Run a failing JSON contract.** Require the new file, UID, ten panels, all selectors in every target, live-verified metric names, and reciprocal links. Expected: FAIL because the dashboard does not exist.
- [ ] **Step 2: Implement the dashboard and links.** Normalize load by core count; use positive rate guards for disk operations; use `state="active"` for systemd health; add panel descriptions and meaningful units; install the new file through Ansible.
- [ ] **Step 3: Verify JSON and production lint.** Expected: valid JSON, ten panels, selector/link contracts PASS, and lint PASS.
- [ ] **Step 4: Commit** `feat: add bare-metal resource dashboard`.

### Task 2: Live provisioning, query verification, and documentation

**Files:**
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `README.md`
- Modify: PR #48 body

- [ ] **Step 1: Apply `h0me-host site mgmt-01`.** Expected: the new dashboard is provisioned with no failed tasks; the next apply has zero changes.
- [ ] **Step 2: Verify every live query.** Require data for all applicable hosts, per-host disk/network/temperature series, synchronized clocks, active common services, and no data for excluded-host variants. Verify both dashboard links through the authenticated Grafana API.
- [ ] **Step 3: Document the resource dashboard.** List its ten views and the drill-down path; run release/link/audit checks and update PR #48 without closing the alert increment.
- [ ] **Step 4: Commit** `docs: describe bare-metal resource views`.
