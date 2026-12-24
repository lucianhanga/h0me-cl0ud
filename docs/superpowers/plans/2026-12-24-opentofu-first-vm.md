# OpenTofu First-VM Provisioning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a safe OpenTofu example that provisions a new OpenStack VM and floating IP while preserving existing Ansible ownership and private state outside Git.

**Architecture:** A small HCL stack reads existing image/flavor/network/security resources and owns only `h0me-tofu-01` plus its floating-IP association. A Ruby wrapper provides idempotent setup, read-only initialization/planning/output, and explicitly approved apply/destroy actions using protected `clouds.yaml` and a private local backend.

**Tech Stack:** OpenTofu, OpenStack provider `~> 3.6.0`, Ruby/Minitest, Markdown, existing Ansible and validation tools.

**Spec:** `docs/superpowers/specs/2026-12-24-opentofu-first-vm-design.md`

## Global Constraints

- Only `h0me-tofu-01` and its floating-IP association are OpenTofu-owned; do not import or alter `h0me-test-01` or shared resources.
- Use the protected `clouds.yaml` through `OS_CLIENT_CONFIG_FILE` and `OS_CLOUD`; no secrets in HCL, `.env`, Git, command arguments, or output text.
- Keep state at `~/private/h0me-cl0ud/opentofu/first-vm/terraform.tfstate` and provider working data outside Git.
- Require `H0ME_TOFU_APPLY_APPROVED=h0me-tofu-01-approved` for apply and `H0ME_TOFU_DESTROY_APPROVED=h0me-tofu-01-approved` for destroy.
- Do not create, change, or delete cloud resources during local tests. Live apply requires separate explicit authorization.
- Preserve local ephemeral storage, one NAT path, and all existing availability limitations.

## Review Focus

- Applying by default or running setup could create a VM: test default/read-only behavior and exact approval failures.
- Shared resources could be modified accidentally: statically and dynamically verify only one compute instance/FIP/association is owned.
- State or credentials could leak into Git or logs: test private paths, no secret content, and ignored artifacts.
- Repeated runs could create duplicates or overwrite existing VM state: use one named instance, private backend, and idempotent plan checks.
- Documentation could suggest unsafe destroy or inconsistent ownership: verify commands and limitations before live acceptance.

---

### Task 1: Add the OpenTofu stack and guarded wrapper

**Files:**
- Create: `opentofu/first-vm/{main.tf,variables.tf,outputs.tf,terraform.tfvars.example}`
- Create: `script/opentofu-first-vm.rb`
- Create: `test/opentofu_first_vm_test.rb`
- Modify: `.gitignore`, `AGENTS.md`
- Generate: `opentofu/first-vm/.terraform.lock.hcl`
- Existing design and plan: `docs/superpowers/specs/2026-12-24-opentofu-first-vm-design.md`, `docs/superpowers/plans/2026-12-24-opentofu-first-vm.md`

**Interfaces:**
- Consumes: existing `clouds.yaml`, image `h0me-cirros-0.6.3`, flavor `h0me-small`, networks `h0me-tenant` and `h0me-external`, security group `h0me-vm-access`, and key pair `h0me-admin`.
- Produces: `ruby script/opentofu-first-vm.rb {setup|init|plan|apply|output|destroy}` and an HCL stack whose only owned instance is `h0me-tofu-01` with one floating-IP association.

- [ ] **Step 1: Write failing ownership and wrapper tests**

Create `test/opentofu_first_vm_test.rb`. Assert exact provider/version/backend declarations and data-resource names, exactly one instance/FIP/association, no hardcoded credentials or `h0me-test-01`, and no unsafe lifecycle/deletion defaults. With stubbed `tofu` and `brew`, verify setup is idempotent and non-creating, init/plan/output use the private backend, apply/destroy fail closed without their exact approval values, and no secrets appear in captured commands or output. Add the test command and `ruby -c script/opentofu-first-vm.rb` to `AGENTS.md`.

- [ ] **Step 2: Watch the new tests fail**

Run: `ruby test/opentofu_first_vm_test.rb`
Expected: FAIL because the wrapper and HCL stack do not exist.

- [ ] **Step 3: Implement the stack and wrapper**

Add the provider/data/resource configuration and outputs. Use `backend "local" {}` and let the wrapper supply the private path at initialization. Add setup that installs OpenTofu only if absent through the existing package manager, creates private directories with restrictive permissions, and never applies. Implement init/plan/output and approval-gated apply/destroy. Ignore provider working directories, state, plans, and `.env` files without ignoring the provider lock file.

- [ ] **Step 4: Run unit and real OpenTofu validation**

Run: `ruby test/opentofu_first_vm_test.rb && ruby -c script/opentofu-first-vm.rb && ruby script/opentofu-first-vm.rb setup && ruby script/opentofu-first-vm.rb init && (cd opentofu/first-vm && tofu fmt -check && tofu validate)`
Expected: all tests and validation pass; setup/init create no OpenStack resources, and the provider lock file is produced without network-dependent state changes.

- [ ] **Step 5: Commit the provisioning example**

```bash
git add opentofu/first-vm script/opentofu-first-vm.rb test/opentofu_first_vm_test.rb .gitignore AGENTS.md docs/superpowers/specs/2026-12-24-opentofu-first-vm-design.md docs/superpowers/plans/2026-12-24-opentofu-first-vm.md
git commit -m "feat: add guarded OpenTofu first VM"
```

### Task 2: Document the ownership model and validate the branch

**Files:**
- Create: `docs/openstack-opentofu.md`
- Modify: `README.md`, `docs/openstack-compute.md`, `AGENTS.md`

**Interfaces:**
- Consumes: Task 1 wrapper commands, private paths, and resource boundaries.
- Produces: operator-ready setup, plan/apply/output/destroy, state-sensitivity, and optional Ansible-over-SSH guidance.

- [ ] **Step 1: Write the operator guide**

Document the OpenTofu-provisioning versus Ansible-configuration split, existing shared-resource references, private backend/state sensitivity, exact approval variables, setup/init/plan/apply/output/destroy commands, and optional later SSH configuration. Link it from README and the compute guide without implying the VM exists before apply.

- [ ] **Step 2: Run complete local validation**

Run all commands listed in `AGENTS.md`, relevant OpenTofu validation, all playbook syntax checks, production `ansible-lint`, documentation validation, and `git diff --check`. Confirm no secret, state, plan, `.terraform/`, or `.env` content is staged.

- [ ] **Step 3: Commit documentation and validation**

```bash
git add docs/openstack-opentofu.md README.md docs/openstack-compute.md AGENTS.md
git commit -m "docs: explain OpenTofu VM provisioning"
```

### Task 3: Perform explicitly authorized live acceptance

**Files:**
- Modify: `docs/openstack-opentofu.md` only with verified acceptance evidence

**Interfaces:**
- Consumes: the reviewed wrapper and existing protected OpenStack credentials/network.
- Produces: one running `h0me-tofu-01`, verified output and connectivity, and documented limitations.

- [ ] **Step 1: Request live-apply authorization**

Stop and request permission to create `h0me-tofu-01` and one floating IP. Do not apply without that approval. Once authorized, run `H0ME_TOFU_APPLY_APPROVED=h0me-tofu-01-approved ruby script/opentofu-first-vm.rb apply`.

- [ ] **Step 2: Verify provisioning and idempotence**

Run `ruby script/opentofu-first-vm.rb output` and `ruby script/opentofu-first-vm.rb plan`. Require one ACTIVE VM, one associated floating IP, no duplicate resources, no planned changes, and preserved `h0me-test-01`/shared resources. Verify SSH key access, DHCP, DNS, and HTTPS through the existing reviewed external path without rebooting or deleting anything.

- [ ] **Step 3: Record evidence and commit**

Update `docs/openstack-opentofu.md` with the verified addresses, command outputs, state/privacy review, and unchanged limitations. Re-run focused validation and commit with `docs: validate OpenTofu first VM`.
