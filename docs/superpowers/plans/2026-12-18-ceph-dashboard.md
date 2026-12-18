# Resilient Ceph Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy an Ansible-managed native Ceph dashboard on a three-MON/three-MGR control plane and expose it only through per-host SSH forwarding.

**Architecture:** Expand ceph-01/02/03 to explicit three-host MON/MGR placements, configure per-MGR HTTPS listeners on management VLAN 10, and provide `h0me-host dashboard HOST` for local forwarding. Scrape MGR metrics from every current manager so the active manager supplies telemetry after failover. Keep the existing Grafana stack separate.

**Tech Stack:** Ansible, Ceph Tentacle 20.2.5/cephadm, Ruby, Python unittest/YAML/Jinja, Prometheus/promtool, Grafana, OpenSSH.

**Spec:** `docs/superpowers/specs/2026-12-18-ceph-dashboard-design.md`

## Global Constraints

- Dashboard listeners use only `192.168.10.13`, `.14`, and `.15` on TCP 8443; never bind Wi-Fi/OOB or wildcard addresses.
- MONs use the reviewed VLAN 30 addresses and MGRs run only on current ceph-01/02/03.
- All configuration and credential operations are Ansible-managed and idempotent; existing credentials are not reset on routine applies.
- Use strict SSH host-key checking and the existing configured private key; never reset trust automatically.
- Keep generated credentials under `~/private/h0me-cl0ud/credentials/` and TLS private material inside Ceph's protected configuration; no secrets in Git or logs.
- Enable non-GET dashboard API auditing and disable payload logging.
- Preserve Ceph version, networks, OSDs, pool policy, and unmanaged `osd.default`; no RBD, disk, firewall, or power changes.
- Do not intentionally stop a node, MON, MGR, OSD, or service for failure testing.
- Do not deploy a duplicate cephadm monitoring stack or embed Grafana into the Ceph dashboard.
- Rebase onto `main` after PR #135 is merged rather than duplicating its pool-label/screenshot change.
- Do not merge the final PR without explicit user approval.

## Review Focus

- A new or renamed MGR must fail closed rather than opening a wildcard/unreviewed listener; Task 3 tests global fallback and per-daemon writes before enablement.
- Failed/empty reads and false-valued settings must force a write instead of comparing equal accidentally; Task 3 evaluates that behavior.
- An existing `admin` account must not have its password reset on every apply; Task 4 tests absent versus existing accounts and protected input.
- A standby or unavailable manager must not produce an unusable browser redirect or a false total-metrics outage; Tasks 2, 3, and 5 test empty active metrics, HTTP 503 standby behavior, and alternate-host forwarding.
- Planned, management, or unknown hosts must never be contacted by the dashboard tunnel; Task 5 tests rejection without invoking SSH.

---

### Task 1: Expand the Ceph control plane to three reviewed hosts

**Files:**
- Modify: `ansible/roles/ceph/defaults/main.yml`
- Modify: `ansible/roles/ceph/tasks/bootstrap.yml`
- Modify: `ansible/roles/ceph/tests/test_cluster.py`

**Interfaces:**
- Produces: `ceph_control_plane_hosts: [ceph-01, ceph-02, ceph-03]` and `ceph_control_plane_counts` with `mon: 3` and `mgr: 3` for all later tasks.
- Preserves: the existing `ceph_mon_ip` bootstrap address and `cephadm` administrative delegation to ceph-01.

- [ ] **Step 1: Write failing placement and quorum tests**

Add tests requiring the exact three-host list and counts, explicit `ceph_control_plane_hosts | join(' ')` placement for MON and MGR, three quorum members, and one active plus two standby MGRs. Require HEALTH_OK, exact current-host membership, no `_admin` label on joining hosts, and readback of the resulting placements. Assert that no all-available-host or wildcard placement is used.

- [ ] **Step 2: Run the tests and verify they fail**

Run: `/Users/lucian.hanga/.local/Cellar/ansible/15.0.0/libexec/bin/python ansible/roles/ceph/tests/test_cluster.py -v`
Expected: FAIL because the current counts are one and placement is count-only.

- [ ] **Step 3: Implement explicit MON/MGR expansion**

Declare the exact host list and counts. Replace count-only `ceph orch apply` with explicit placements. Read `ceph status`, `ceph mon dump`, `ceph mgr dump`, and `ceph orch ps`; require three MONs in quorum, three running MGRs, one active/two standbys, exact placements, and HEALTH_OK after reconciliation. Keep all changes on the existing ceph-01 administrative path.

- [ ] **Step 4: Run tests, syntax, and lint**

Run the Step 2 test, `ansible-playbook playbooks/ceph.yml --syntax-check`, and `ansible-lint playbooks/ceph.yml` from `ansible/`.
Expected: all pass.

- [ ] **Step 5: Apply and verify the control plane**

Run `ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin`. Verify three MONs in quorum and one active/two standby MGRs without stopping anything. Repeat the apply and require zero changes.

- [ ] **Step 6: Commit**

```bash
git add ansible/roles/ceph
git commit -m "feat: expand Ceph control plane to three hosts"
```

### Task 2: Preserve MGR telemetry through manager failover

**Files:**
- Modify: `ansible/inventory/group_vars/ceph.yml`
- Modify: `ansible/inventory/host_vars/ceph-01.yml`
- Create: `ansible/inventory/host_vars/ceph-02.yml` only if absent; otherwise modify it.
- Modify: `ansible/inventory/host_vars/ceph-03.yml`
- Modify: `ansible/roles/prometheus/templates/prometheus.yml.j2`
- Modify: `ansible/roles/prometheus/templates/host-alerts.yml.j2`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`
- Modify: `ansible/roles/prometheus/tests/test_ceph_scrape.py`
- Modify: `ansible/roles/prometheus/tests/test_ceph_alerts.py`
- Modify: `ansible/roles/prometheus/files/ceph-alerts.test.yml`

**Interfaces:**
- Consumes: `ceph_control_plane_hosts` and each host's existing VLAN 10 address.
- Produces: one `ceph` job with one labeled static target per enabled current Ceph host and a live audit requiring all targets plus at least one fresh active core-health sample.

- [ ] **Step 1: Write failing multi-manager rendering and failover tests**

Render the scrape template with enabled/current, disabled, and enabled/planned hosts. Require three exact targets with host/role/region/zone labels and no planned target. Add a synthetic case where one manager is down and another supplies `ceph_health_status`: `CephScrapeFailing` identifies the failed target while `CephMetricsMissing` remains inactive. Add a case where no manager supplies core health and require `CephMetricsMissing`.

- [ ] **Step 2: Run the focused tests and verify they fail**

Run both focused Python test files with the Ansible-bundled Python.
Expected: FAIL because only ceph-01 is enabled/scraped and the audit expects one target.

- [ ] **Step 3: Implement multi-manager scraping and audits**

Enable observability on the three current Ceph hosts with their existing management addresses and port 9283. Render all enabled current Ceph targets in one `ceph` job with `honor_labels: true`. Preserve the seven alerts and direct `up == 1`/`timestamp(up) < 60` dashboard predicate. Change audits to require every configured target, at least one `ceph_health_status`, and at least one fresh active sample; never sum duplicate active samples into capacity.

- [ ] **Step 4: Run focused and synthetic tests**

Run both Python files. Apply the reviewed mgmt-01 scope with `./h0me-host site mgmt-01`, then require `promtool test rules /etc/prometheus/tests/ceph-alerts.test.yml` to return SUCCESS. Repeat the apply and require zero changes.

- [ ] **Step 5: Commit**

```bash
git add ansible/inventory ansible/roles/prometheus
git commit -m "feat: scrape Ceph metrics across all managers"
```

### Task 3: Configure dashboard listeners, TLS, standby behavior, and auditing

**Files:**
- Create: `ansible/roles/ceph/tasks/dashboard.yml`
- Modify: `ansible/roles/ceph/defaults/main.yml`
- Modify: `ansible/roles/ceph/tasks/main.yml`
- Create: `ansible/roles/ceph/tests/test_dashboard.py`

**Interfaces:**
- Consumes: three running MGRs and their `orch ps` hostname/daemon-ID mapping.
- Produces: `ceph_dashboard_enabled`, per-daemon management listeners on 8443, `standby_behaviour=error`, HTTP 503, enabled audit API, and disabled payload logging.

- [ ] **Step 1: Write failing listener and configuration-order tests**

Require per-daemon `mgr/dashboard/<daemon-id>/server_addr` writes for all three management addresses, global ceph-01 fallback, port 8443, SSL true, standby error/503, audit enabled, and payload logging disabled. Assert settings and certificate existence precede initial module enablement, failed/empty reads force writes, only the dashboard module restarts for changed settings, and no wildcard listener, credential value, host reboot, or duplicate monitoring command appears.

- [ ] **Step 2: Run the dashboard test and verify it fails**

Run: `/Users/lucian.hanga/.local/Cellar/ansible/15.0.0/libexec/bin/python ansible/roles/ceph/tests/test_dashboard.py -v`
Expected: FAIL because the defaults/tasks are absent.

- [ ] **Step 3: Implement guarded dashboard configuration**

Default `ceph_dashboard_enabled` to false and opt in only on ceph-01. Discover MGR daemon IDs, map each hostname to its inventory VLAN 10 address, and apply per-daemon addresses plus global settings before enablement. Reuse the observability task's failed/empty-read and boolean/numeric/string comparison rules. Use `get-audit-api-enabled`/`get-audit-api-log-payload` before the corresponding set commands. Generate a self-signed certificate only if Ceph has no certificate/key, without printing private material. Enable only the dashboard module and read back every setting.

- [ ] **Step 4: Run tests, syntax, and lint**

Run the new test, Ceph syntax check, and production Ceph lint. Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/ceph
git commit -m "feat: configure resilient Ceph dashboard listeners"
```

### Task 4: Add protected, idempotent administrative credentials

**Files:**
- Modify: `ansible/roles/ceph/defaults/main.yml`
- Create: `ansible/roles/ceph/tasks/dashboard_credentials.yml`
- Modify: `ansible/roles/ceph/tasks/dashboard.yml`
- Modify: `script/bootstrap-local.rb`
- Modify: `test/bootstrap_local_test.rb`
- Modify: `ansible/roles/ceph/tests/test_dashboard.py`

**Interfaces:**
- Produces: `ceph_dashboard_admin_user: admin` and persistent `credentials/ceph-dashboard-admin-password` under `h0me_cloud_private_root`.
- Consumes: Task 3's configured HTTPS listeners and certificate.

- [ ] **Step 1: Write failing credential-lifecycle tests**

Require a mode-0700 persistent `credentials` directory and a generated 32-character password file with mode 0600. Require `ac-user-show admin` before creation, protected file/stdin input, `no_log` on password tasks, and no reset when the account exists. Assert the credential file is never copied into the repository or printed by a command.

- [ ] **Step 2: Run the credential tests and verify they fail**

Run the dashboard and bootstrap test files. Expected: FAIL because the directory and protected tasks are absent.

- [ ] **Step 3: Implement persistent credential creation and dashboard setup**

Add the private credentials directory to idempotent bootstrap. Generate the password through Ansible's password lookup with `no_log`, protect the local file, and copy it to a root-only file under `/etc/ceph`. If `admin` is absent, use `dashboard set-login-credentials admin -i <protected-file>`; if present, do not reset it. Read back the account without exposing its password. Include this task before dashboard enablement.

- [ ] **Step 4: Apply and verify HTTPS access**

Run focused tests and `ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin`. Use a direct OpenSSH local forward for this pre-wrapper check. Require exact management listeners, no OOB listener, valid TLS using the generated public certificate as the verification bundle, a working admin login, and no logged credential. Repeat the apply and require zero changes.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/ceph script/bootstrap-local.rb test/bootstrap_local_test.rb
git commit -m "feat: manage Ceph dashboard credentials safely"
```

### Task 5: Add per-host SSH dashboard forwarding

**Files:**
- Modify: `ansible/h0me-host`
- Create: `test/h0me_host_dashboard_test.rb`

**Interfaces:**
- Produces: `h0me-host dashboard [HOST]`, defaulting to ceph-01 and forwarding local TCP 8443 to the selected current Ceph host's management dashboard on 8443.

- [ ] **Step 1: Write failing wrapper tests without contacting hosts**

Use Ruby `Open3`, a temporary directory, and a fake `ssh` executable that prints its arguments. Require the default ceph-01 forwarding and an explicit ceph-02 forwarding to `192.168.10.14:8443` through `cloudadmin@192.168.1.205`, with the configured key and strict host-key options. Require mgmt-01, unknown, and planned names to be rejected before the fake SSH is called. Assert usage documents the action and alternate-host recovery.

- [ ] **Step 2: Run the wrapper test and verify it fails**

Run: `ruby test/h0me_host_dashboard_test.rb`
Expected: FAIL because the action is unknown.

- [ ] **Step 3: Implement the dashboard action**

Extend usage, action defaults, and validation. Read the selected current Ceph host's `ansible_host` and `inventory/host_vars/HOST.yml` VLAN 10 address, remove its CIDR suffix, and execute SSH with local `8443:<management-address>:8443`. Print `https://localhost:8443` and instructions to stop and repeat the command with another current Ceph host after failure. Do not change routes or trust.

- [ ] **Step 4: Run wrapper tests and a real forwarding check**

Run the Ruby test and `ruby -c ansible/h0me-host`. Use `h0me-host dashboard ACTIVE_HOST`, open `https://localhost:8443`, and inspect the cluster without making a management change. If the selected MGR returns standby HTTP 503, close the tunnel and repeat with the active host; do not trigger a transition.

- [ ] **Step 5: Commit**

```bash
git add ansible/h0me-host test/h0me_host_dashboard_test.rb
git commit -m "feat: add SSH-forwarded Ceph dashboard access"
```

### Task 6: Document and verify the complete dashboard path

**Files:**
- Modify: `docs/ceph-cluster.md`
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `docs/implementation-epics.md`
- Modify: `README.md`
- Modify: `ansible/README.md`
- Create: `docs/images/ceph-dashboard-screenshot.png` if the final reviewed evidence includes a screenshot.

**Interfaces:**
- Produces: current control-plane topology, dashboard login/access instructions, alternate-host recovery, credential handling, and explicit failover limitations.

- [ ] **Step 1: Update the operational documentation**

Document the two web interfaces without claiming two independent monitoring stacks, three MONs/MGRs, exact management endpoints, `h0me-host dashboard HOST`, protected credential location, self-signed certificate behavior, 503 standby handling, and manual alternate-host recovery. Replace the old single-MON/MGR limitation and distinguish untested deliberate failover from verified configuration.

- [ ] **Step 2: Run complete repository validation**

Run every role Python test, all Ruby release/documentation/local/bootstrap checks, Ruby/shell syntax, every playbook syntax check, production ansible-lint, and `git diff --check`. Expected: zero failures.

- [ ] **Step 3: Run final live verification**

Require HEALTH_OK, three MONs in quorum, one active/two standby MGRs, nine up/in OSDs, and 17 active+clean PGs. Verify no Wi-Fi/OOB dashboard listener, exact management listeners, TLS verification, credential privacy, working login through the active host, all MGR scrape targets, fresh active metrics, and no new Ceph alerts. Repeat the Ceph and mgmt-01 applies and require zero changes. The known unrelated monitoring-backup audit failure must remain separately reported.

- [ ] **Step 4: Review the whole branch**

Dispatch a fresh read-only whole-branch reviewer. Resolve Critical/Important findings with failing tests first. Do not merge unless the user explicitly approves.

- [ ] **Step 5: Commit, push, and open the PR**

```bash
git add docs README.md ansible/README.md
git commit -m "docs: document resilient Ceph dashboard operations"
git push -u origin feat/ceph-dashboard
gh pr create --base main --head feat/ceph-dashboard --title "Deploy a resilient SSH-forwarded Ceph dashboard" --body "Closes #136."
```
