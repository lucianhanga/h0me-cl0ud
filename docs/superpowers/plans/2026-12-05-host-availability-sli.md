# Host Availability SLI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure per-host scrape availability with missing samples counted as downtime, and display availability, downtime, observed nines, instant boot uptime, and reboot counts over the selected Grafana range.

**Architecture:** Inventory-generated Prometheus recording rules normalize each current host's `up` state to `h0me_host:availability` values 1/0, including an explicit zero fallback when no series exists. Grafana uses that normalized SLI for history and range calculations; `node_boot_time_seconds` independently drives boot uptime and reboot detection. Synthetic promtool and JSON contract tests validate behavior without rebooting hosts.

**Tech Stack:** Prometheus recording rules/PromQL, promtool, Grafana JSON, Ansible, Python standard-library unit tests.

**Spec:** GitHub issue #70 and the approved availability/nines design in the conversation.

## Global Constraints

- Evaluate/scrape resolution is 15 seconds; results are an approximate scrape-based SLI, not a formal cloud SLA.
- One recording rule per current host; planned hosts are excluded.
- Use only hostname/role/region/availability-zone labels for the normalized SLI.
- Nines are `-log10(1 - availability_fraction)`; a perfect observed window may display `+Inf`, documented as no downtime observed rather than infinite real-world availability.
- SLI history begins when recording rules are deployed; do not backfill or fabricate earlier downtime.
- Do not reboot any host during implementation verification.
- This branch includes documentation PR #69 as its base; merge #69 first at delivery, then retarget the availability PR to main.

## Review Focus

- Missing `up` series returning no sample instead of zero: Task 1 tests the explicit fallback for every current host.
- Failed scrape recovery: Task 1 verifies 1 → 0 → 1 transitions.
- Downtime and nines using different denominators: Task 2 uses the same SLI and selected range for every panel and tests mathematical examples.
- Uptime appearing as historical/non-resetting data: Task 2 requires instant `time() - node_boot_time_seconds` queries in both host dashboards.
- Average host availability being interpreted as cloud SLA: Task 3 documents the boundary and per-host semantics.

---

### Task 1: Normalized availability recording rules

**Files:**
- Modify: `ansible/roles/prometheus/templates/host-alerts.yml.j2`
- Create: `ansible/roles/prometheus/files/availability-sli.test.yml`
- Modify: `ansible/roles/prometheus/tasks/main.yml`
- Modify: `ansible/roles/prometheus/tasks/audit.yml`

**Interfaces:**
- Produces: `h0me_host:availability{hostname,role,region,availability_zone}` with value 1 for successful scrape and 0 for failed or absent scrape.
- Expression per current host: `max by(hostname,role,region,availability_zone) (up{job="node",hostname="HOST"} == bool 1) or (vector(0) and on() absent(up{job="node",hostname="HOST"}))` plus static recording labels.

- [ ] Write synthetic tests for present healthy, explicit down, recovery, and entirely absent `up` series; install/run before the recording group and confirm failure.
- [ ] Add a recording group before the alert group using the existing inventory loop, without creating per-host alert duplicates.
- [ ] Install/run the new promtool test and assert one recording rule and one healthy live SLI sample per current host during audit.
- [ ] Run existing alert tests and Ansible checks; commit with `feat: record host availability SLI`.

### Task 2: Grafana availability, downtime, nines, uptime, and reboots

**Files:**
- Modify: `ansible/roles/grafana/files/bare-metal-hosts.json`
- Modify: `ansible/roles/grafana/files/node-exporter-full.json`
- Create: `ansible/roles/grafana/tests/test_dashboards.py`

**Interfaces:**
- Range availability: `100 * avg_over_time(h0me_host:availability{selectors}[$__range])`.
- Downtime seconds: `sum_over_time((1 - h0me_host:availability{selectors})[$__range:15s]) * 15`.
- Nines: `-log10(1 - avg_over_time(h0me_host:availability{selectors}[$__range]))`.
- Reboots: `changes(node_boot_time_seconds{selectors}[$__range])` aggregated by hostname.
- Instant uptime: `time() - node_boot_time_seconds{selectors}` with `instant=true`, `range=false`.

- [ ] Write failing JSON contract tests for all five queries, selector propagation, instant uptime, and stable UIDs; include reference examples of 60 seconds downtime in 24 hours/30 days.
- [ ] Replace raw-`up` history/percentage/downtime/transition panels with the normalized SLI, add nines and reboot panels, and make both host-uptime panels instant.
- [ ] Run contract tests and validate JSON; commit with `feat: visualize host availability and nines`.

### Task 3: Documentation, release, deployment, and merge

**Files:**
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `README.md`
- Modify: `releases/manifest.yml`
- Modify: `ansible/inventory/hosts.yml`

- [ ] Document normalized missing-sample behavior, nines formula/examples, perfect-window `+Inf`, resolution/history limitations, and the manual optional `cmp-01` reboot check.
- [ ] Publish `cloud-2026.12.10` and host availability `0.1.0` with README badge/inventory assignments.
- [ ] Run the full static/test suite, deploy `site mgmt-01`, verify three healthy SLI series and dashboard APIs, require zero-change reapply, converge with `apply all`, and run `audit all`.
- [ ] Open the stacked PR, merge #69 first with the user's existing delivery authorization, retarget/resolve normally without force-push, merge the availability PR, close #70, clean up branches/worktrees, and report exact Grafana/reboot-check steps.
