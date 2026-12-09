# Host Alerting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add low-noise host alerts, a loopback-only Alertmanager, Grafana integration, and three documented validation levels.

**Architecture:** Prometheus evaluates version-controlled rules, self-scrapes over loopback, and delivers alerts to a native Alertmanager on `mgmt-01`. Alertmanager groups alerts for inspection but uses a `null` receiver, so no external notifications are sent. Grafana queries Alertmanager over loopback.

**Tech Stack:** Prometheus 2.45, Alertmanager 0.26.0+ds-1ubuntu0.3, Grafana 13.3.2, Ansible, promtool/amtool, Ruby validation.

**Spec:** `docs/superpowers/specs/2026-12-02-host-alerting-design.md`

## Global Constraints

- Target only current hosts; install management services only on `mgmt-01`.
- Grafana/Prometheus/Alertmanager listen on loopback ports 3000/9090/9093.
- Use receiver `null`; no external notifications or notification credentials.
- Level 2 may stop/start only `prometheus-node-exporter` on `cmp-01`.
- Level 3 documentation uses `systemctl reboot` on `cmp-01` only; never shutdown, poweroff, or halt.

## Review Focus

- Missing `up` series must alert as well as an existing target reporting zero.
- Alert `for` durations and rule-unit-test timestamps must agree.
- Go alert templates must survive Jinja rendering unchanged.
- The null receiver must preserve Alertmanager visibility without sending external messages.
- Recovery tests must leave node exporter running and all current hosts healthy.

---

### Task 1: Prometheus alert rules and synthetic tests

**Files:**
- Create: `ansible/roles/prometheus/templates/host-alerts.yml.j2`
- Create: `ansible/roles/prometheus/files/host-alerts.test.yml`
- Modify: `ansible/roles/prometheus/templates/prometheus.yml.j2`
- Modify: `ansible/roles/prometheus/tasks/main.yml`
- Modify: `ansible/inventory/group_vars/all.yml`

**Interfaces:**
- Produces: `/etc/prometheus/rules/host.yml`, `/etc/prometheus/tests/host-alerts.test.yml`, a local `prometheus` scrape job, and Alertmanager target `127.0.0.1:9093`.

- [ ] **Step 1: Run a failing static contract.** Require all seven rule names, their durations, `/etc/prometheus/rules/*.yml`, the self-scrape job, and the synthetic test file. Expected: FAIL because rules/tests are absent.
- [ ] **Step 2: Implement the rules and tests.** Use raw Jinja blocks for Go templates, generate `HostMetricsMissing` per current host, add promtool tests for pending/firing timing, and validate configuration/rules/tests before handlers restart Prometheus.
- [ ] **Step 3: Verify contracts, syntax, and lint.** Expected: static contracts and production lint PASS.
- [ ] **Step 4: Commit** `feat: add baseline Prometheus alert rules`.

### Task 2: Alertmanager, Grafana, and tunnel integration

**Files:**
- Create: `ansible/roles/alertmanager/defaults/main.yml`, `tasks/main.yml`, `handlers/main.yml`, `templates/alertmanager.yml.j2`, and `templates/alertmanager-default.j2`
- Modify: `ansible/playbooks/site.yml`
- Modify: `ansible/roles/grafana/templates/prometheus-datasource.yml.j2`
- Modify: `ansible/h0me-host`

**Interfaces:**
- Produces: enabled `prometheus-alertmanager` on `127.0.0.1:9093`, route receiver `null`, Grafana datasource UID `alertmanager`, and `./h0me-host tunnel` forwarding all three ports.

- [ ] **Step 1: Run failing integration contracts.** Require the pinned Alertmanager package, loopback/cluster listener settings, null receiver, Grafana `implementation: prometheus`, and tunnel port 9093. Expected: FAIL because the role and integration are absent.
- [ ] **Step 2: Implement the role and integrations.** Render `/etc/prometheus/alertmanager.yml` and `/etc/default/prometheus-alertmanager`, validate with `amtool check-config`, and enable the service.
- [ ] **Step 3: Verify contracts, Ruby syntax, and production lint.** Expected: all PASS.
- [ ] **Step 4: Commit** `feat: add loopback-only Alertmanager`.

### Task 3: Audits and live deployment

**Files:**
- Modify: `ansible/playbooks/audit.yml`
- Create: `ansible/roles/alertmanager/tasks/audit.yml`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`
- Modify: `ansible/roles/grafana/tasks/audit.yml`

- [ ] **Step 1: Implement read-only audits.** Require exact loopback listeners, healthy local services, expected rule names, successful promtool/amtool checks, and both Grafana data sources. Do not fail merely because an alert is firing.
- [ ] **Step 2: Apply `h0me-host site mgmt-01`.** Expected: no failed tasks and valid configurations; run again and require zero changes.
- [ ] **Step 3: Verify all access paths.** Through `h0me-host tunnel`, require Prometheus readiness/rules, Alertmanager readiness/status, Grafana health, and both authenticated data sources. Confirm the former LAN ports remain closed.
- [ ] **Step 4: Commit** `feat: audit host alerting services`.

### Task 4: Three-level testing, documentation, and release

**Files:**
- Modify: `docs/bare-metal-monitoring.md`, `README.md`, `docs/host-onboarding.md`, and `ansible/README.md`
- Modify: `releases/manifest.yml` and `ansible/inventory/hosts.yml`

- [ ] **Step 1: Run Level 1 tests.** Require all static checks, synthetic rules tests, and full read-only audit to pass with healthy hosts.
- [ ] **Step 2: Run Level 2 on `cmp-01`.** Stop only node exporter, observe HostDown pending/firing in Prometheus and its arrival through Alertmanager's API, then start exporter and prove recovery and audit health.
- [ ] **Step 3: Document all levels.** Include exact commands, URLs, expected timing/results, cleanup, and the Level 3 `systemctl reboot` warning/workflow. Never document shutdown or poweroff as a test action.
- [ ] **Step 4: Publish the next cloud release.** Add verified Alertmanager metadata/badge, update current-host release assignments, converge records with `apply all`, and rerun `audit all`.
- [ ] **Step 5: Commit, review, and open the PR** with `Closes #50`, evidence for Levels 1/2, and the manual Level 3 instructions. Do not merge without user approval.
