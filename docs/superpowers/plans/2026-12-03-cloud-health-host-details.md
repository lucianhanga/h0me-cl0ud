# Cloud Health and Host Details Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an executive cloud-health dashboard and a linked Node Exporter Full individual-host view.

**Architecture:** Custom provisioned JSON supplies global and repeated host tiles. A pinned community dashboard is adapted to the existing hostname label and linked into the current dashboard hierarchy. Node exporter adds aggregate process metrics for the detailed view.

**Tech Stack:** Grafana 13.3.2 JSON, Node Exporter Full ID 1860 revision 42, PromQL, Ansible, Ruby standard-library validation.

**Spec:** `docs/superpowers/specs/2026-12-03-cloud-health-host-details-design.md`

## Global Constraints

- Use stable UIDs `h0me-cloud-health` and `h0me-node-exporter-full`.
- Reuse `hostname`, `region`, and `availability_zone`; never create per-host dashboard copies.
- Use Node Exporter Full revision 42 with source attribution and no sensitive labels.
- Do not change alerts, notification routing, firewalls, or MikroTik work.
- Apply only to current hosts and require zero-change idempotence.

## Review Focus

- Zero alerts/problems must render as numeric zero, not empty or misleading healthy metrics.
- Hostname/UID translation must work in both navigation directions and preserve time.
- Repeated host tiles must honor multi-select and region/zone filters.
- Community-template queries must parse even where optional hardware metrics are absent.
- Process collection must expose aggregate counts only, never process arguments.

---

### Task 1: Executive cloud-health dashboard

**Files:**
- Create: `ansible/roles/grafana/files/cloud-health.json`
- Modify: `ansible/roles/grafana/tasks/main.yml`

**Interfaces:**
- Produces: UID `h0me-cloud-health`, global health tiles, and reusable host tiles with horizontal hostname repetition.

- [ ] **Step 1: Run a failing JSON contract.** Require global host/alert/SMART/reboot/update/service tiles, five repeated host views, existing selectors, finite-zero fallbacks, and stable UID. Expected: FAIL because the dashboard is absent.
- [ ] **Step 2: Implement the dashboard and Ansible copy task.** Use meaningful units, mappings, thresholds, no arbitrary health score, and explicit zero fallbacks.
- [ ] **Step 3: Verify JSON and production lint.** Expected: valid JSON and all contracts PASS.
- [ ] **Step 4: Commit** `feat: add executive cloud health dashboard`.

### Task 2: Adapted Node Exporter Full and navigation

**Files:**
- Create: `ansible/roles/grafana/files/node-exporter-full.json`
- Modify: `ansible/roles/grafana/files/cloud-health.json`
- Modify: `ansible/roles/grafana/files/bare-metal-hosts.json`
- Modify: `ansible/roles/grafana/files/bare-metal-resources.json`
- Modify: `ansible/roles/grafana/tasks/main.yml`
- Modify: `ansible/roles/grafana/tasks/audit.yml`
- Modify: `ansible/roles/node_exporter/templates/prometheus-node-exporter.j2`

**Interfaces:**
- Produces: UID `h0me-node-exporter-full`, hostname-based `node` variable, process metrics, and reciprocal dashboard links.

- [ ] **Step 1: Run failing adaptation contracts.** Require pinned JSON, stable UID, hostname selector, no redundant nodename variable, no instance-based node selectors, process collector, and dashboard links. Expected: FAIL because the dashboard is absent.
- [ ] **Step 2: Generate the adapted dashboard from the official revision 42 API.** Preserve panel structure and attribution, adapt only the datasource/host/navigation behavior, and install it with Ansible.
- [ ] **Step 3: Verify JSON, links, and production lint.** Expected: valid JSON and all contracts PASS.
- [ ] **Step 4: Commit** `feat: add individual host detail dashboard`.

### Task 3: Live validation, documentation, and release

**Files:**
- Modify: `docs/bare-metal-monitoring.md`, `README.md`, and `ansible/README.md`
- Modify: `releases/manifest.yml` and `ansible/inventory/hosts.yml`

- [ ] **Step 1: Apply `site all`.** Expected: all current hosts receive the process collector and management receives the dashboards; the final run has zero changes.
- [ ] **Step 2: Verify live queries and provisioning.** Require finite executive results, all applicable host series, excluded-host behavior, successful parsing of every distinct Node Exporter Full expression, and authenticated dashboards. Record optional sections with no current data.
- [ ] **Step 3: Document the hierarchy and limitations.** Include direct links, global/host tile semantics, community revision/source, process aggregates, missing hardware data, and verification.
- [ ] **Step 4: Publish the next cloud release and badges.** Add Node Exporter Full `rev42`, update current-host assignments, converge records, and rerun `audit all`.
- [ ] **Step 5: Commit, review, and open the PR** with `Closes #54`. Do not merge without user approval.
