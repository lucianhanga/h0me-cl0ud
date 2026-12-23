# Ceph RBD Client for cmp-01 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Configure least-privilege RBD access on cmp-01 and prove real disposable-image I/O entirely through Ansible.

**Architecture:** A focused `ceph_rbd_client` role delegates CephX reconciliation to ceph-01 and configures only cmp-01. A separate explicit acceptance playbook creates a unique disposable image, validates mapped-device identity before raw I/O, and always verifies unmapping before deleting that image.

**Tech Stack:** Ansible, Python 3 standard library, Ruby/Minitest, Ceph `ceph`/`rbd` CLI on Ubuntu 24.04.

**Spec:** `docs/superpowers/specs/2026-12-23-ceph-rbd-client-design.md`

**Execution amendment:** Live compatibility evidence showed that the cluster allows only `aes256k`, while Ubuntu's Squid client and Linux 6.8 kernel cannot use it for kernel RBD. The implementation therefore uses official Tentacle 20.2.5 packages and NBD rather than legacy `aes` or a kernel upgrade. It also adds dry-run/read-only execution guards, exact CephX capability serialization, trailing-newline and release-key checksum validation, and NBD-specific map/cleanup handling. All mutations remained within the reviewed cmp-01 client and disposable-image scope.

## Global Constraints

- Every mutation runs through Ansible; direct access is read-only diagnostics only.
- Target only `cmp-01`; delegate Ceph administration only to `ceph-01` and never contact planned hosts.
- Preserve existing pools, OSDs, RGW resources, OpenStack services, and `h0me-test-01`.
- Grant `client.cmp-01` only `mon 'profile rbd'` and one OSD `profile rbd` capability for each of `h0me-ssd` and `h0me-hdd`.
- Never log or commit CephX keys; the cmp-01 keyring is root-only mode `0600` and private operator material remains outside Git.
- Acceptance uses only a unique 16 MiB disposable image in `h0me-ssd`; verify unmapping before exact-image deletion.
- No Glance/Cinder/Nova integration, CephFS/MDS deployment, host-failure claim, reboot, shutdown, firewall, or RouterOS change.

## Review Focus

- Partial mapping failure: cleanup must rediscover the unique image's actual device and must not delete while mapped; Task 3's YAML contract and live acceptance exercise this.
- Pre-existing identity: broader/wrong capabilities must converge without key rotation or wildcard access; Task 1 tests exact-capability validation and stable-key reconciliation.
- Wrong or ambiguous device: raw I/O must be refused; Task 1 validator tests and Task 3 device-resolution ordering cover it.
- Unauthorized pool access: RGW listing must fail without permitting a mutation; Task 1 and the live read-only check cover it.
- Inventory/OpenStack isolation: planned hosts and VM services must remain untouched; Task 1 playbook assertions and Task 4 health/VM checks cover it.

---

### Task 1: CephX and cmp-01 client setup

**Files:**
- Create: `ansible/roles/ceph_rbd_client/defaults/main.yml`
- Create: `ansible/roles/ceph_rbd_client/tasks/main.yml`
- Create: `ansible/roles/ceph_rbd_client/files/validate_rbd_state.py`
- Create: `ansible/roles/ceph_rbd_client/tests/test_client.py`
- Create: `ansible/playbooks/ceph-rbd-client.yml`
- Modify: `ansible/inventory/host_vars/cmp-01.yml`

**Interfaces:**
- Produces: `validate_rbd_state.py auth` reads an auth document from stdin and exits zero only for exact `client.cmp-01` capabilities; `device POOL IMAGE` reads `rbd device list --format json` and prints the one matching device or fails.
- Produces: `playbooks/ceph-rbd-client.yml` configures `/etc/ceph/ceph.conf` and `/etc/ceph/ceph.client.cmp-01.keyring`, installs `ceph-common`, and validates permitted/denied pool access.

- [ ] **Step 1: Write failing validator and configuration tests**

Create `test_client.py` with tests that:
- accept `client.cmp-01` with `mon=profile rbd` and OSD profiles for exactly `h0me-ssd`/`h0me-hdd`;
- reject wrong entity, missing key, wildcard/mon-admin/manager capabilities, missing pools, and additional pools;
- return `/dev/rbd7` only when exactly one device matches the requested pool/image and reject zero, multiple, or wrong-image matches;
- require `ceph-rbd-client.yml` to use `hosts: compute:&current`, exactly one play host, `inventory_hostname == "cmp-01"`, and delegated administration to `ceph-01`;
- require secret-bearing auth/copy tasks to use `no_log: true`, keyring mode `0600`, and no OpenStack/pool/OSD/RouterOS mutation commands.

- [ ] **Step 2: Run the tests and verify RED**

Run: `python3 -m unittest discover -s ansible/roles/ceph_rbd_client/tests -p 'test_*.py'`
Expected: import/file errors because the role and validator do not exist.

- [ ] **Step 3: Implement the validator, role, inventory opt-in, and playbook**

Implement `validate_rbd_state.py` using only the standard library and never print key material. Implement exact-capability comparison and reconciliation that uses `auth get-or-create` only for a missing identity and `auth caps` only for differing capabilities, preserving an existing key. Read final auth JSON and validate it before distributing the keyring. Install `ceph-common`, verify Wi-Fi/VLAN 30 and `HEALTH_OK`, copy the non-secret config, validate both RBD pools, and require `rbd ls h0me-rgw-buckets-hot` to fail with permission denied.

- [ ] **Step 4: Run unit and Ansible checks**

Run:
```bash
python3 -m unittest discover -s ansible/roles/ceph_rbd_client/tests -p 'test_*.py'
cd ansible && ansible-playbook playbooks/ceph-rbd-client.yml --syntax-check && ansible-inventory --graph
```
Expected: all tests pass; syntax/inventory succeed and select only current hosts.

- [ ] **Step 5: Commit**

```bash
git add ansible/roles/ceph_rbd_client ansible/playbooks/ceph-rbd-client.yml ansible/inventory/host_vars/cmp-01.yml
git commit -m "feat: configure least-privilege Ceph RBD client"
```

### Task 2: Guarded operator commands

**Files:**
- Modify: `ansible/h0me-ceph`
- Modify: `test/h0me_ceph_test.rb`

**Interfaces:**
- Consumes: Task 1's `playbooks/ceph-rbd-client.yml`.
- Produces: `h0me-ceph apply-rbd-client` and `check-rbd`, both fixed to `--limit cmp-01` and the reviewed setup playbook.

- [ ] **Step 1: Add failing wrapper tests**

Extend `test/h0me_ceph_test.rb` to require both new actions in help, assert their exact playbook/limit/key arguments, and reject extra hostname arguments before any fake command executes. `check-rbd` uses `ceph-rbd-client.yml --check`; acceptance is added separately in Task 3.

- [ ] **Step 2: Run wrapper tests and verify RED**

Run: `ruby test/h0me_ceph_test.rb`
Expected: `Unknown action: apply-rbd-client` and missing help/action failures.

- [ ] **Step 3: Implement only setup/check actions first**

Add the shared action validation, help text, and fixed playbook execution for `apply-rbd-client` and `check-rbd`; leave acceptance dispatch for Task 3.

- [ ] **Step 4: Run wrapper tests**

Run: `ruby test/h0me_ceph_test.rb`
Expected: all existing and new setup/check tests pass.

- [ ] **Step 5: Commit setup/check wrapper changes**

```bash
git add ansible/h0me-ceph test/h0me_ceph_test.rb
git commit -m "feat: add guarded RBD client commands"
```

### Task 3: Disposable RBD acceptance workflow

**Files:**
- Create: `ansible/playbooks/ceph-rbd-acceptance.yml`
- Modify: `ansible/roles/ceph_rbd_client/tests/test_client.py`
- Modify: `ansible/h0me-ceph`
- Modify: `test/h0me_ceph_test.rb`

**Interfaces:**
- Consumes: Task 1's client config/keyring and `validate_rbd_state.py device POOL IMAGE`.
- Produces: a playbook that creates `h0me-rbd-acceptance-cmp-01-<uuid>`, maps it, verifies 1 MiB read/write checksums, unmaps it, and deletes only that exact image.

- [ ] **Step 1: Add failing acceptance safety tests**

Assert the playbook: generates the UUID once; uses format 2 with only `layering`; resolves the device through the validator before any `dd`; writes only 1 MiB to the resolved device; compares source/readback checksums; has an `always` cleanup block; rediscovers mappings during cleanup; verifies zero matching mappings before `rbd rm`; and verifies final image absence. Assert no filesystem formatting, forced unmap, hard-coded `/dev/rbd0`, arbitrary image name, OpenStack operation, reboot, or shutdown.

- [ ] **Step 2: Run tests and verify RED**

Run:
```bash
python3 -m unittest discover -s ansible/roles/ceph_rbd_client/tests -p 'test_*.py'
ruby test/h0me_ceph_test.rb
```
Expected: acceptance playbook/action is absent.

- [ ] **Step 3: Implement acceptance and wrapper dispatch**

Use `block`/`always`; register image creation and mapping state, but rediscover actual mappings during cleanup rather than trusting a partially registered result. Refuse deletion until no matching mapping remains. Add `accept-rbd` to the wrapper's fixed actions and help.

- [ ] **Step 4: Run all offline checks**

Run:
```bash
python3 -m unittest discover -s ansible/roles/ceph_rbd_client/tests -p 'test_*.py'
ruby test/h0me_ceph_test.rb
cd ansible && ansible-playbook playbooks/ceph-rbd-client.yml --syntax-check && ansible-playbook playbooks/ceph-rbd-acceptance.yml --syntax-check && ansible-lint playbooks/ceph-rbd-client.yml playbooks/ceph-rbd-acceptance.yml
```
Expected: all pass without contacting hosts.

- [ ] **Step 5: Commit**

```bash
git add ansible/playbooks/ceph-rbd-acceptance.yml ansible/roles/ceph_rbd_client/tests/test_client.py ansible/h0me-ceph test/h0me_ceph_test.rb
git commit -m "feat: add guarded RBD acceptance testing"
```

### Task 4: Live apply, idempotence, and acceptance

**Files:**
- No planned source changes; any fix follows a new failing regression test.

**Interfaces:**
- Consumes: all reviewed commands from Tasks 1–3.
- Produces: live evidence for client access, exact capabilities, disposable I/O/cleanup, and unchanged cluster/OpenStack health.

- [ ] **Step 1: Run read-only setup check**

Run: `cd ansible && ./h0me-ceph check-rbd`
Expected: no mutation, only cmp-01 selected, and existing cluster/network preconditions pass.

- [ ] **Step 2: Apply and repeat setup**

Run:
```bash
cd ansible
./h0me-ceph apply-rbd-client
./h0me-ceph apply-rbd-client
./h0me-ceph check-rbd
```
Expected: first run configures only declared client resources; second run has zero unexpected changes and preserves the CephX key; final check passes.

- [ ] **Step 3: Run explicit disposable acceptance**

Run: `cd ansible && ./h0me-ceph accept-rbd`
Expected: checksum-verified I/O succeeds; the unique mapping and image are absent afterward.

- [ ] **Step 4: Verify unchanged boundaries**

Run existing read-only Ceph status/pool checks, `H0ME_OPENSTACK_TARGET=cmp-01 ./h0me-openstack check`, and `./h0me-openstack vm-check`.
Expected: healthy cluster with unchanged pool policy and running VM/controller/compute state; no RBD acceptance image remains.

### Task 5: Documentation and release-consistent PR

**Files:**
- Modify: `docs/ceph-cluster.md`
- Modify: `docs/current-state.md`
- Modify: `docs/openstack-compute.md`
- Modify: `docs/implementation-epics.md`
- Modify: `README.md`
- Modify: `AGENTS.md` only if command/source-of-truth guidance changes
- Create: `test/ceph_rbd_client_docs_test.rb`

**Interfaces:**
- Consumes: actual Task 4 evidence, not inferred readiness.
- Produces: operator commands and accurate RBD-ready/OpenStack-not-integrated documentation.

- [ ] **Step 1: Add failing documentation tests**

Require client setup/check/acceptance commands, exact CephX/pool scope, root-only keyring wording, disposable cleanup, unchanged OpenStack local-storage state, and remaining #98/#99 and backup limitations. Forbid claims of Ceph-backed VMs, live migration, or proven host-failure tolerance.

- [ ] **Step 2: Run documentation tests and verify RED**

Run: `ruby test/ceph_rbd_client_docs_test.rb`
Expected: current documentation lacks the new workflow.

- [ ] **Step 3: Update documentation from live evidence**

Document commands, architecture, results, security boundaries, and why MDS/CephFS is unnecessary. Keep Glance/Cinder/Nova integration separate and update current-state/epic links without closing #96 until the PR merges.

- [ ] **Step 4: Run the complete relevant suite**

Run all Python/Ruby Ceph and wrapper tests, Ansible syntax/lint for both new playbooks, documentation/release validators, `git diff --check`, and a secret scan of the diff.
Expected: everything passes and no key material or private output is present.

- [ ] **Step 5: Commit, open PR, and request whole-branch review**

```bash
git add docs README.md AGENTS.md test/ceph_rbd_client_docs_test.rb
git commit -m "docs: describe validated Ceph RBD client access"
git push -u origin feat/ceph-rbd-client
gh pr create --fill
```

Link PR to #96, keep #96 In Progress until merge, and merge only with operator approval.
