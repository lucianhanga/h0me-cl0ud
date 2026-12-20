# Grafana Service Status Overview Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a slim live Grafana status overview with badges and host drill-downs, and make titles, section names, and information help comprehensive across all seven provisioned dashboards.

**Architecture:** Keep the existing Ansible-provisioned JSON dashboards and Prometheus health sources. Add recursive content/geometry-independent dashboard tests, static inventory/version synchronization tests, collapsible host rows, and role-aware managed-service badges without introducing a web application or collector stack.

**Tech Stack:** Grafana 13.3.2 dashboard JSON, Prometheus/PromQL, Ansible, Python `unittest`, Ruby/YAML/Minitest, Markdown, existing browser screenshot workflow.

**Spec:** `docs/superpowers/specs/2026-12-20-grafana-service-status-overview-design.md`

## Global Constraints

- Preserve stable dashboard UIDs, existing health semantics, SSH-only access, and deep-diagnostic links.
- Every inventory-current host remains visible even without an `up` series; missing telemetry is **NO DATA**, never healthy.
- Installation, enabled state, and declared versions do not independently prove health.
- Do not mark standby Ceph managers down for empty cluster series or oneshot collectors down for being inactive.
- Do not add dependencies, public exposure, custom JavaScript, persistent animation, credentials, or sensitive identifiers.
- Do not contact or apply to any host without explicit authorization for `mgmt-01`; never contact planned hosts.

## Review Focus

- A current host with no telemetry could disappear: synchronize the custom host choices with all five inventory-current hosts and test the no-data mapping.
- Active persistent units versus timers/oneshots could be misrepresented: test the exact managed-unit catalog and all-unit failed-service query.
- Nested row panels could escape the help audit: recursively test every content panel in all seven dashboard JSON files.
- Declared versions could drift from the release manifest: compare all displayed component versions and planned states through Ruby's standard YAML/JSON parsers.
- Visual grouping could hide alerts or expose sensitive details: inspect every changed dashboard, active-alert state, help text, light/dark theme, narrow viewport, and screenshot after deployment.

---

### Task 1: Standardize dashboard titles, sections, and information help

**Files:**
- Create: `ansible/roles/grafana/tests/test_dashboard_content.py`
- Modify: all seven `ansible/roles/grafana/files/{backup-health,bare-metal-hosts,bare-metal-resources,ceph-health,cloud-health,node-exporter-full,ups-health}.json`

**Interfaces:**
- Consumes: existing dashboard `panels`, nested row `panels`, `title`, `description`, and `uid` fields.
- Produces: recursive `content_panels(dashboard)` and `rows(dashboard)` test helpers and a complete title/description/section baseline used by Task 2.

- [ ] **Step 1: Write failing dashboard-content tests**

Create tests that load all seven JSON files, recursively traverse row contents, require a non-empty dashboard description, require a unique non-empty title and meaningful description for every content panel, and require non-empty row titles. Pin the 22 currently missing descriptions by requiring coverage for Bare-metal hosts (9), Ceph health (8), and Node Exporter Full quick summary (5). Require the expanded section progressions named in the spec and expanded Node Exporter Full section names without changing its UID or queries.

- [ ] **Step 2: Watch the content audit fail**

Run: `python3 -m unittest ansible/roles/grafana/tests/test_dashboard_content.py`
Expected: FAIL for missing dashboard descriptions, 22 missing panel descriptions, and absent/abbreviated sections.

- [ ] **Step 3: Complete the dashboard-content audit**

Add the five missing dashboard descriptions and 22 missing panel descriptions; review every existing description against the spec's what/units/aggregation/meaning/missing-data/limitations standard. Add the specified sections to the six custom dashboards and expand Node Exporter Full section titles while preserving all existing query semantics, UIDs, and deep links. Keep already adequate descriptions unchanged.

- [ ] **Step 4: Run focused and existing dashboard tests**

Run: `python3 -m unittest discover -s ansible/roles/grafana/tests -p 'test_*.py'`
Expected: PASS, including existing availability, Ceph, UPS, and alert-layout tests; update only assertions intentionally replaced by the new section layout.

- [ ] **Step 5: Commit the content standard**

```bash
git add ansible/roles/grafana/files ansible/roles/grafana/tests/test_dashboard_content.py ansible/roles/grafana/tests/test_dashboards.py ansible/roles/grafana/tests/test_ceph_dashboard.py ansible/roles/grafana/tests/test_ups_dashboard.py
git commit -m "docs: standardize Grafana dashboard guidance"
```

### Task 2: Build the slim status overview and host/service drill-downs

**Files:**
- Modify: `ansible/roles/grafana/files/cloud-health.json`
- Modify: `ansible/roles/grafana/tests/test_dashboards.py`
- Create: `test/grafana_release_sync_test.rb`
- Modify: `AGENTS.md`

**Interfaces:**
- Consumes: Task 1's recursive content helpers, existing Prometheus expressions, `ansible/inventory/hosts.yml`, and `releases/manifest.yml`.
- Produces: Cloud health sections `Cloud status`, `Issues requiring attention`, `Hosts and managed services`, and `Managed components and declared versions`; inventory-complete host choices; static declared-version badges/table synchronized by tests.

- [ ] **Step 1: Write failing overview and synchronization tests**

In `test_dashboards.py`, require the four exact sections, collapsed hostname rows, current host status/failed-service/resource panels, managed active-service badges using the spec's persistent-unit/timer catalog, all-unit failed-service coverage, explicit no-data/zero wording, and existing detail links with host/time context. Require custom host choices for exactly `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03`, independent of `up` series.

In `test/grafana_release_sync_test.rb`, parse the manifest and dashboard; require displayed `cloud-2026.12.11` and all displayed component versions/deployment scopes to equal the manifest, with OpenStack and Kubernetes identified only as planned. Add the Ruby test command to `AGENTS.md`.

- [ ] **Step 2: Watch the new overview tests fail**

Run: `python3 -m unittest ansible/roles/grafana/tests/test_dashboards.py && ruby test/grafana_release_sync_test.rb`
Expected: FAIL for the missing overview structure, inventory-complete host choices, service catalog, and declared-version section.

- [ ] **Step 3: Implement Cloud health**

Create the slim global status/alert badges and prominent active-issue list. Make each host row collapsed by default and reveal availability, alerts, active/failed managed services, CPU/memory/root-filesystem badges, and detail links. Use literal status text and explicit no-data behavior. Add the collapsed component/version section from the manifest without treating planned components as deployed. Preserve existing queries unless a test demonstrates a semantic defect; retain the 30-second refresh and stable UID.

- [ ] **Step 4: Run all dashboard and release checks**

Run: `python3 -m unittest discover -s ansible/roles/grafana/tests -p 'test_*.py' && ruby test/grafana_release_sync_test.rb && ruby script/validate-release.rb && git diff --check`
Expected: PASS with every current host and displayed manifest value synchronized.

- [ ] **Step 5: Commit the live overview**

```bash
git add ansible/roles/grafana/files/cloud-health.json ansible/roles/grafana/tests test/grafana_release_sync_test.rb AGENTS.md
git commit -m "feat: add Grafana service status drill-downs"
```

### Task 3: Update operator documentation and run local validation

**Files:**
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `docs/documentation-conventions.md`
- Modify: `test/current_state_docs_test.rb` only if its documentation contract is affected

**Interfaces:**
- Consumes: Tasks 1–2 dashboard structure and help conventions.
- Produces: current operator navigation, status/version semantics, and reusable Grafana title/help guidance.

- [ ] **Step 1: Update the documentation**

Document the four Cloud health sections, collapsed host drill-down workflow, managed-service versus oneshot behavior, declared-version limitations, dashboard-wide information help, and unchanged SSH tunnel commands. Add Grafana title/section/description review rules to `docs/documentation-conventions.md`, linking the researched Grafana/status-page guidance. Update any stale existing descriptions or screenshot captions without claiming live verification yet.

- [ ] **Step 2: Run the complete local project suite**

Run every command in `AGENTS.md`, including all Ruby/Python tests, documentation/release validation, shell/Ruby syntax, Ansible inventory and playbook syntax, and production `ansible-lint`. Run `git diff --check`.
Expected: all local checks pass before any host apply.

- [ ] **Step 3: Commit documentation and local verification**

```bash
git add docs/bare-metal-monitoring.md docs/documentation-conventions.md test/current_state_docs_test.rb AGENTS.md
git commit -m "docs: explain Grafana status and drill-downs"
```

### Task 4: Verify on mgmt-01 and refresh visual evidence

**Files:**
- Modify: affected `docs/images/*-screenshot.png` and `docs/bare-metal-monitoring.md` captions only after live verification

**Interfaces:**
- Consumes: the committed dashboard JSON and existing `h0me-host` commands.
- Produces: verified mgmt-01 deployment, accessible drill-down evidence, and refreshed privacy-reviewed screenshots.

- [ ] **Step 1: Obtain explicit authorization and apply only to mgmt-01**

Stop and ask before host configuration. Once authorized, run `cd ansible && ./h0me-host site mgmt-01`, or ask the operator to run it. Do not expand to other hosts.

- [ ] **Step 2: Run read-only operational verification**

Run `cd ansible && ./h0me-host audit mgmt-01`. Through `./h0me-host tunnel`, verify all seven dashboards, the four Cloud health sections, every current host including no-data behavior, active/failed service badges, manifest versions, active alerts, panel information help, detail links, light/dark themes, and a narrow viewport. Do not stop services or create an outage to manufacture a test state.

- [ ] **Step 3: Refresh and inspect screenshots**

Capture only the affected provisioned views using the existing PNG naming and clickable-preview conventions. Inspect originals for readable titles/help evidence, correct health semantics, and absence of credentials or sensitive identifiers. Update captions to match verified behavior.

- [ ] **Step 4: Revalidate and commit visual evidence**

Run the documentation validators, focused tests, `git diff --check`, and any test affected by changed captions. Commit the screenshots and documentation updates with `docs: refresh Grafana status views`.
