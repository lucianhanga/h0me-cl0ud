# Secure Bare-Metal Grafana Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy a provisioned Grafana bare-metal dashboard on `mgmt-01`, with Grafana and Prometheus accessible only through SSH-forwarded loopback ports.

**Architecture:** A native Grafana OSS 13.3.2 package and the existing Prometheus package run on `mgmt-01`. Grafana queries Prometheus over loopback; Prometheus scrapes all current node exporters over the lab LAN. Ansible provisions services, inventory labels, data source, and dashboard as code.

**Tech Stack:** Ansible Core, Ubuntu 24.04, Prometheus 2.45, Grafana OSS 13.3.2, JSON/YAML, Ruby standard-library validation, PromQL.

**Spec:** `docs/superpowers/specs/2026-12-02-grafana-bare-metal-design.md`

## Global Constraints

- Target only `mgmt-01` for the canary and never contact planned hosts.
- Grafana listens on `127.0.0.1:3000`; Prometheus listens on `127.0.0.1:9090`.
- Node exporters remain reachable at their inventory addresses on port `9100`.
- Use bounded labels `hostname`, `role`, `region`, and `availability_zone` derived from inventory.
- Use Grafana OSS `13.3.2` from the signed stable APT repository; no container runtime or Grafana Ansible collection.
- Secret-bearing Ansible tasks use `no_log`; no credential enters Git, logs, issues, or shell history.
- This is the visualization increment of #45; alerts, Loki, Tempo, HTTPS, firewalls, and HA are out of scope.

## Review Focus

- A reapplication must preserve the generated admin password and make no configuration changes.
- A secret must not leak through task output, diffs, process arguments, committed files, or GitHub text.
- Loopback-only UI/API listeners must not interrupt outbound node-exporter scraping or local Grafana queries.
- Dashboard queries must return no data when selectors exclude all hosts and must include only current hosts under `All`.
- Package/conffile behavior must preserve the pre-seeded admin password on both first installation and upgrades.

---

### Task 1: Prometheus loopback listener and inventory labels

**Files:**
- Modify: `ansible/inventory/group_vars/all.yml`
- Modify: `ansible/roles/prometheus/defaults/main.yml`
- Modify: `ansible/roles/prometheus/tasks/main.yml`
- Modify: `ansible/roles/prometheus/handlers/main.yml`
- Modify: `ansible/roles/prometheus/templates/prometheus.yml.j2`
- Create: `ansible/roles/prometheus/templates/prometheus-default.j2`

**Interfaces:**
- Produces: `prometheus_listen_address: 127.0.0.1`, `prometheus_port: 9090`, `/etc/default/prometheus`, and `node` targets labeled with `hostname`, `role`, `region`, and `availability_zone`.

- [ ] **Step 1: Run a failing static contract check.** Use Ruby to require the listen variables, `/etc/default/prometheus` template, and all four labels in the scrape template. Expected: FAIL because the listen configuration and labels are absent.
- [ ] **Step 2: Implement the listener and scrape changes.** Render `ARGS="--config.file=/etc/prometheus/prometheus.yml --web.listen-address={{ prometheus_listen_address }}:{{ prometheus_port }}"`; render one static config per current host and derive role from the existing management/compute/ceph groups.
- [ ] **Step 3: Verify static checks and Ansible syntax/lint.** Expected: contract PASS, all three playbook syntax checks PASS, production lint PASS.
- [ ] **Step 4: Commit** `feat: restrict Prometheus and label host targets`.

### Task 2: Secured native Grafana service

**Files:**
- Create: `ansible/roles/grafana/defaults/main.yml`
- Create: `ansible/roles/grafana/tasks/main.yml`
- Create: `ansible/roles/grafana/handlers/main.yml`
- Create: `ansible/roles/grafana/templates/grafana.ini.j2`
- Create: `ansible/roles/grafana/templates/grafana-apt.list.j2`
- Modify: `ansible/playbooks/site.yml`

**Interfaces:**
- Consumes: Task 1's loopback Prometheus listener.
- Produces: enabled `grafana-server` on `127.0.0.1:3000`, package version `13.3.2`, and persistent initial admin secret in `/etc/grafana/grafana.ini`.

- [ ] **Step 1: Run a failing role contract check.** Require package `grafana=13.3.2`, `gpg-full.key`, `127.0.0.1`, disabled anonymous access/sign-up, and `no_log` on every secret-bearing task. Expected: FAIL because the role is absent.
- [ ] **Step 2: Implement repository, pre-seeded secret, package, and service.** Before package installation, create `/etc/grafana`, generate a password only when no non-default password exists, and render a root/grafana `0640` configuration. Use the package's normal conffile preservation and enable the service only after configuration.
- [ ] **Step 3: Verify the contract and Ansible syntax/lint.** Expected: all PASS and no literal generated password in Git.
- [ ] **Step 4: Commit** `feat: add secured bare-metal Grafana role`.

### Task 3: Provisioned bare-metal dashboard

**Files:**
- Create: `ansible/roles/grafana/files/bare-metal-hosts.json`
- Create: `ansible/roles/grafana/templates/prometheus-datasource.yml.j2`
- Create: `ansible/roles/grafana/templates/dashboard-provider.yml.j2`
- Modify: `ansible/roles/grafana/tasks/main.yml`

**Interfaces:**
- Consumes: Task 1's labels and Task 2's loopback Prometheus URL.
- Produces: datasource UID `prometheus`, dashboard UID `h0me-bare-metal-hosts`, and variables `hostname`, `region`, and `availability_zone`.

- [ ] **Step 1: Run a failing dashboard contract check.** Parse the expected JSON and require the stable UID, the three variables, and availability/CPU/memory/filesystem/disk/network/time-offset/uptime queries using all selector variables. Expected: FAIL because the dashboard is absent.
- [ ] **Step 2: Implement datasource, file provider, and dashboard.** Use `http://127.0.0.1:9090`, disable UI edits, and install JSON with a 30-second refresh and six-hour default range.
- [ ] **Step 3: Verify JSON/YAML contracts and production lint.** Expected: valid JSON/YAML, all required queries present, and lint PASS.
- [ ] **Step 4: Commit** `feat: provision the bare-metal host dashboard`.

### Task 4: Read-only audit and live management canary

**Files:**
- Modify: `ansible/playbooks/audit.yml`
- Create: `ansible/roles/prometheus/tasks/audit.yml`
- Create: `ansible/roles/grafana/tasks/audit.yml`
- Modify: `ansible/README.md` and `docs/bare-metal-monitoring.md` only for the new audit commands and SSH-forwarded access.

**Interfaces:**
- Consumes: Tasks 1–3's listeners, labels, datasource UID, and dashboard UID.

- [ ] **Step 1: Reproduce the old access assumption.** From the controller, direct `192.168.1.208:9090` currently responds before deployment; document that the audit must instead check Prometheus locally on `mgmt-01` after loopback enforcement.
- [ ] **Step 2: Implement local-only Prometheus and Grafana audits.** Assert service/package state, local health, three labeled targets, provisioned resources, loopback listeners, and disabled anonymous access without printing the admin secret.
- [ ] **Step 3: Apply `h0me-host site mgmt-01`.** Expected: no failed tasks; Grafana 13.3.2 and the new Prometheus configuration are installed. Run a second apply and require zero changes.
- [ ] **Step 4: Verify the real access path.** Start SSH forwarding for local ports `3000` and `9090`; require both local browser APIs to respond, the former LAN Prometheus API to be unreachable, all three targets `UP`, expected labels, and dashboard data for all hosts. Run the audit and require PASS with zero changes.
- [ ] **Step 5: Commit** `feat: audit secure monitoring access`.

### Task 5: Documentation, release metadata, and PR

**Files:**
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `ansible/README.md`
- Modify: `docs/host-onboarding.md`
- Modify: `README.md`
- Modify: `releases/manifest.yml`
- Modify: `ansible/inventory/hosts.yml`

**Interfaces:**
- Produces: the next immutable cloud release with verified Grafana 13.3.2 metadata and badges; no alert/Loki/Tempo claims.

- [ ] **Step 1: Update operational documentation.** Include the single SSH forwarding command, `localhost:3000`, `localhost:9090/classic/targets`, secret retrieval over SSH, dashboard ownership, security limits, and future Loki/Tempo direction.
- [ ] **Step 2: Publish the verified release metadata.** Increment the cloud micro release, add supported Grafana 13.3.2 on `mgmt-01`, retain Prometheus `2.45.3+ds-2ubuntu0.3`, and update current-host assignments and README badge alt text/URLs.
- [ ] **Step 3: Converge the release records and run full validation.** Apply the common baseline to all current hosts, then require release validation, JSON/link checks, all playbook syntax checks, production lint, `git diff --check`, the full live audit, and a secret scan to pass.
- [ ] **Step 4: Commit and open the PR** with `Part of #45`, verification evidence, the SSH access command, and the remaining alert increment. Do not merge without user approval.
