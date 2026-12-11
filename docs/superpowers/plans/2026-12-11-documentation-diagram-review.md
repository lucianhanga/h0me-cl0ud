# Documentation and SVG Review Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Correct repository documentation, standardize every meaningful diagram as accessible SVG, and add repeatable link/anchor/SVG validation.

**Architecture:** Documentation corrections stay in the existing operational guides, with a short conventions guide for future contributors. Existing text/Mermaid diagrams become hand-maintained, version-controlled SVGs with title/description metadata and adaptive colors. A Ruby standard-library validator checks local links, anchors, local image formats, and SVG structure; CI runs it with the existing release checks.

**Tech Stack:** Markdown, SVG, Ruby standard library (`REXML`, `URI`, `CGI`), GitHub Actions, headless Chrome visual verification.

**Spec:** GitHub issue #100 and the user's documentation/diagram review request.

## Global Constraints

- Do not change live hosts, MikroTik configuration, planned-host status, or active infrastructure tickets.
- Do not commit secrets, private exports, MAC addresses, serial numbers, host fingerprints, or other sensitive identifiers.
- Preserve the distinction between current, verified, planned, unmeasured, and technical-debt states.
- Historical plans/specs may link to a shared diagram, but must not be rewritten to imply different historical behavior.
- Use authoritative external references for best-practice claims and do not claim SCS conformance or production availability.
- Local images must be SVG, accessible, readable in light/dark rendering, and free of scripts/external embedded content.
- Leave the release and component versions unchanged for this documentation-only change.

## Review Focus

- Stale operational claims contradicting deployed behavior: Task 1 fixes backup, wired-network, dashboard-count, and onboarding wording.
- Commands causing avoidable power/network damage: Task 1 retains approval gates and does not execute infrastructure-changing commands.
- Incorrect diagram content rather than styling: Task 2 corrects the switch OOB endpoint and clarifies host-IP shorthand.
- Broken relative links or invalid GitHub anchors: Task 3 resolves every local link/image and computes heading slugs.
- Unsafe or inaccessible SVG and theme-specific visual defects: Tasks 2–3 add metadata/theme checks and Task 4 renders every SVG for human review.

---

### Task 1: Operational documentation and conventions

**Files:**
- Create: `docs/documentation-conventions.md`
- Create: `docs/superpowers/plans/2026-12-11-documentation-diagram-review.md`
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `docs/host-onboarding.md`
- Modify: `docs/implementation-epics.md`
- Modify: `docs/lab-context.md`
- Modify: `ansible/README.md`
- Modify: `docs/parallel-development.md`

- [ ] Correct the backup-not-operational claim, all-four-dashboards count, wired-VLAN exclusion, onboarding statement that no VLAN/subnet choices exist, and stale integration guidance.
- [ ] Add the completed recovery epic #56 and planned UPS epic #72 to operational traceability without changing their implementation state.
- [ ] Document evidence states, safe-command review, secret boundaries, local-link requirements, and SVG accessibility/theme conventions.
- [ ] Link the conventions and validation command from AGENTS.md and README.md.
- [ ] Commit with `docs: align operational guides and conventions`.

### Task 2: SVG conversion and visual corrections

**Files:**
- Create: `docs/images/autoinstall-flow.svg`
- Create: `docs/images/monitoring-data-flow.svg`
- Create: `docs/images/dashboard-hierarchy.svg`
- Create: `docs/images/component-lifecycle.svg`
- Create: `docs/images/monitoring-backup-flow.svg`
- Modify: `autoinstall/README.md`
- Modify: `docs/bare-metal-monitoring.md`
- Modify: `docs/versioning.md`
- Modify: `docs/monitoring-backup-recovery.md`
- Modify: `docs/superpowers/specs/2026-12-03-cloud-health-host-details-design.md`
- Modify: `docs/images/cloud-topology-light.svg`
- Modify: `docs/images/cloud-topology-dark.svg`
- Modify: `docs/images/mikrotik-switch-connections.svg`

**Interfaces:**
- Every SVG has a unique title/description, `role="img"`, `aria-labelledby`, dimensions/viewBox, and adaptive light/dark styles.
- No SVG contains scripts, event handlers, external embedded images, or private data.

- [ ] Convert the autoinstall Mermaid flow, monitoring data flow, dashboard hierarchy, and component lifecycle to SVG without losing labels or semantics.
- [ ] Add a backup-flow diagram covering consistent local capture, age encryption, Azure checksum/readback, retention, offline decryption, and fresh Prometheus history.
- [ ] Correct the MikroTik development/switch OOB address assignment and document host-IP shorthand.
- [ ] Add the current switch to both geographic topology summaries and accessible descriptions without crowding the cards.
- [ ] Replace text/Mermaid blocks with appropriately relative image links and meaningful Markdown alt text.
- [ ] Commit with `docs: standardize and improve SVG diagrams`.

### Task 3: Documentation and SVG validation

**Files:**
- Create: `script/validate-docs.rb`
- Modify: `.github/workflows/validate.yml`

**Interfaces:**
- `ruby script/validate-docs.rb` exits nonzero with sanitized file/line diagnostics for missing local targets, bad anchors, non-SVG local images, invalid XML, missing accessibility metadata, scripts/event handlers, external embedded resources, and missing dark-mode handling.
- Preserve external links as external; no network access is required.

- [ ] Implement repository Markdown discovery, relative target/anchor resolution, GitHub-style heading slugging, and local SVG checks.
- [ ] Add a CI step running the documentation validator.
- [ ] Run the validator against the repository and correct real findings rather than weakening assertions.
- [ ] Commit with `feat: validate documentation and SVG assets`.

### Task 4: Visual review and delivery

- [ ] Render every SVG at native dimensions in headless Chrome with explicit light and dark checks; inspect for clipping, overlap, contrast, and missing content.
- [ ] Run release validation, documentation validation, Ruby/Bash/Python tests, Ansible syntax/production lint, and `git diff --check` using all playbooks required by AGENTS.md.
- [ ] Review the complete diff for sensitive data and stale comments, then open a non-merged PR linked to #100 with corrected-content and verification evidence.
