# First OpenStack VM Acceptance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Launch one persistent test VM on `cmp-01` and prove its lifecycle and network path end to end without shutting down a host.

**Architecture:** A focused management playbook invokes a credential-safe Ruby acceptance tool through the Kolla toolbox. Separate guarded actions distinguish idempotent VM creation/checks from explicit soft reboot and Nova compute container recovery.

**Tech Stack:** OpenStack Nova/Neutron/OVN, CirrOS, Ruby/Minitest, Ansible, SSH ProxyCommand, Docker.

**Spec:** `docs/superpowers/specs/2026-12-20-first-vm-design.md`

## Global Constraints

- Create only `h0me-test-01` from `h0me-cirros-0.6.3` / `h0me-small` on `h0me-tenant` and `cmp-01`.
- Use `h0me-admin` and `h0me-vm-access`; allocate one floating IP from `h0me-external` only when the VM port lacks one.
- Keep private keys and known-host state under `~/private/h0me-cl0ud/`; never print/commit secrets or automatically replace existing host keys.
- No host shutdown/reboot, server deletion, Ceph integration, live migration, HA, or production-readiness claim.
- Reboot/recovery actions are explicit and never part of routine `vm` convergence.

## Review Focus

- Duplicate servers or floating IPs during convergence.
- A green ACTIVE server without working console/DHCP/metadata/SSH/DNS/HTTPS.
- SSH host-key checking disabled or existing keys replaced.
- Reboot/recovery accidentally shutting down a host or deleting a VM.
- Recovery proving container restart but not VM accessibility afterward.

---

### Task 1: VM creation and acceptance actions

**Files:**
- Create: `ansible/playbooks/openstack-first-vm.yml`
- Create: `ansible/roles/openstack_first_vm/{tasks,tests}/`
- Create: `script/openstack-first-vm.rb`
- Create: `test/openstack_first_vm_test.rb`
- Modify: `ansible/h0me-openstack`
- Modify: `test/h0me_openstack_test.rb`

**Interfaces:**
- Consumes: #159 resources and protected VM identity.
- Produces: `h0me-openstack vm|vm-check|vm-reboot|vm-recover`, a persistent ACTIVE VM and one associated floating IP.

- [ ] Add failing tests for action dispatch, idempotent existing-server/FIP handling, no deletion/host shutdown, protected key state, and all acceptance assertions.
- [ ] Implement the playbook and Ruby actions with generic credential-safe errors.
- [ ] Run focused tests, syntax, and production lint.
- [ ] Run `vm`; verify ACTIVE on cmp-01, console boot, DHCP/default route, metadata identity, SSH key, DNS, and HTTPS.
- [ ] Repeat `vm` and `vm-check`; require no duplicate server/FIP or key changes.
- [ ] Run explicit soft reboot and Nova recovery; verify VM ACTIVE and SSH afterward, with controller/compute health green.
- [ ] Commit `feat: launch and validate the first OpenStack VM`.

### Task 2: Documentation and delivery

**Files:**
- Modify: `docs/openstack-compute.md`
- Modify: `docs/openstack-controller.md`
- Modify: `docs/implementation-epics.md`
- Modify: `ansible/README.md`
- Modify: `AGENTS.md`

- [ ] Document VM/FIP state, all test levels, exact operator actions, persistent cleanup boundary, and remaining limitations.
- [ ] Run repository validation and secret/artifact review; record unrelated inherited failures separately.
- [ ] Review the complete branch and live evidence.
- [ ] Commit `docs: record the first OpenStack VM acceptance`.
- [ ] Open a non-merged PR linked to #160 and epic #156.
