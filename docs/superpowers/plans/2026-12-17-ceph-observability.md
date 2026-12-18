# Ceph Observability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Ceph health, capacity, and OSD observability to the existing Prometheus, Alertmanager, and Grafana stack without duplicate monitoring services or administrative exposure.

**Architecture:** Enable Ceph's MGR `prometheus` module on ceph-01 and bind its read-only endpoint to `192.168.10.13:9283`. Scrape that endpoint from mgmt-01 with `honor_labels: true`, provision one Ceph health dashboard, and add synthetic-tested low-noise alerts.

**Tech Stack:** Ansible, Ceph Tentacle 20.2.5/cephadm, Prometheus, Grafana, Python unittest/YAML, promtool.

**Spec:** `docs/superpowers/specs/2026-12-17-ceph-observability-design.md`

## Global Constraints

- Enable the exporter only on reviewed `ceph-01`; default `ceph_observability_enabled: false`.
- Use `192.168.10.13:9283`, a 15-second scrape interval, and `honor_labels: true`. Disable MGR response caching and set `stale_cache_strategy=fail`.
- Do not enable the Ceph dashboard or cephadm's monitoring stack.
- No RBD, disk, OSD, pool-policy, firewall, power, or shutdown changes.
- No credentials, keyrings, serials, or other hardware identifiers in metrics, tests, screenshots, or documentation.
- Preserve existing node, backup, and UPS behavior; do not alert solely on the documented single-MON/MGR design.

## Review Focus

- A changed MGR setting must restart only the MGR module, not the whole host; test the notification/restart condition in Task 1.
- A disabled host or future non-MGR host must receive no listener/scrape/alert rules; test default and current-only scoping in Tasks 1, 2, and 4.
- Empty, missing, or unhealthy MGR responses must not be presented as healthy; test scrape failure and missing-series alerts in Task 4.
- Existing node/backup/UPS suites must remain enabled after adding Ceph fixtures; test the complete default test list in Task 4.
- Screenshots and metric examples must not contain secrets or hardware identifiers; add explicit assertions/review in Tasks 3 and 5.

---

### Task 1: Configure the MGR exporter on ceph-01

**Files:**
- Modify: `ansible/roles/ceph/defaults/main.yml`
- Modify: `ansible/roles/ceph/tasks/main.yml`
- Create: `ansible/roles/ceph/tasks/observability.yml`
- Modify: `ansible/inventory/host_vars/ceph-01.yml`
- Test: `ansible/roles/ceph/tests/test_observability.py`

**Interfaces:**
- Produces: `ceph_observability_enabled`, `ceph_observability_address`, `ceph_observability_port`, and `ceph_observability_scrape_interval` for later Prometheus and documentation tasks.

- [ ] **Step 1: Write failing configuration tests**

Create `test_observability.py` and assert:
- defaults are `false`, port `9283`, and interval `15`;
- ceph-01 opts in with address `192.168.10.13`;
- the task list writes `mgr/prometheus/server_addr`, `server_port`, `scrape_interval`, `cache`, and `stale_cache_strategy` before initial enablement, enables only `prometheus`, and restarts an already-enabled module only after a configuration change;
- no dashboard/monitoring-stack enablement or host reboot exists;
- the observability include is conditional on `ceph_observability_enabled` and `inventory_hostname == "ceph-01"`.

- [ ] **Step 2: Run the test and verify it fails**

Run: `/Users/lucian.hanga/.local/Cellar/ansible/15.0.0/libexec/bin/python ansible/roles/ceph/tests/test_observability.py -v`
Expected: FAIL because the defaults and task file are absent.

- [ ] **Step 3: Implement the guarded MGR configuration**

Add the defaults and ceph-01 host values. Include `observability.yml` only for the opted-in ceph-01. Read and apply current settings before enabling `prometheus`; force a write when a setting read fails or is empty. Enable the module when absent, and restart only the MGR module when an already-enabled module has changed settings. Read back effective settings and require exact values. No other MGR module or service is changed.

- [ ] **Step 4: Run the test and verify it passes**

Run the Step 2 command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/ceph ansible/inventory/host_vars/ceph-01.yml
git commit -m "feat: configure Ceph MGR metrics on ceph-01"
```

### Task 2: Scrape the MGR endpoint from Prometheus

**Files:**
- Modify: `ansible/roles/prometheus/templates/prometheus.yml.j2`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`
- Test: `ansible/roles/prometheus/tests/test_ceph_scrape.py`

**Interfaces:**
- Consumes: Task 1's enabled/address/port variables.
- Produces: a `ceph` scrape job and a live target check used by later alerts/dashboard validation.

- [ ] **Step 1: Write failing scrape tests**

Assert that the template adds `job_name: ceph`, `honor_labels: true`, the exact ceph-01 endpoint, and host/role/region/zone labels only when ceph-01 has opted in. Assert that the audit selects `labels.job == "ceph"`, requires exactly one healthy target, and queries `up{job="ceph"}` without changing the node-target assertions.

- [ ] **Step 2: Run the test and verify it fails**

Run: `/Users/lucian.hanga/.local/Cellar/ansible/15.0.0/libexec/bin/python ansible/roles/prometheus/tests/test_ceph_scrape.py -v`
Expected: FAIL because the Ceph job/audit checks are absent.

- [ ] **Step 3: Implement the conditional scrape and audit**

Add the Ceph job only when `hostvars['ceph-01']['ceph_observability_enabled']` is true. Use `honor_labels: true`, the exact address/port, and inventory labels. Add read-only target and `up{job="ceph"}` assertions without weakening existing checks.

- [ ] **Step 4: Run the test and verify it passes**

Run the Step 2 command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/prometheus
git commit -m "feat: scrape Ceph MGR metrics from Prometheus"
```

### Task 3: Provision the Ceph health dashboard

**Files:**
- Create: `ansible/roles/grafana/files/ceph-health.json`
- Modify: `ansible/roles/grafana/tasks/main.yml`
- Modify: `ansible/roles/grafana/tasks/audit.yml`
- Test: `ansible/roles/grafana/tests/test_ceph_dashboard.py`

**Interfaces:**
- Produces: dashboard UID `h0me-ceph-health`, URL `/d/h0me-ceph-health/ceph-health`, and tested Prometheus queries for Task 4 alert links and Task 5 documentation.

- [ ] **Step 1: Write failing dashboard tests**

Assert the UID/title, `editable: false`, host/region/zone selectors, Prometheus datasource, and panels for cluster health, MON quorum, OSD up/in state, raw/pool capacity, latency, and recovery activity. Assert that queries use inventory selectors and that no serial, keyring, credential, or raw hardware identifier appears in the JSON. Assert that the role copies and audits `ceph-health.json`.

- [ ] **Step 2: Run the test and verify it fails**

Run: `python3 ansible/roles/grafana/tests/test_ceph_dashboard.py -v`
Expected: FAIL because the dashboard file is absent.

- [ ] **Step 3: Implement the dashboard and provisioning**

Create a valid Grafana dashboard using the provisioned JSON patterns. Use only metrics supplied by the MGR exporter, with explicit units and readable empty/unsupported states. Copy and audit it through the existing Grafana role.

- [ ] **Step 4: Run the test and verify it passes**

Run the Step 2 command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/grafana
git commit -m "feat: add Ceph health Grafana dashboard"
```

### Task 4: Add synthetic-tested Ceph alerts

**Files:**
- Modify: `ansible/roles/prometheus/templates/host-alerts.yml.j2`
- Create: `ansible/roles/prometheus/files/ceph-alerts.test.yml`
- Modify: `ansible/roles/prometheus/tasks/main.yml`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`
- Modify: `ansible/roles/prometheus/defaults/main.yml`
- Test: `ansible/roles/prometheus/tests/test_ceph_alerts.py`

**Interfaces:**
- Produces: `CephHealthDegraded`, `CephMONQuorumLost`, `CephOSDDown`, `CephCapacityHigh`, `CephScrapeFailing`, `CephMetricsMissing`, and `CephUnexpectedDaemonVersion` alerts, all linked to the Task 3 dashboard.

- [ ] **Step 1: Write failing alert-contract tests**

Assert every alert name and dashboard link. Require:
- active warning/error `ceph_health_detail` for degraded health;
- zero `ceph_mon_quorum_status` for quorum loss;
- zero `ceph_osd_up` for down OSDs;
- used/total capacity above `0.8` for 15 minutes;
- `up{job="ceph"} == 0` for scrape failure;
- `absent(up{job="ceph"})` for missing telemetry;
- `ceph_osd_metadata` versions that do not contain the declared `ceph_version` for unexpected versions.

Require a synthetic pending/firing/recovery or missing-data scenario for every alert and an unchanged default list containing host, backup, UPS, and Ceph fixtures. Assert that no rule alerts only because one MON/MGR is expected.

- [ ] **Step 2: Run the test and verify it fails**

Run: `/Users/lucian.hanga/.local/Cellar/ansible/15.0.0/libexec/bin/python ansible/roles/prometheus/tests/test_ceph_alerts.py -v`
Expected: FAIL because the alerts and fixtures are absent.

- [ ] **Step 3: Implement the alerts and promtool scenarios**

Add the conditional Ceph rules only when ceph-01 observability is enabled. Give each alert an actionable annotation and dashboard link. Add independent promtool scenarios with explicit labels and expected annotations. Install and run the Ceph fixture alongside all existing suites, and include the seven alert names in the audit's expected set.

- [ ] **Step 4: Run the test and verify it passes**

Run the Step 2 command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/prometheus
git commit -m "feat: add synthetic-tested Ceph alerts"
```

### Task 5: Document, deploy, and verify end to end

**Files:**
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `docs/ceph-cluster.md`
- Modify: `docs/implementation-epics.md`
- Modify: `README.md`
- Create: `docs/images/grafana-ceph-health-screenshot.png`
- Modify: `ansible/README.md`

**Interfaces:**
- Consumes: all prior task interfaces and the live MGR/Prometheus/Grafana path.
- Produces: current operational documentation and evidence without changing pool or failure-handling policy.

- [ ] **Step 1: Update the documentation**

Document the read-only management listener, exact dashboard URL, current coverage, seven provisioned dashboards, alert behavior, and remaining single-MON/MGR and shared-USB limitations. Replace the statement that Ceph telemetry is entirely absent with the implemented coverage. Explain that no RBD client work or failure testing is implied.

- [ ] **Step 2: Run all repository validation**

Run all role test files with the Ansible-bundled Python, all documentation/release/local-environment/bootstrap checks, Ruby/shell syntax, all playbook syntax checks, production ansible-lint, and `git diff --check`. Expected: zero failures.

- [ ] **Step 3: Apply the reviewed scopes**

Run:

```bash
ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
./h0me-host site mgmt-01
```

Confirm the exact MGR listener, effective settings, one healthy Ceph target, loaded alert rules, dashboard API, and quiet healthy cluster. Repeat both applies and require zero changes. Do not use any power, OSD-stop, or destructive operation.

- [ ] **Step 4: Capture and inspect the dashboard**

Use the existing temporary headless-Chrome process through the SSH tunnel. Save only `docs/images/grafana-ceph-health-screenshot.png`, inspect it at native size, and delete the browser profile/script afterward. Do not expose secrets or private identifiers. Add meaningful alt text and link it from the monitoring guide.

- [ ] **Step 5: Run the final audit and review**

Run `./h0me-host audit mgmt-01`. Report any unrelated existing alert/backup failure separately. Request an independent whole-change review, resolve Critical/Important findings, then commit and push all remaining changes and open a PR referencing #97. Do not merge unless the user explicitly approves.

```bash
git add docs ansible README.md
git commit -m "docs: document Ceph observability"
```
