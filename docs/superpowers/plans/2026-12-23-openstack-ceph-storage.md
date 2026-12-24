# OpenStack–Ceph Storage Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy Ceph-backed Glance images, Cinder volumes, and Nova ephemeral disks without disrupting the existing image or VM.

**Architecture:** Extend the existing RouterOS/Netplan and Ceph pool workflows, then reconcile service-specific CephX identities and protected custom configuration. Build only Ceph-facing Kolla images with Tentacle clients, enable the three RBD backends with backward-compatible Glance file storage, and validate through separate disposable resources.

**Tech Stack:** Ansible, Kolla-Ansible 21.3.0/OpenStack 2025.2, Ceph Tentacle 20.2.5, Python 3, Ruby/Minitest, Docker.

**Spec:** `docs/superpowers/specs/2026-12-23-openstack-ceph-storage-design.md`

## Global Constraints

- Every mutation and apply step uses Ansible; direct access is read-only diagnostics only.
- Target only `mgmt-01`, `cmp-01`, `ceph-01`, and `sw-01`; never contact planned hosts.
- Preserve existing RGW resources, pool policies, tenant/external networks, the existing Glance image, and `h0me-test-01`.
- Use `aes256k`, exact pool-scoped capabilities, `20.2.5-1noble` clients, and the `2025.2-h0me-ceph-20.2.5` Glance/Cinder/Nova-compute/Nova-libvirt image tags without retagging other Nova services.
- Keep credentials outside Git and use `no_log` for secret-bearing tasks.
- No global cipher change, Cinder backup, live migration, HA, backup, or failure-tolerance claim.
- Acceptance uses only exact disposable names and cleans them up before backend changes or PR completion.

## Review Focus

- Stock image incompatibility: built containers must prove Tentacle clients before Kolla enablement; Task 4 tests and live checks cover it.
- Existing Glance image: file backend remains enabled while new uploads default to Ceph; Task 5 configuration and Task 6 acceptance cover it.
- Secret/auth drift: wrong or additional capabilities must reconcile without key rotation; Task 3 validator tests cover it.
- Cleanup failure: disposable VM/volume/image must not be confused with existing resources and must not survive; Task 6 exact-name/cleanup tests cover it.
- Rollback: retained non-disposable Ceph-backed resources must block backend disabling; Task 6 documents and tests the guard.

---

### Task 1: Management storage networking

**Files:**
- Modify: `ansible/inventory/host_vars/mgmt-01.yml`
- Modify: `ansible/inventory/group_vars/switches.yml`
- Modify: `ansible/roles/openstack_network_node/tasks/main.yml`
- Modify: `ansible/roles/openstack_network_node/templates/h0me-openstack-overlay.yaml.j2`
- Modify: `ansible/roles/openstack_network_node/tests/test_network_node.py`

**Interfaces:**
- Produces: tagged VLAN 30 on `ether2` and `enp2s0.30` at `192.168.30.11/24`, with VLAN 10/20 and Wi-Fi recovery preserved.

- [ ] **Step 1: Add failing network tests**

Require the mgmt storage variables, `ether2` in the VLAN 30 tagged list, the second Netplan VLAN, and readback assertions for both overlay and storage addresses. Preserve existing checks.

- [ ] **Step 2: Run tests and verify RED**

Run: `python3 -m unittest discover -s ansible/roles/openstack_network_node/tests -p 'test_*.py'`
Expected: storage network declarations are absent.

- [ ] **Step 3: Implement the reviewed network**

Add the host variables, switch declaration, Netplan VLAN, and exact readback assertions without changing routes or other VLANs.

- [ ] **Step 4: Validate and apply networking**

Run unit tests and syntax checks for `openstack-network-node.yml` and `switches.yml`, then apply `switches.yml --limit sw-01` and `openstack-network-node.yml --limit mgmt-01`.
Expected: idempotent VLAN 30 and preserved management/recovery paths.

- [ ] **Step 5: Commit**

`feat: add management storage-client networking`

### Task 2: Dedicated OpenStack pools

**Files:**
- Modify: `ansible/inventory/host_vars/ceph-01.yml`
- Modify: `ansible/roles/ceph/tests/test_cluster.py`

**Interfaces:**
- Produces: `h0me-openstack-images`, `h0me-openstack-volumes`, and `h0me-openstack-vms` using SSD, host failure domains, eight PGs, size 2/min-size 1, autoscaler off, and application `rbd`.

- [ ] **Step 1: Add failing pool-policy tests**

Require exactly the three new declarations after the existing RBD pools and before RGW pools, with no changes to existing declarations.

- [ ] **Step 2: Run tests and verify RED**

Run: `python3 -m unittest discover -s ansible/roles/ceph/tests -p 'test_cluster.py'`
Expected: new pool declarations are absent.

- [ ] **Step 3: Add the pool declarations**

Use the existing `ceph_pools` structure and exact reviewed policy; do not create a custom pool path.

- [ ] **Step 4: Validate and apply pools**

Run the Ceph unit tests and `ceph.yml` syntax check, then apply `ceph.yml --limit ceph-01` twice.
Expected: `HEALTH_OK`, three new pools with exact policy, no changes on repeat.

- [ ] **Step 5: Commit**

`feat: add dedicated OpenStack RBD pools`

### Task 3: CephX identities and protected custom configuration

**Files:**
- Create: `ansible/roles/openstack_ceph/defaults/main.yml`
- Create: `ansible/roles/openstack_ceph/tasks/main.yml`
- Create: `ansible/roles/openstack_ceph/tasks/identities.yml`
- Create: `ansible/roles/openstack_ceph/files/validate_openstack_ceph.py`
- Create: `ansible/roles/openstack_ceph/tests/test_openstack_ceph.py`
- Modify: `ansible/playbooks/openstack.yml`
- Modify: `ansible/playbooks/openstack-compute.yml`

**Interfaces:**
- Produces: exact `client.glance`, `client.cinder`, and `client.nova` identities and mode-0600 custom config/keyrings under `~/private/h0me-cl0ud/openstack/config/`.
- Produces: `openstack_ceph` included before existing controller/compute deployment roles; identity tasks use tag `openstack_ceph_identities` and image tasks use tag `openstack_ceph_images`.

- [ ] **Step 1: Add failing auth/configuration tests**

Validate exact identity/capability combinations, reject wildcard/extra pools and wrong key types, require leading-tab stripping, mode `0600`, `no_log`, and role ordering before deployment.

- [ ] **Step 2: Run tests and verify RED**

Run: `python3 -m unittest discover -s ansible/roles/openstack_ceph/tests -p 'test_*.py'`
Expected: role and validator are absent.

- [ ] **Step 3: Implement reconciliation and custom config**

Read existing identities, create missing identities with `aes256k`, reconcile differing caps without rotation, validate final auth, and write normalized Ceph config and protected keyrings on localhost.

- [ ] **Step 4: Run unit and syntax checks**

Run role tests and syntax checks for both changed playbooks.
Expected: all pass and only current hosts are selected.

- [ ] **Step 5: Commit**

`feat: configure OpenStack Ceph identities and secrets`

### Task 4: Ceph-facing Kolla images

**Files:**
- Create: `openstack/images/ceph-client.Dockerfile`
- Create: `ansible/roles/openstack_ceph/tasks/images.yml`
- Modify: `ansible/roles/openstack_ceph/defaults/main.yml`
- Modify: `ansible/roles/openstack_ceph/tests/test_openstack_ceph.py`
- Modify: `openstack/globals.yml`

**Interfaces:**
- Consumes: the role from Task 3 and pinned official base-image digests.
- Produces: local `2025.2-h0me-ceph-20.2.5` images for Glance/Cinder on mgmt-01 and Nova compute/libvirt on cmp-01, plus image-specific tag settings.

- [ ] **Step 1: Add failing image-build tests**

Require exact base digests, package versions, service/user mapping (`nova-libvirt` stays root), checksum validation, no registry/global-tag change, and version checks inside built images.

- [ ] **Step 2: Run tests and verify RED**

Run: `python3 -m unittest discover -s ansible/roles/openstack_ceph/tests -p 'test_*.py'`
Expected: image definitions and build tasks are absent.

- [ ] **Step 3: Implement reproducible image builds**

Use one Dockerfile with `BASE_IMAGE` and `SERVICE_USER` args. Build only mapped host images with `--provenance=false`, compare IDs before/after for idempotence, and require `ceph --version` to report 20.2.5 inside every built image.

- [ ] **Step 4: Build and verify images**

Run tests/lint, then run both playbooks with `--tags openstack_ceph_images` on their reviewed hosts.
Expected: exact custom tags and Tentacle clients with no stock-client fallback.

- [ ] **Step 5: Commit**

`feat: build Tentacle clients for Ceph-facing Kolla images`

### Task 5: Kolla storage enablement and convergence

**Files:**
- Modify: `openstack/globals.yml`
- Modify: `ansible/roles/openstack_ceph/tests/test_openstack_ceph.py`
- Modify: `test/h0me_openstack_test.rb` only if wrapper actions change

**Interfaces:**
- Consumes: pools, custom config, and custom images from Tasks 2–4.
- Produces: RBD-backed Glance/Cinder/Nova with Glance file retention and Cinder backup disabled.

- [ ] **Step 1: Add failing Kolla configuration tests**

Require `glance_backend_file: "yes"` and all three RBD backends, `enable_cinder_backup: "no"`, exact pools, `ceph_nova_user: "nova"`, the Glance/Cinder tags, and only the `nova_compute_tag`/`nova_libvirt_tag` overrides.

- [ ] **Step 2: Run tests and verify RED**

Run the role configuration tests and wrapper tests.
Expected: backends and tags are not enabled.

- [ ] **Step 3: Enable and converge storage**

Apply `h0me-openstack apply mgmt-01` and `h0me-openstack apply cmp-01` after the previous stages. Verify controller/compute containers, Ceph health, existing VM health, and idempotent repeat convergence.

- [ ] **Step 4: Run live and offline checks**

Require healthy Glance/Cinder/Nova, exact CephX/capabilities, no unhealthy containers, no changes to original VM or network, and passing relevant test suites.

- [ ] **Step 5: Commit**

`feat: enable Ceph storage across OpenStack services`

### Task 6: Disposable acceptance, documentation, and PR

**Files:**
- Create: `ansible/playbooks/openstack-ceph-acceptance.yml`
- Create: `ansible/roles/openstack_ceph_acceptance/tasks/main.yml`
- Create: `ansible/roles/openstack_ceph_acceptance/tests/test_acceptance.py`
- Modify: `ansible/h0me-openstack`
- Modify: `test/h0me_openstack_test.rb`
- Modify: `docs/openstack-controller.md`, `docs/openstack-compute.md`, `docs/ceph-cluster.md`, `docs/current-state.md`, `docs/implementation-epics.md`, `README.md`, `AGENTS.md`

**Interfaces:**
- Produces: `h0me-openstack ceph-accept`, which validates and cleans up only `h0me-cirros-ceph-0.6.3`, `h0me-ceph-test-01`, and `h0me-ceph-volume-01`.

- [ ] **Step 1: Add failing acceptance tests**

Require existing-image readability, new Ceph image upload, RBD-backed VM, volume attach/detach/delete, exact pool evidence, and ordered cleanup. Require retained non-disposable resources to block backend-disabling rollback. Forbid original VM/network mutations.

- [ ] **Step 2: Run tests and verify RED**

Run acceptance and wrapper tests.
Expected: no acceptance workflow exists.

- [ ] **Step 3: Implement acceptance and cleanup**

Use Ansible-only OpenStack operations and exact-name guards. Delete only the disposable VM, volume, and image and verify final absence; keep normal convergence non-destructive.

- [ ] **Step 4: Run live acceptance and complete documentation**

Run `h0me-openstack ceph-accept`, then update documentation from observed results. Add CI/static validation and run all relevant tests, docs/release validators, lint, and secret scanning.

- [ ] **Step 5: Commit, review, and open PR**

Commit changes, request a fresh whole-branch review, fix Critical/Important findings with regression tests, then open PR linked to #170/#171 and epic #169. Merge only with operator approval.
