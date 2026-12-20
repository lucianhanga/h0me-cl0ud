# First-VM Assessment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a repeatable read-only assessment for `cmp-01` and record the reviewed first-VM network/storage design without changing any host or switch.

**Architecture:** A focused Ansible playbook validates current compute capacity, KVM, time, local disk, runtime state, and reviewed network addresses. Static role tests prohibit mutation, while the design and operator guide carry the assessed evidence and later-ticket interfaces.

**Tech Stack:** Ansible, Python unittest, YAML, Markdown, Ruby documentation validators.

**Spec:** `docs/superpowers/specs/2026-12-20-first-vm-design.md`

## Global Constraints

- Target only `compute:&current`; never contact planned hosts.
- Ticket #157 is read-only: no packages, Docker, Netplan, OVS, RouterOS, NAT/firewall, Ceph, image, network, or VM changes.
- Require Ubuntu 24.04, at least four CPUs, 8 GiB RAM, 80 GiB free root space, synchronized time, and `/dev/kvm`.
- Validate all `compute_vlans` addresses and preserve the Wi-Fi default route.
- Do not record MAC addresses, disk serials, credentials, or other sensitive hardware identifiers.
- Later work uses local ephemeral storage; no HA, Ceph, live-migration, or production-readiness claim.

## Review Focus

- An assessment playbook that silently mutates the compute host.
- Missing KVM support producing an unusable compute deployment later.
- Incorrect role-VLAN or default-route evidence causing network loss.
- Sensitive hardware identifiers in committed assessment output.
- Documentation implying that later NAT, compute, image, or VM work is already complete.

---

### Task 1: Read-only compute assessment

**Files:**
- Create: `ansible/playbooks/openstack-compute-assessment.yml`
- Create: `ansible/roles/openstack_compute_assessment/tasks/main.yml`
- Create: `ansible/roles/openstack_compute_assessment/tests/test_assessment.py`

**Interfaces:**
- Consumes: `compute_vlans`, `compute_interface`, and `host_wifi_interface` from current compute inventory.
- Produces: `ansible-playbook playbooks/openstack-compute-assessment.yml --limit cmp-01`, with zero changes and validated capacity/KVM/network evidence.

- [ ] Write failing tests for current-compute targeting, capacity/KVM/time/network assertions, runtime evidence, and prohibition of every mutation class.
- [ ] Run the focused Python test and expect missing-playbook failure.
- [ ] Implement facts and read-only commands/assertions; record Docker/Podman presence without changing it.
- [ ] Run focused tests, syntax, and production lint; expect PASS.
- [ ] Run the assessment against `cmp-01` twice and require `changed=0` both times.
- [ ] Commit `feat: add read-only OpenStack compute assessment`.

### Task 2: Design and operator documentation

**Files:**
- Create: `docs/openstack-compute.md`
- Create: `docs/superpowers/specs/2026-12-20-first-vm-design.md`
- Create: `docs/superpowers/plans/2026-12-20-first-vm-assessment.md`
- Modify: `README.md`
- Modify: `docs/implementation-epics.md`
- Modify: `AGENTS.md`

**Interfaces:**
- Consumes: Task 1 command and live evidence.
- Produces: reviewed design boundaries and commands consumed by #158–#160.

- [ ] Document the epic/tickets, assessed values, local-storage and veth/NAT choices, later-ticket dependencies, safety, and explicit non-claims.
- [ ] Run all relevant Ruby/Python checks, documentation/release validation, `git diff --check`, and secret/artifact review.
- [ ] Review the complete diff and live evidence; fix Critical/Important findings with regression tests.
- [ ] Commit `docs: record the first-VM assessment and design`.
- [ ] Open a non-merged PR linked to #157 and epic #156.
