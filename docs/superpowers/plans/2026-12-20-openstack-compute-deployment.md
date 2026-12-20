# OpenStack Compute Deployment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy and validate Nova compute/KVM/libvirt/OVN on `cmp-01` through a focused repeatable workflow while preserving the controller and recovery networking.

**Architecture:** Extend the reviewed RouterOS VLAN 20 membership and configure the controller overlay endpoint through a guarded Netplan role. Generalize `h0me-openstack` by current host role, then use a serial compute playbook to orchestrate pinned Kolla stages and real Nova/Neutron/Placement checks.

**Tech Stack:** Ansible, Kolla-Ansible 21.3.0, OpenStack 2025.2, Ruby/Minitest, Python unittest, Netplan, RouterOS.

**Spec:** `docs/superpowers/specs/2026-12-20-first-vm-design.md`

## Global Constraints

- Target only current reviewed `cmp-01`, its required `mgmt-01` overlay dependency, and `sw-01` VLAN membership; never contact planned hosts.
- Use `enp1s0.10` API, `enp1s0.20` tunnel, `enp1s0.50` migration on compute; use `enp2s0.20` tunnel on the controller.
- Re-enable `enable_nova_libvirt_container` deliberately; local ephemeral storage only.
- Preserve management VLAN 10, Wi-Fi default routes, controller services, monitoring, backups, and NUT.
- No physical/Wi-Fi OVS attachment, external NAT, image, tenant network, VM, Ceph integration, live migration, or HA claim.
- Protect credentials and suppress Kolla output in Ansible because upstream output can contain generated secrets.

## Review Focus

- Loss of management/Wi-Fi during overlay configuration.
- Partial RouterOS membership blocking the controller/compute Geneve path.
- A management-only wrapper silently rejecting or mis-checking compute.
- A green container check without enabled/up Nova compute and Placement registration.
- Existing controller checks rejecting the newly reviewed compute enrollment.

---

### Task 1: Controller overlay and switch membership

**Files:**
- Create: `ansible/playbooks/openstack-network-node.yml`
- Create: `ansible/roles/openstack_network_node/{tasks,handlers,templates,tests}/`
- Modify: `ansible/inventory/host_vars/mgmt-01.yml`
- Modify: `ansible/inventory/group_vars/switches.yml`
- Modify: `ansible/roles/routeros_switch/tests/test_vlan_config.py`

**Interfaces:**
- Consumes: reviewed `openstack_overlay_*` variables and existing safe networkd/RouterOS patterns.
- Produces: `enp2s0.20` at `192.168.20.11/24`, RouterOS VLAN 20 tagged on `ether2`, and verified controller/compute VLAN 20 reachability.

- [ ] Add failing tests for the overlay address, safe Netplan/networkd-only changes, exact RouterOS membership, and preserved routes.
- [ ] Implement the role and inventory changes.
- [ ] Run focused tests, syntax, and production lint.
- [ ] Preview and apply the existing switch playbook through its validated API-SSL path, then require convergence.
- [ ] Apply the network-node playbook twice, require zero second-run changes, and verify VLAN 20 plus management/Wi-Fi routes.
- [ ] Commit `feat: connect the OpenStack controller overlay`.

### Task 2: Compute workflow and live deployment

**Files:**
- Create: `ansible/playbooks/openstack-compute.yml`
- Create: `ansible/roles/openstack_compute/{defaults,tasks,tests}/`
- Create: `script/openstack-compute-check.rb`
- Create: `test/openstack_compute_check_test.rb`
- Modify: `ansible/h0me-openstack`
- Modify: `script/openstack-controller-check.rb`
- Modify: `openstack/globals.yml`
- Modify: `openstack/inventory/controller`
- Modify: wrapper/controller tests

**Interfaces:**
- Consumes: Task 1 overlay and the existing isolated Kolla toolchain/private credentials.
- Produces: `h0me-openstack apply cmp-01`, compute-specific checks, and enabled/up `nova-compute` with Neutron/Placement registration.

- [ ] Add failing tests for role-based target/playbook dispatch, exact Kolla interfaces, libvirt enablement, ordered stages, and compute API assertions.
- [ ] Implement the wrapper, role, inventory, globals, and checker; allow only reviewed current compute enrollment in the controller check.
- [ ] Run focused tests, syntax, and production lint.
- [ ] Run `h0me-openstack apply cmp-01`; read full errors and fix only demonstrated in-scope failures.
- [ ] Repeat convergence, preserve credentials, require healthy containers and enabled/up Nova compute with live OVN and Placement registration.
- [ ] Run controller and host audits; require no compute images/VMs and no external networking changes.
- [ ] Commit `feat: deploy OpenStack compute on cmp-01`.

### Task 3: Documentation and delivery

**Files:**
- Modify: `docs/openstack-compute.md`
- Modify: `docs/openstack-controller.md`
- Modify: `docs/implementation-epics.md`
- Modify: `ansible/README.md`
- Modify: `AGENTS.md`

- [ ] Record exact operations, deployed services, validation, convergence, and remaining #159/#160 boundaries.
- [ ] Run full repository validation and secret/artifact review.
- [ ] Review the complete branch and live evidence.
- [ ] Commit `docs: record the OpenStack compute deployment`.
- [ ] Open a non-merged PR linked to #158 and epic #156.
