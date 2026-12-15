# ceph-02 Cluster Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Join ceph-02 safely, initialize only its approved SSD/HDD, and create validated SSD/HDD replicated pools.

**Architecture:** Extend the existing `ceph` role for public-key delegation, idempotent host registration, and ceph-01-only pool management. Extend `ceph_osd` so local physical checks run on the target host while every Ceph operation delegates to ceph-01. Use exact device identity, per-device OSD registration, and fresh health gates rather than loop-index arithmetic.

**Tech Stack:** Ansible, Ceph Tentacle 20.2.5/cephadm, Python `unittest`, YAML, CRUSH replicated rules.

**Spec:** `docs/superpowers/specs/2026-12-15-ceph-02-cluster-expansion-design.md`

## Global Constraints

- Only ceph-01, ceph-02, and the existing cluster are in scope; never contact planned hosts.
- Erase only ceph-02's Samsung SSD 850 EVO 500GB and WDC WD5000LPVT-08G33T1, each exactly 500107862016 bytes. Exclude the internal OS disk, NTFS disk, and failing 2 TB HDD.
- Never copy ceph-01's private cephadm key or CephX credentials. Delegate only its public-key read.
- Require `osd.default` unmanaged and fresh `HEALTH_OK` before host join and every zap.
- Keep one MON and one active MGR. Do not claim quorum or host-level availability.
- Use host failure domains, size 2/min-size 1, eight PGs, autoscaler off, and the `rbd` application label for both pools.

## Review Focus

- A retry with one already-registered ceph-02 OSD must neither zap it again nor satisfy waits using ceph-01's three OSDs; Task 2 pins per-device metadata/tree checks and exact final count.
- `--limit ceph-02` must still administer through ceph-01 without gathered ceph-01 facts; Task 1 and Task 2 pin explicit delegation and inventory values.
- An existing but incorrect CRUSH rule or pool must fail rather than be accepted by name; Task 3 pins exact rule/pool assertions.
- Existing NTFS/RAID/OS disks must never enter destructive commands; Task 2 pins the exact two-element allowlist and path/model/size checks.
- Documentation must not confuse an RBD application label or two hosts with working clients, backup, or availability; Task 4 checks current claims and links.

---

### Task 1: Secure ceph-02 cluster join

**Files:**
- Modify: `ansible/roles/ceph/tasks/main.yml`
- Create: `ansible/roles/ceph/tasks/join.yml`
- Modify: `ansible/roles/ceph/defaults/main.yml`
- Modify: `ansible/inventory/host_vars/ceph-02.yml`
- Test: `ansible/roles/ceph/tests/test_cluster.py`

**Interfaces:**
- Produces: `ceph_join_existing` (default false, true on ceph-02), delegated ceph-01 public-key authorization, and an idempotent `join.yml` that derives the join address from `storage_vlans[30]`.

- [ ] **Step 1: Write the failing secure-join test**

Add `test_secure_cluster_join` asserting: default join is false; ceph-02 opts in; ceph-01 does not; non-initial hosts read `/etc/ceph/cephadm.id_ed25519.pub` with `delegate_to: ceph-01` and `no_log`; join reads `osd.default` unmanaged before `ceph orch host add`; host add uses `inventory_hostname` and `storage_vlans[30]`; host registration is read first and no `_admin` label is supplied.

- [ ] **Step 2: Verify RED**

Run: `/Users/lucian.hanga/.local/Cellar/ansible/15.0.0/libexec/bin/python -m unittest roles.ceph.tests.test_cluster.CephClusterConfigTest.test_secure_cluster_join -v`
Expected: FAIL because join defaults/tasks/delegation are absent.

- [ ] **Step 3: Implement secure public-key delegation and join**

On non-ceph-01 hosts, delegate the public-key slurp to ceph-01 and authorize only that decoded public key. Add `join.yml` to require fresh `HEALTH_OK`, require `osd.default.unmanaged == true`, read existing hosts, add ceph-02 only when absent, and read back its hostname/address/labels. Include it only when `ceph_join_existing` is true and not in check mode.

- [ ] **Step 4: Verify GREEN and live join**

Run the focused test, then:
`ansible-playbook playbooks/ceph.yml --limit ceph-02 --private-key ~/.ssh/h0me_cloud_admin`
Expected: prerequisites install, ceph-02 joins through 192.168.30.213, no bootstrap and no OSD creation. A repeat reports changed=0.

- [ ] **Step 5: Commit**

Commit the secure-join implementation and test with `feat: prepare ceph-02 cluster membership`.

### Task 2: Initialize the approved ceph-02 disks

**Files:**
- Modify: `ansible/roles/ceph_osd/tasks/main.yml`
- Modify: `ansible/roles/ceph_osd/tasks/initialize.yml`
- Modify: `ansible/roles/ceph_osd/defaults/main.yml`
- Modify: `ansible/inventory/host_vars/ceph-01.yml`
- Modify: `ansible/inventory/host_vars/ceph-02.yml`
- Test: `ansible/roles/ceph_osd/tests/test_osd.py`

**Interfaces:**
- Consumes: ceph-02 registration from Task 1.
- Produces: exact two-device ceph-02 allowlist, per-host approval phrase, `ceph_osd_baseline_osds` (0 on ceph-01, 3 on ceph-02), `ceph_osd_expected_cluster_osds` (3 on ceph-01, 5 on ceph-02), and `ceph_osd_admin_host: ceph-01`.

- [ ] **Step 1: Write failing generalized-safety tests**

Assert the exact ceph-02 physical paths/models/sizes/classes and expected final count five. Assert approval is `initialize-<inventory_hostname>-approved`; every Ceph command delegates to `ceph_osd_admin_host`; local `/etc/ceph/ceph.conf` is not required; fresh health and unmanaged checks precede each zap; per-device metadata/tree identity gates up/in; final counts use the expected total; no `--all-available-devices` exists.

- [ ] **Step 2: Verify RED**

Run: `/Users/lucian.hanga/.local/Cellar/ansible/15.0.0/libexec/bin/python -m unittest roles.ceph_osd.tests.test_osd -v`
Expected: new assertions FAIL on the ceph-01-only approval/count and local Ceph commands.

- [ ] **Step 3: Implement delegated, retry-safe OSD initialization**

Keep readlink/SMART/capacity/mount reads on the target. Delegate all Ceph operations to ceph-01. Replace the local config-file check with delegated host registration and health checks. Validate baseline plus already-registered approved devices before destruction. For each device, revalidate identity, require fresh health/unmanaged state, zap only if its path is absent from existing OSD metadata, create it, then require its own metadata and CRUSH node to be up/in before applying the reviewed class. Make unmanaged handling read/assert or conditional, and require exactly the expected final total/up/in counts.

- [ ] **Step 4: Verify GREEN and perform the explicitly authorized expansion**

Run focused tests and syntax checks. Reconfirm live physical paths/models/capacities/unmounted state and ceph-02 memory/swap. Run:
`ansible-playbook playbooks/ceph-osds.yml --limit ceph-02 --private-key ~/.ssh/h0me_cloud_admin --extra-vars ceph_osd_approval=initialize-ceph-02-approved`
Expected: only the approved SSD and HDD are zapped sequentially; final cluster has exactly five up/in OSDs and HEALTH_OK. A repeat makes no changes and zaps nothing.

- [ ] **Step 5: Commit**

Commit the guarded role and exact inventory with `feat: add guarded ceph-02 OSD expansion`.

### Task 3: Create SSD/HDD device-class pools

**Files:**
- Create: `ansible/roles/ceph/tasks/pools.yml`
- Modify: `ansible/roles/ceph/tasks/main.yml`
- Modify: `ansible/roles/ceph/defaults/main.yml`
- Modify: `ansible/inventory/host_vars/ceph-01.yml`
- Test: `ansible/roles/ceph/tests/test_cluster.py`

**Interfaces:**
- Consumes: five healthy OSDs with correct classes from Task 2.
- Produces: `ceph_manage_pools` (default false, true only on ceph-01) and two `ceph_pools` entries named `h0me-ssd`/`h0me-hdd`, each with matching device class, eight PGs, size 2, min-size 1, autoscaler off, and application `rbd`.

- [ ] **Step 1: Write failing pool-policy tests**

Assert the exact two pool declarations and safe defaults. Assert automation lists existing rules before create, validates `default` root/`host` chooseleaf/exact class, lists pool details before create/update, sets all declared properties idempotently, enables only the declared application, and requires HEALTH_OK afterward.

- [ ] **Step 2: Verify RED**

Run the focused pool test with Python unittest. Expected: FAIL because pool declarations and `pools.yml` are absent.

- [ ] **Step 3: Implement idempotent CRUSH and pool management**

Use `ceph osd crush rule create-replicated NAME default host CLASS` only when absent, then dump and validate the exact rule. Use `ceph osd pool ls detail --format json` to create missing pools and set only differing `size`, `min_size`, `pg_num`, `pgp_num`, `pg_autoscale_mode`, and `crush_rule`. Enable `rbd` only when absent from application metadata. Validate final state and HEALTH_OK.

- [ ] **Step 4: Verify GREEN and live pools**

Run focused tests and `ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin`. Expected: both pools match their device classes and declared policy, with zero changes on rerun. Use read-only `ceph osd map POOL probe` and `ceph osd tree` to verify returned OSDs belong to the required class.

- [ ] **Step 5: Commit**

Commit pool automation and tests with `feat: add Ceph SSD and HDD pools`.

### Task 4: Documentation and end-to-end verification

**Files:**
- Modify: `docs/ceph-cluster.md`
- Modify: `ansible/README.md`
- Modify: `README.md` only if its current-host/cluster wording requires it
- Test: existing role, documentation, release, syntax, and lint suites

**Interfaces:**
- Consumes: verified two-host/five-OSD/two-pool state from Tasks 1–3.
- Produces: current operational documentation, exact commands, limitations, and a reviewable branch for #118.

- [ ] **Step 1: Update verified operational state**

Record ceph-02 registration, its SSD/HDD models and classes, five OSDs, both pool policies, RBD-label scope, shared USB constraints, and unchanged single-MON limitation. Replace the pre-expansion disk and membership statements. Document secure join, exact approval, sequential initialization, pool commands, and zero-change validation.

- [ ] **Step 2: Run complete verification**

Run all explicit role unittest modules; documentation/local-environment/bootstrap/release tests; inventory and every AGENTS.md playbook syntax check; production ansible-lint; Ruby/shell syntax checks; and `git diff --check`. Expected: all pass with no sensitive additions.

- [ ] **Step 3: Obtain whole-branch review**

Dispatch one fresh read-only reviewer for the complete diff against the recorded base. Fix critical/important findings with failing regression tests and rerun all verification. Record any genuinely minor deferrals for the final report.

- [ ] **Step 4: Commit and open the PR**

Commit documentation and validation updates, push `feat/ceph-02-cluster-expansion`, and open a PR referencing #118 with live evidence. Do not merge without the user's approval.
