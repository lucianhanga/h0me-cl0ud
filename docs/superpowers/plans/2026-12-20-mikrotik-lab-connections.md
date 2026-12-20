# MikroTik Lab Connection Map Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enhance the existing MikroTik SVG into a complete, accessible map of current switch, wired-host, upstream, and Wi-Fi/OOB connections.

**Architecture:** Update the established self-contained SVG and its embedding guide rather than adding a second topology source. Add a focused documentation regression test for the new connection semantics, then visually inspect native light and dark renders.

**Tech Stack:** SVG, CSS `prefers-color-scheme`, Markdown, Ruby/Minitest, existing documentation validators.

**Spec:** `docs/superpowers/specs/2026-12-20-mikrotik-lab-connections-design.md`

## Global Constraints

- Preserve the documented port and IP assignments; do not contact any host or switch.
- Distinguish physical Ethernet links from Wi-Fi/OOB paths without relying on color alone.
- Show only current hosts as connected; do not depict planned hosts as deployed.
- Keep the SVG self-contained, accessible, and usable in light and dark themes.
- Do not add credentials, hardware identifiers, host fingerprints, or availability claims.

## Review Focus

- Wi-Fi/OOB lines could be mistaken for wired switch connections: test dashed styling and explicit FRITZ!Box path labels.
- Complete host/VLAN information could overflow or overlap: inspect both native-size renders and keep a textual equivalent in the guide.
- A rewritten SVG could lose accessibility metadata or dark-mode behavior: run the existing documentation validator and theme inspection.
- Sensitive discovery data could accidentally enter the picture: review the final diff for prohibited identifiers and secrets.

---

### Task 1: Complete the lab connection map

**Files:**
- Create: `test/mikrotik_connections_docs_test.rb`
- Modify: `docs/images/mikrotik-switch-connections.svg`
- Modify: `docs/mikrotik-switching.md`
- Existing design and plan: `docs/superpowers/specs/2026-12-20-mikrotik-lab-connections-design.md`, `docs/superpowers/plans/2026-12-20-mikrotik-lab-connections.md`

**Interfaces:**
- Consumes: the authoritative port, VLAN, and address assignments in `docs/mikrotik-switching.md`.
- Produces: the enhanced `docs/images/mikrotik-switch-connections.svg` embedded by the switching guide; no code API changes.

- [ ] **Step 1: Write the failing documentation test**

Create a Minitest test that reads the SVG and switching guide. Assert the SVG contains every current host and switch port (`ether1`, `ether2`, `ether9`, `ether17`, `ether18`, `ether19`, `ether24`), identifies Wi-Fi/OOB paths through the FRITZ!Box, uses dashed Wi-Fi connectors, and retains accessible title/description metadata. Assert the guide explains that host Wi-Fi/OOB paths do not traverse the MikroTik.

- [ ] **Step 2: Run the test and confirm the new assertions fail**

Run: `ruby test/mikrotik_connections_docs_test.rb`
Expected: failure on the missing Wi-Fi/OOB path semantics; existing port assertions may pass.

- [ ] **Step 3: Enhance the SVG and guide**

Keep `sw-01` central and all seven Ethernet connections explicit. Add dashed host-to-FRITZ!Box Wi-Fi/OOB paths and the five documented `192.168.1.0/24` host addresses, a line-style legend, and reserved/disabled port information. Update the SVG accessible description and Markdown alt text/surrounding prose to distinguish these recovery paths from wired switch links. Keep all labels and connectors inside a readable canvas.

- [ ] **Step 4: Run focused and structural validation**

Run: `ruby test/mikrotik_connections_docs_test.rb && ruby test/validate_docs_test.rb && ruby script/validate-docs.rb && ruby script/validate-release.rb && git diff --check`
Expected: all commands pass; documentation totals may increase only for the added design/plan files.

- [ ] **Step 5: Render and inspect both themes**

Render the final SVG at its native dimensions with light and dark color schemes. Inspect every label, connector, dashed Wi-Fi path, and the legend for clipping, overlap, contrast, sensitive data, and consistency with the guide. Correct and rerender if needed.

- [ ] **Step 6: Commit the completed documentation change**

```bash
git add docs/images/mikrotik-switch-connections.svg docs/mikrotik-switching.md test/mikrotik_connections_docs_test.rb docs/superpowers/specs/2026-12-20-mikrotik-lab-connections-design.md docs/superpowers/plans/2026-12-20-mikrotik-lab-connections.md
git commit -m "docs: map complete MikroTik lab connections"
```
