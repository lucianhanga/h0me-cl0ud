# Initial ceph-01 Cluster Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and validate a pinned cephadm control plane and three guarded OSDs on ceph-01, with current architecture and expansion documentation.

**Architecture:** One Ansible role prepares and bootstraps current Ceph hosts; a separate role handles explicitly approved disk destruction. Physical-port device mappings, model/capacity assertions, and no-all-available-device rules protect the OS disk and unrelated hardware.

**Tech Stack:** Ansible, Python unittest/YAML, Ceph Tentacle 20.2.5, cephadm, Podman, Ubuntu 24.04.

**Spec:** `docs/superpowers/specs/2026-12-11-ceph-01-cluster-design.md`

## Global Constraints

- Contact only current `ceph-01`; never contact planned hosts.
- Use Ceph `20.2.5`, cephadm SHA-256 `4cc603527d44ad8e753e1ed8a8e65cdcc05584fed74d1407425e0ae17ae13f55`, and image digest `sha256:4337ac8ac81d40df136e5eac92ca53bb52360a5e039f3d1f7935e729eb5ef42c`.
- Preserve Wi-Fi default routing, use VLANs 30/40, and do not expose the dashboard or duplicate monitoring stack.
- Require `ceph_osd_approval=initialize-ceph-01-approved`, explicit physical-port paths, model/capacity matches, and no mounted device before any zap.
- Never commit private keys, CephX material, bootstrap output, serials, UUIDs, or hardware identifiers.

## Review Focus

- A changed USB device at a previously approved path must fail model/capacity checks before any destructive command.
- A second control-plane run must not create another cluster or rotate credentials.
- A failed OSD initialization must not report success or continue to later disks.
- Later disk attachment must not trigger automatic OSD creation.
- Single-host health output must not be described as host redundancy or backup.

---

### Task 1: Tested Ansible prerequisites

**Files:**
- Create: `ansible/roles/ceph/defaults/main.yml`, `ansible/roles/ceph/tasks/main.yml`, `ansible/roles/ceph/tests/test_cluster.py`
- Create: `ansible/inventory/group_vars/ceph.yml`, `ansible/playbooks/ceph.yml`
- Modify: `ansible/inventory/host_vars/ceph-01.yml`

**Interfaces:**
- Produces: pinned `ceph_version`, `ceph_image`, `ceph_cephadm_checksum`, network/SSH settings, and `ceph_osd_devices` entries with `path`, `expected_model`, and `expected_size`.

- [ ] Write tests that require current-only targeting, exact version/digest/checksum pins, Podman/Chrony/LVM prerequisites, disabled dashboard/monitoring, memory limits, and preservation of Wi-Fi routing.
- [ ] Run `python -m unittest roles.ceph.tests.test_cluster -v`; verify failure because the role is absent.
- [ ] Implement only prerequisite installation, pinned cephadm installation, `/etc/ceph`, dedicated orchestrator key generation, and required services. Runtime checks that need cephadm are skipped in check mode.
- [ ] Run the role tests, `ansible-playbook playbooks/ceph.yml --syntax-check`, and production `ansible-lint playbooks/ceph.yml`; verify green.
- [ ] Apply `ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin` and a second run; verify successful convergence and no second credential generation.
- [ ] Commit the prerequisite implementation.

### Task 2: Guarded control-plane bootstrap

**Files:**
- Create: `ansible/roles/ceph/tasks/bootstrap.yml`
- Modify: `ansible/roles/ceph/tasks/main.yml`, `ansible/roles/ceph/tests/test_cluster.py`

**Interfaces:**
- Consumes: Task 1 pins and SSH/network settings.
- Produces: one MON/MGR on `192.168.30.212`, public/cluster networks, 2 GiB OSD memory target, and idempotent `/etc/ceph/ceph.conf` bootstrap guard.

- [ ] Add failing tests for one-time bootstrap, MON/public/cluster addresses, single-host defaults, no-log bootstrap output, no second key rotation, and post-bootstrap health/version assertions.
- [ ] Run `python -m unittest roles.ceph.tests.test_cluster -v`; verify the new assertions fail.
- [ ] Implement the bootstrap include and guarded post-configuration, with no bootstrap when `/etc/ceph/ceph.conf` already exists.
- [ ] Run unit/syntax/lint checks; apply the playbook twice and verify MON/MGR status, correct version/networks, no duplicate bootstrap, and Wi-Fi recovery.
- [ ] Commit the control-plane implementation.

### Task 3: Explicitly approved three-disk initialization

**Files:**
- Create: `ansible/roles/ceph_osd/defaults/main.yml`, `ansible/roles/ceph_osd/tasks/main.yml`, `ansible/roles/ceph_osd/tests/test_osd.py`
- Create: `ansible/playbooks/ceph-osds.yml`

**Interfaces:**
- Consumes: Task 1 `ceph_osd_devices` and a healthy Task 2 control plane.
- Produces: three registered/up/in OSDs and unmanaged `osd.default` reconciliation.

- [ ] Write failing tests requiring the exact approval phrase, three explicit physical-port paths, expected model/byte-size checks, OS/mount rejection, sequential zap/add, health waits, no `--all-available-devices`, and final unmanaged state.
- [ ] Run `python -m unittest roles.ceph_osd.tests.test_osd -v`; verify failure because the role is absent.
- [ ] Implement the guarded role with no destructive fallback and no continuation after a failed disk.
- [ ] Run unit/syntax/lint checks. Reconfirm current disk identities and run `ansible-playbook playbooks/ceph-osds.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin --extra-vars ceph_osd_approval=initialize-ceph-01-approved` exactly once.
- [ ] Verify three up/in OSDs, accurate raw capacity, HEALTH_OK, unmanaged `osd.default`, unchanged OS disk/Wi-Fi, and a safe no-approval refusal on a subsequent run.
- [ ] Commit the OSD implementation and actual validation evidence without private identifiers.

### Task 4: Architecture, expansion, release, and final validation

**Files:**
- Create: `docs/ceph-cluster.md`
- Modify: `README.md`, `ansible/README.md`, `AGENTS.md`, `docs/host-onboarding.md`, `releases/manifest.yml`, `ansible/inventory/hosts.yml`

**Interfaces:**
- Documents the deployed Task 2/3 behavior and the safe path to future current hosts without claiming #96–#99 outcomes.

- [ ] Add the current architecture, secret/health operations, destructive-playbook command, replacement-disk warnings, three-host expansion policy, limitations, and release metadata. Publish cloud release `2026.12.11` and Ceph `20.2.5` on `ceph-01`.
- [ ] Update validation command lists and all Ceph/cloud badges; do not modify unrelated component versions.
- [ ] Run all role tests, all playbook syntax checks, production Ansible lint, `ruby script/validate-release.rb`, `ruby test/validate_docs_test.rb`, `ruby script/validate-docs.rb`, link/sensitive-identifier checks, and `git diff --check`.
- [ ] Perform a fresh whole-branch review, fix blocking findings with regression tests, then commit.
- [ ] Push, open a PR closing #92–#95, merge after the established user-approved workflow, delete its topic branch/worktree, and leave #96–#99 for subsequent work.
