# OpenStack Controller Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy and validate one persistent Kolla-Ansible OpenStack 2025.2 controller on `mgmt-01` without configuring compute, Ceph integration, or HA.

**Architecture:** A guarded Ruby wrapper owns the isolated Kolla toolchain and private configuration lifecycle. Non-secret inventory and globals are versioned; private passwords and CLI credentials remain in the persistent archive. Existing Ansible prepares only a dummy Neutron interface and verifies capacity before Kolla bootstraps and deploys containers.

**Tech Stack:** Ruby, Python 3.12, Kolla-Ansible 21.3.0, ansible-core 2.19, Docker, OpenStack 2025.2, OVN, YAML, Minitest, Python unittest.

**Spec:** `docs/superpowers/specs/2026-12-20-openstack-controller-design.md`

## Global Constraints

- Pin `kolla-ansible==21.3.0` and `openstack_release: "2025.2"`; never track master.
- Target only current `mgmt-01`; leave `cmp-01`, all Ceph hosts, and planned hosts unchanged.
- Keep existing monitoring, backup, and NUT services outside Kolla.
- Declare `cmp-01` only as the future compute inventory member, but limit all Kolla host actions to `mgmt-01` and never configure compute; do not run `init-runonce`.
- Never attach physical `enp2s0` or Wi-Fi to OVS; use only dummy `kolla-external` for the initial external bridge.
- Store private configuration under `~/private/h0me-cl0ud/openstack/` with directory mode 0700 and secret files mode 0600.
- Never print or commit passwords, cloud credentials, or generated secret-bearing configuration.
- No HA, floating VIP, tenant/provider network, VM, RBD client, or Ceph integration claim.

## Review Focus

- Accidental local deployment on the laptop: tests assert remote `mgmt-01` SSH inventory, a future-only compute declaration, and explicit Kolla host limits.
- Loss of management networking: tests prohibit physical/Wi-Fi external interfaces and require the unnumbered dummy.
- Secret disclosure or rotation: wrapper tests cover private paths, modes, non-replacement, and no secret output.
- Unsupported local Python/Ansible: setup tests require Python 3.12 and the pinned Kolla package.
- A green check without real services: live acceptance requires Keystone, catalog, Nova, Neutron, Glance, Placement, Horizon, and container evidence.

---

### Task 1: Toolchain, configuration, and guarded wrapper

**Files:**
- Create: `openstack/requirements.txt`
- Create: `openstack/globals.yml`
- Create: `openstack/inventory/controller`
- Create: `ansible/h0me-openstack`
- Create: `test/h0me_openstack_test.rb`
- Modify: `.gitignore`

**Interfaces:**
- Produces: `h0me-openstack setup|prepare|bootstrap|prechecks|deploy|post-deploy|check|tunnel`.
- Private paths: `OPENSTACK_ROOT=~/private/h0me-cl0ud/openstack`, with `globals.yml`, `passwords.yml`, `clouds.yaml`, and four `*-openrc*.sh` credential files.
- Public inventory: `openstack/inventory/controller` uses remote `cloudadmin@192.168.1.208`; `[compute]` declares `cmp-01` only for Kolla's required future-compute prechecks while host actions remain limited to `mgmt-01`.

- [ ] Write wrapper tests using fake executables to assert action command lines, pinned setup, private paths/modes, inventory contents, no secret output, and rejection of unknown actions.
- [ ] Run `ruby test/h0me_openstack_test.rb`; expect missing-wrapper/configuration failures.
- [ ] Implement setup with Python 3.12 `uv` venv, `uv pip install -r openstack/requirements.txt`, Kolla dependency installation, non-replacing password generation, and exact private permissions.
- [ ] Implement action dispatch for prepare, Kolla bootstrap/prechecks/deploy/post-deploy/check, and loopback-only Horizon forwarding.
- [ ] Add globals pinned to 2025.2, Ubuntu, OVN, no HAProxy/ProxySQL/keepalived/Heat/Cinder/Kolla monitoring or controller-stage Nova libvirt, `enp2s0.10`, `kolla-external`, and `192.168.10.11`.
- [ ] Rerun wrapper tests and `ruby -c ansible/h0me-openstack`; expect PASS.
- [ ] Commit `feat: add guarded OpenStack controller tooling`.

### Task 2: Read-only assessment and safe host preparation

**Files:**
- Create: `ansible/playbooks/openstack-prerequisites.yml`
- Create: `ansible/roles/openstack_prerequisites/tasks/main.yml`
- Create: `ansible/roles/openstack_prerequisites/tests/test_prerequisites.py`
- Modify: `AGENTS.md`

**Interfaces:**
- Consumes: wrapper `prepare` action from Task 1.
- Produces: active, unnumbered dummy `kolla-external`; asserted Ubuntu 24.04, >=4 CPUs, >=8 GiB RAM, >=40 GiB root free space, synchronized time, `enp2s0.10`, and unchanged Wi-Fi default route.

- [ ] Write tests asserting current-management-only targeting, resource/network checks, dummy-only interface creation, idempotent conditions, and absence of Docker/Ceph/compute/Netplan/firewall changes.
- [ ] Run the focused Python test; expect missing-playbook failure.
- [ ] Implement facts/read-only checks first, then conditional `ip link add dev kolla-external type dummy` and `ip link set dev kolla-external up` only when needed.
- [ ] Run focused tests, syntax, and production lint; expect PASS.
- [ ] Run the wrapper `prepare` against `mgmt-01`, then repeat and require zero changes.
- [ ] Commit `feat: prepare mgmt-01 for OpenStack control services`.

### Task 3: Controller deployment and health validation

**Files:**
- Modify: `ansible/h0me-openstack`
- Modify: `test/h0me_openstack_test.rb`
- Create: `script/openstack-controller-check.rb`
- Create: `test/openstack_controller_check_test.rb`

**Interfaces:**
- Consumes: setup/prepare/bootstrap/prechecks/deploy/post-deploy from Tasks 1–2.
- Produces: read-only container and API validation using private `clouds.yaml`, plus loopback Horizon forwarding.

- [ ] Add failing tests for ordered Kolla actions, non-replacing post-deploy credentials, no arbitrary shell/API action, and health-check command arguments.
- [ ] Implement minimal wrapper/checker behavior without logging credential values.
- [ ] Run Ruby tests; expect PASS.
- [ ] Execute setup, bootstrap, prechecks, deploy, and post-deploy in order. Read full errors and fix only demonstrated in-scope failures.
- [ ] Verify running containers, successful Keystone token/catalog, Nova control services, Neutron/OVN agents, Glance, Placement, and Horizon HTTP. Require zero failed/unhealthy controller containers and no compute enrollment.
- [ ] Repeat deployment/validation and require no credential rotation or unexplained configuration changes.
- [ ] Commit `feat: deploy and validate the OpenStack controller`.

### Task 4: Ceph-style management-node deployment workflow

**Files:**
- Create: `ansible/playbooks/openstack.yml`
- Create: `ansible/roles/openstack_controller/tasks/main.yml`
- Create: `ansible/roles/openstack_controller/defaults/main.yml`
- Create: `ansible/roles/openstack_controller/tests/test_controller.py`
- Modify: `ansible/playbooks/openstack-prerequisites.yml`
- Modify: `ansible/roles/openstack_prerequisites/tasks/main.yml`
- Modify: `ansible/roles/openstack_prerequisites/tests/test_prerequisites.py`
- Modify: `ansible/h0me-openstack`
- Modify: `script/openstack-controller-check.rb`
- Modify: `test/h0me_openstack_test.rb`
- Modify: `test/openstack_controller_check_test.rb`

**Interfaces:**
- Consumes: wrapper actions from Tasks 1–3 and reviewed `wired_management_*`/`host_wifi_interface` host variables.
- Produces: `ansible-playbook playbooks/openstack.yml --limit HOST` and `h0me-openstack apply HOST`, both performing the complete serial workflow for one reviewed current management host.

- [ ] Write failing tests for current-management targeting, serial execution, ordered Kolla stages, per-host limits, protected credentials, management-only listener hardening, and final health checks.
- [ ] Implement `openstack.yml` and the role by orchestrating Kolla rather than duplicating its service installation.
- [ ] Add `h0me-openstack apply HOST` and per-host target validation; never contact planned hosts.
- [ ] Generalize prerequisite addressing from reviewed host variables without changing physical networking.
- [ ] Run focused tests, syntax, and production lint; expect PASS.
- [ ] Run the full `apply mgmt-01` workflow and require successful validation with no credential rotation.
- [ ] Commit `feat: add repeatable OpenStack management-node deployment`.

### Task 5: Documentation, release evidence, and delivery

**Files:**
- Create: `docs/openstack-controller.md`
- Modify: `README.md`
- Modify: `docs/implementation-epics.md`
- Modify: `docs/cloud-architecture.md`
- Modify: `AGENTS.md`

- [ ] Document Kolla-Ansible, assessed capacity, exact versions, private paths, commands, validated services, HTTP/dummy-interface limitations, and excluded compute/Ceph/HA work.
- [ ] Run all repository Ruby/Python/shell checks, all role tests, every listed Ansible syntax check, production lint, documentation validation, release validation, `git diff --check`, and secret/artifact review.
- [ ] Review the complete diff and live evidence; fix Critical/Important findings with regression tests.
- [ ] Commit `docs: explain and record the OpenStack controller`.
- [ ] Open a non-merged PR linked to #148 with exact live and repository evidence.
