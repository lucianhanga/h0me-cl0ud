# Current Cloud State and Storage Visualization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a verified, plain-language overview of current cloud state, storage options and replication, an accessible overview diagram, corrected README status, and clickable monitoring screenshot previews.

**Architecture:** Build a dated Markdown snapshot from read-only evidence and existing authoritative inventory/release/issue sources. Add one hand-authored SVG for the executive overview, reuse existing accurate visuals, and link small HTML screenshot previews to unchanged original PNGs. No automatic reporting or host changes.

**Tech Stack:** Markdown, HTML links/images, SVG, Ruby/Minitest, Python/unittest, existing documentation validators, headless Chrome, GitHub CLI read-only evidence.

**Spec:** `docs/superpowers/specs/2026-12-20-cloud-state-visualization-design.md`

## Global Constraints

- The overview is a dated snapshot, not live monitoring; link to Grafana for live data and inventory/release files for authoritative declarations.
- Contact only current hosts with read-only commands. Do not change host/switch configuration, credentials, or trust.
- No secrets, private keys, host fingerprints, MAC addresses, serial numbers, or sensitive hardware identifiers in documents or images.
- Do not add a scheduled collector, duplicate monitoring stack, or decorative diagrams.
- Preserve original PNG files; previews use linked HTML images with meaningful alt text and width 480–640 pixels.
- Keep historical specs unchanged except for normal current-document links. Do not claim untested recovery, production availability, independent regions, or SCS certification.
- Correct the storage and failover facts without duplicating volatile values unnecessarily.

## Review Focus

- **Stale snapshot mistaken for live health:** the overview must show verification date/scope and a live-Grafana link; Task 1 tests this boundary.
- **Storage availability confusion:** RBD pools without compute-client integration and absent CephFS must not appear ready; Task 1 pins this wording.
- **Capacity double-counting:** shared SSD/HDD pools and replication overhead must not be summed as independent space; Tasks 1 and 2 test prose and visual labels.
- **Inaccessible or misleading visuals:** SVG text/connectors need native light/dark browser inspection, and thumbnails must open unchanged originals; Tasks 2 and 4 verify these requirements.
- **Sensitive evidence exposure:** all new prose, SVG, and screenshots need privacy review and prohibited-token checks; Tasks 2 and 4 own those checks.

---

### Task 1: Verified Current-State and Storage Overview

**Files:**
- Create: `docs/current-state.md`
- Create: `test/current_state_docs_test.rb`

**Interfaces:**
- Produces: `docs/current-state.md` as the current snapshot linked by later README and diagram work.
- Produces: a Ruby test asserting the snapshot's evidence boundaries, required sections, authoritative links, and storage semantics.
- Consumes: live read-only Ceph/monitoring evidence and existing inventory/release/issue sources.

- [ ] **Step 1: Write the failing overview contract**

Require the document to contain a verification date, snapshot-not-live wording, current/planned separation, storage readiness, raw/shared capacity, replication, monitoring/backup/UPS/switching, unfinished work, and limitations. Assert links to `cloud-architecture.md`, `ceph-cluster.md`, `bare-metal-monitoring.md`, inventory, release manifest, and issues #96/#98/#99. Require the fixed 25/250 GiB quotas, RBD size 2/min-size 1, 10 GiB→approximately 20 GiB raw example, no automatic lifecycle transition, and replication-is-not-backup language. Assert no forbidden sensitive tokens.

- [ ] **Step 2: Verify the test fails**

Run: `ruby test/current_state_docs_test.rb`
Expected: FAIL because `docs/current-state.md` is absent.

- [ ] **Step 3: Collect current evidence and write the overview**

Use `./h0me-ceph status`, the read-only mgmt-01 audit or focused Prometheus queries, current inventory/release files, and `gh issue view 96/98/99` for open-work status. Do not infer unavailable values. Record the verification date and exact scopes. Include current raw capacity/usage and Ceph planning values from that evidence, while warning that shared pool `MAX AVAIL` values are not additive.

- [ ] **Step 4: Verify the overview**

Run: `ruby test/current_state_docs_test.rb && ruby test/validate_docs_test.rb && ruby script/validate-docs.rb`
Expected: all PASS with no broken links or images.

- [ ] **Step 5: Commit**

```bash
git add docs/current-state.md test/current_state_docs_test.rb
git commit -m "docs: add verified current cloud state"
```

### Task 2: Accessible Current-State Diagram

**Files:**
- Create: `docs/images/cloud-current-state.svg`
- Modify: `docs/current-state.md`
- Modify: `test/current_state_docs_test.rb`

**Interfaces:**
- Produces: `docs/images/cloud-current-state.svg`, embedded in the overview with meaningful alt text.
- Consumes: only verified values from Task 1.

- [ ] **Step 1: Add the failing SVG contract**

Require an SVG link in the overview, `role="img"`, unique title/description IDs with matching `aria-labelledby`, explicit width/height/viewBox, internal `prefers-color-scheme` support, and text covering current hosts/switch, Ceph health/capacity, storage tiers, monitoring, backup/UPS, and snapshot limitations. Assert no private/sensitive tokens.

- [ ] **Step 2: Verify the contract fails**

Run: `ruby test/current_state_docs_test.rb`
Expected: FAIL because the SVG is absent.

- [ ] **Step 3: Create and browser-check the diagram**

Create a 1200×760-or-larger accessible diagram with distinct cards and text-based state labels; do not rely on color alone. Use only Task 1 values. Render the original in light mode and a temporary forced-dark copy in headless Chrome at native dimensions. Read both outputs, correct any overlap/contrast/misleading connector, and rerender after every visual change. Delete only temporary render/browser artifacts.

- [ ] **Step 4: Verify structure and visual output**

Run: `ruby test/current_state_docs_test.rb && ruby test/validate_docs_test.rb && ruby script/validate-docs.rb`
Expected: PASS; both browser images are readable and contain no secrets.

- [ ] **Step 5: Commit**

```bash
git add docs/current-state.md docs/images/cloud-current-state.svg test/current_state_docs_test.rb
git commit -m "docs: visualize current cloud state"
```

### Task 3: README Status and Navigation Correction

**Files:**
- Modify: `README.md`
- Modify: `test/current_state_docs_test.rb`

**Interfaces:**
- Produces: a prominent README link to `docs/current-state.md` and concise current status consistent with it.
- Consumes: Task 1 evidence and Task 2 overview link.

- [ ] **Step 1: Add failing README assertions**

Require the current-state link and deployed S3 object service. Require wording that distinguishes tested MGR-only failover from untested host/MON/OSD failure. Reject a current-status claim that exactly seven Ceph alerts are deployed or that object gateway remains undeployed. Require the S3 tunnel command and protected owner-credential path without secrets.

- [ ] **Step 2: Verify the assertions fail**

Run: `ruby test/current_state_docs_test.rb`
Expected: FAIL on the current README's stale status/missing navigation.

- [ ] **Step 3: Update the README**

Link the current-state overview near Documentation and Current status. Reduce the long status paragraph to a concise current summary with links. Correct the alert/failover wording, mention ready S3 storage and unfinished RBD/CephFS work, and add the S3 access command with the protected paths by reference only. Preserve component badges and existing monitoring/Ceph-dashboard instructions.

- [ ] **Step 4: Verify README and release consistency**

Run: `ruby test/current_state_docs_test.rb && ruby test/validate_docs_test.rb && ruby script/validate-docs.rb && ruby script/validate-release.rb`
Expected: all PASS, including README badge validation.

- [ ] **Step 5: Commit**

```bash
git add README.md test/current_state_docs_test.rb
git commit -m "docs: link and correct current cloud status"
```

### Task 4: Clickable Screenshots and Final Documentation Review

**Files:**
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `docs/ups-power-protection.md`
- Modify: `docs/documentation-conventions.md`
- Modify: `test/current_state_docs_test.rb`
- Modify: `AGENTS.md` only to require the new documentation test in validation

**Interfaces:**
- Produces: consistent thumbnail previews that open original PNGs and a documented convention for future screenshots.
- Consumes: existing unchanged screenshots and the approved preview pattern.

- [ ] **Step 1: Add failing thumbnail/convention tests**

For every existing monitoring/UPS screenshot, assert an HTML anchor wraps the image, both paths point to the same existing PNG, image width is 480–640, alt text is nonempty, and the original file bytes are unchanged. Require the convention to document linked originals, width range, accessibility, and native-resolution privacy/readability review.

- [ ] **Step 2: Verify the tests fail**

Run: `ruby test/current_state_docs_test.rb`
Expected: FAIL because existing screenshots are not linked thumbnails and the convention is absent.

- [ ] **Step 3: Implement previews and convention**

Convert the existing screenshot images to anchors wrapping images, using width 560 unless a different 480–640 width is clearly better. Do not edit the PNG files. Add the convention and the new test command to `AGENTS.md`. Keep existing textual explanations and alt text accurate.

- [ ] **Step 4: Run complete validation and privacy review**

Run every command in `AGENTS.md`, the new current-state test, all documentation/release checks, and `git diff --check`. Verify original PNG dimensions/checksums are unchanged and inspect all new/changed visuals for sensitive content. Check `git status --short` and remove only generated caches/render artifacts created by this work.

- [ ] **Step 5: Commit and request whole-branch review**

```bash
git add AGENTS.md docs test/current_state_docs_test.rb
git commit -m "docs: add accessible screenshot previews"
```

Review the complete diff against the spec, especially evidence freshness, storage/capacity accuracy, visual accessibility, unchanged PNGs, and privacy. Resolve Critical/Important findings before opening the PR; merging and cleanup require the user's explicit approval.
