# cmp-01 Onboarding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Document and inventory the approved geographic topology, synchronize existing private host seeds, and prepare `cmp-01` for unattended installation and verification.

**Architecture:** Keep provisioning identity separate from topology metadata. Reuse the current autoinstall template and existing Ansible inventory, adding geographic region/zone variables without renaming hosts or introducing compute-specific provisioning.

**Tech Stack:** Markdown with Mermaid, YAML, Ruby standard-library YAML/JSON checks, existing Ruby autoinstall validators.

**Spec:** `docs/superpowers/specs/2026-11-27-cmp-01-onboarding-design.md`

## Global Constraints

- Current hosts use `region: de-muc-1` and `availability_zone: de-muc-1a`.
- Timișoara is documented as planned `ro-tsr-1`, initially `ro-tsr-1a`; no nonexistent hosts are inventoried.
- Hostnames remain `<role>-<ordinal>` and globally unique; availability zones remain documented as simulated until independent.
- `cmp-01` uses `192.168.1.202` and `h0me-cl0ud-cmp-01-001`; all host seeds retain `REPLACE_WITH_WIFI_INTERFACE` for runtime detection of exactly one wireless device.
- Private host files remain under Git-ignored `autoinstall/hosts/` with mode `0600`; never print or commit credentials or logs.
- Do not rebuild the installer or configure VLANs, OpenStack, or Ceph in this work.

## Review Focus

- Wireless device naming: runtime rendering must detect one device, remain idempotent after the Subiquity restart, and reject zero or multiple devices without changing the seed; Tasks 2 and 3 pin this.
- Existing-host synchronization: only the template-owned early-command block may change; Task 2 compares host identity and all other YAML values before and after.
- Inventory topology: every existing host needs the Munich metadata and address consistency; Task 1 pins all five entries.
- Future topology documentation: Timișoara must be marked planned and simulated zones must not be described as independent; Task 1 checks the exact terms.
- Secret handling: generation reuses existing values without displaying them and tracked diffs must contain no private host files; Tasks 2 and 3 verify this.

---

### Task 1: Document topology and update inventory

**Files:**
- Modify: `README.md`
- Modify: `docs/host-onboarding.md`
- Modify: `docs/lab-context.md`
- Modify: `docs/implementation-epics.md`
- Modify: `ansible/inventory/hosts.yml`

**Interfaces:**
- Consumes: approved names `de-muc-1`, `de-muc-1a`, `ro-tsr-1`, and `ro-tsr-1a`.
- Produces: inventory host keys `region` and `availability_zone` for all five current hosts; documentation describing the same convention.

- [ ] **Step 1: Run the topology check before editing**

Run a Ruby YAML assertion requiring `region == "de-muc-1"` and `availability_zone == "de-muc-1a"` for `mgmt-01`, `cmp-01`, `cmp-02`, `ceph-01`, and `ceph-02`.

Expected: FAIL because the keys do not exist.

- [ ] **Step 2: Add the convention, diagram, and inventory metadata**

Document hostname, region, and zone formats in `docs/host-onboarding.md`. Update `docs/lab-context.md` and `docs/implementation-epics.md` to identify Munich as current and Timișoara as planned, retaining the independence guardrail. Add a Mermaid graph to `README.md` showing the current Munich region/zone and planned Timișoara region/zone. Add the two topology keys beside every existing `ansible_host` without changing groups or addresses.

- [ ] **Step 3: Verify documentation and inventory**

Run the Step 1 assertion, parse all changed YAML with Ruby, verify inventory addresses against `autoinstall/address-ledger.yml`, and check that the README contains a Mermaid block with all four region/zone identifiers.

Expected: all checks PASS; `git diff --check` exits 0.

### Task 2: Synchronize existing hosts and generate cmp-01 privately

**Files:**
- Modify ignored: `autoinstall/hosts/mgmt-01/user-data`
- Modify ignored: `autoinstall/hosts/ceph-01/user-data`
- Create ignored: `autoinstall/hosts/cmp-01/user-data`
- Create ignored: `autoinstall/hosts/cmp-01/meta-data`

**Interfaces:**
- Consumes: `autoinstall/user-data`, `autoinstall/meta-data`, and secret values already present in `autoinstall/hosts/mgmt-01/`.
- Produces: existing host files with the current template early commands and a `cmp-01` working copy with only the Wi-Fi interface unresolved.

- [ ] **Step 1: Capture the pre-change comparison**

Compare each existing host's parsed YAML with the template-owned early-command block and snapshot each host's parsed values outside `autoinstall.early-commands` in memory. Check `cmp-01` for unresolved placeholders before generation.

Expected: `mgmt-01` early commands differ from the current template; `cmp-01` does not exist.

- [ ] **Step 2: Synchronize and generate without exposing secrets**

Replace only the text from `  early-commands:` through the next top-level `  storage:` section in the two existing host files with the template's corresponding block. Create mode-`0600` `cmp-01` copies from the templates. Substitute the fixed hostname, address, and instance ID; reuse the parsed recovery-password hash, first authorized key, Wi-Fi SSID, and Wi-Fi password from `mgmt-01`, using JSON-compatible double-quote escaping for SSID/password. Do not substitute `REPLACE_WITH_WIFI_INTERFACE` and do not modify `autoinstall/address-ledger.yml` yet.

- [ ] **Step 3: Verify synchronization and the intentional interface placeholder**

Run `autoinstall/validate.rb` for `mgmt-01` and `ceph-01`; compare their non-early-command YAML values with the snapshots and confirm template early-command equality. Confirm `cmp-01` has mode `0600`, fixed identity values, and no unresolved placeholder other than the intentional `REPLACE_WITH_WIFI_INTERFACE`. Confirm `git status` lists no private host files.

Expected: all three host validators accept the generic seeds.

### Task 3: Complete and install cmp-01 with runtime device detection

**Files:**
- Modify: `autoinstall/user-data`, `autoinstall/validate.rb`, and `autoinstall/verify-host.rb`
- Modify: `autoinstall/address-ledger.yml` to remove obsolete interface fields
- Modify ignored: `autoinstall/hosts/cmp-01/user-data`
- Modify external seed when ready: `/Volumes/CIDATA/user-data` and `/Volumes/CIDATA/meta-data`

**Interfaces:**
- Consumes: the Task 2 private seed and exactly one wireless device discovered through `/sys/class/net`.
- Produces: generic host seeds, runtime rendering before Netplan, SSH-side device discovery, and a fully validated `cmp-01` installation.

- [x] **Step 1: Implement and validate runtime device detection**

Add an idempotent early command that renders the detected device into `/autoinstall.yaml` before the placeholder guard. Allow only the intentional Wi-Fi placeholder in validation, require detector/guard ordering, remove interface fields from the ledger, and detect the device over SSH in `verify-host.rb`. Add a guarded Subiquity `mirror.py` compatibility patch that polls `has_network` up to 100 times at 0.1-second intervals before mirror selection. Test `wlp2s0` rendering, a repeated run, zero devices, multiple devices, immediate/delayed network observation, and the bounded offline path; run all three host validators and the Task 1 inventory/address consistency check.

Expected: `Valid cmp-01: user-data and meta-data match the address ledger (192.168.1.202/24).` All detection and network-wait cases behave as specified.

- [ ] **Step 2: Prepare CIDATA and perform the physical installation**

Copy both validated files to the `CIDATA` root, run `cmp` for both, confirm `#cloud-config` and no unresolved placeholders other than the intentional Wi-Fi device placeholder, then synchronize before removal. Boot `cmp-01` from the existing unattended installer with the seed attached; preserve any timestamped failure logs for diagnosis.

Expected: installation completes and reboots from the internal disk. This physical step requires the user if the host is not remotely controllable.

- [ ] **Step 3: Verify the installed host**

Run: `autoinstall/verify-host.rb cmp-01 --reset-host-key`

Expected: `All host verification checks passed for cmp-01 (192.168.1.202).` Confirm inventory monitoring connectivity separately when Ansible and the monitoring service are available.

- [ ] **Step 4: Review and deliver the tracked changes**

Run all Task 1 and existing-host checks, `git diff --check`, and Ruby syntax checks for `autoinstall/validate.rb` and `autoinstall/verify-host.rb`. Confirm no private files or logs are tracked. Commit the reviewed documentation, plan, inventory, and ledger changes on `feat/cmp-01-onboarding`, push, and open a PR with `Closes #20` only after the acceptance criteria are satisfied.
