# OpenStack VM Resources Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Provision and verify the image, flavor, tenant/external networking, scoped NAT, security group, and SSH key pair needed for the first VM without launching a server.

**Architecture:** A persistent management-host service replaces the dummy external interface with a veth pair and scoped forwarding/NAT. A focused playbook then downloads a checksum-pinned CirrOS image and invokes a credential-safe Ruby provisioner through Kolla's toolbox, with all resources reconciled idempotently.

**Tech Stack:** Ansible, systemd, veth, iptables, OpenStack CLI, Ruby/Minitest, Python unittest, CirrOS 0.6.3.

**Spec:** `docs/superpowers/specs/2026-12-20-first-vm-design.md`

## Global Constraints

- Target only `mgmt-01` locally and through SSH; do not contact planned hosts or launch a VM.
- Pin `cirros-0.6.3-x86_64-disk.img` SHA256 `7d6355852aeb6dbcd191bcda7cd74f1536cfe5cbf8a10495a7283a8396e4b75b`.
- External `192.168.100.0/28`: host `192.168.100.1`, router gateway `.2`, floating pool `.10`–`.14`; tenant `192.168.200.0/24`.
- NAT/forward only between `kolla-nat` and existing Wi-Fi; never attach Wi-Fi/physical management/trunk to OVS.
- Keep the private SSH key under `~/private/h0me-cl0ud/` mode 0600; never print/commit it or OpenStack credentials.
- No server, floating-IP assignment, Ceph integration, live migration, HA, or production-readiness claim.

## Review Focus

- NAT rules accidentally exposing management or forwarding unrelated traffic.
- Dummy replacement losing `br-ex` membership or persistence after reboot.
- Image corruption or unverified uploads.
- Reconciliation rotating credentials/private keys or duplicating resources.
- A resource check that hides missing router/security/keypair state or creates a server.

---

### Task 1: Persistent external veth and scoped NAT

**Files:**
- Create: `ansible/roles/openstack_vm_network/{defaults,tasks,handlers,files,templates,tests}/`
- Create: `ansible/playbooks/openstack-vm-resources.yml`

**Interfaces:**
- Consumes: reviewed Wi-Fi interface and external subnet variables on `mgmt-01`.
- Produces: persistent `kolla-external` veth in `br-ex`, `kolla-nat=192.168.100.1/28`, IPv4 forwarding, and scoped NAT/forward chains.

- [ ] Write failing tests for exact veth/address/OVS state, bounded NAT rules, persistence, and prohibited management/Wi-Fi OVS attachment.
- [ ] Implement the systemd/script/sysctl role and focused playbook.
- [ ] Run focused tests, shell syntax, Ansible syntax, and production lint.
- [ ] Apply twice; verify veth/OVS/address/routes/rules, outbound NAT, and zero second-run changes.
- [ ] Commit `feat: add the OpenStack VM external network`.

### Task 2: Image and VM resource reconciliation

**Files:**
- Create: `ansible/roles/openstack_vm_resources/{defaults,tasks,tests}/`
- Create: `script/openstack-vm-resources.rb`
- Create: `test/openstack_vm_resources_test.rb`
- Modify: `ansible/h0me-openstack`
- Modify: `test/h0me_openstack_test.rb`

**Interfaces:**
- Consumes: Task 1 external path, Kolla toolbox credentials, and protected local SSH identity.
- Produces: `./h0me-openstack resources`, verified image/flavor/networks/router/security group/keypair, and no server.

- [ ] Add failing tests for resource action dispatch, checksum/resource definitions, existing-resource reconciliation, private-key preservation, and no server/floating-IP creation.
- [ ] Implement image download/upload and the Ruby provisioner with generic credential-safe errors.
- [ ] Run focused tests, syntax, and production lint.
- [ ] Run resources twice; require active image, exact resource state, unchanged private key/credentials, and zero duplicate/create operations on rerun.
- [ ] Verify management/controller/compute health and no server exists.
- [ ] Commit `feat: provision the first OpenStack VM resources`.

### Task 3: Documentation and delivery

**Files:**
- Modify: `docs/openstack-compute.md`
- Modify: `docs/openstack-controller.md`
- Modify: `docs/implementation-epics.md`
- Modify: `ansible/README.md`
- Modify: `AGENTS.md`

- [ ] Document resource names/addresses, official image source/checksum, NAT security, private-key path, commands, evidence, and #160 boundary.
- [ ] Run full repository validation and secret/artifact review.
- [ ] Review the complete branch and live evidence.
- [ ] Commit `docs: record the OpenStack VM resources`.
- [ ] Open a non-merged PR linked to #159 and epic #156.
