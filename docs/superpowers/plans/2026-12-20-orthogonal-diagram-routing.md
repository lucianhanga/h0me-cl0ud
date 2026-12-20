# Orthogonal Diagram Routing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Convert the MikroTik connection map to circuit-style right-angle routing and codify reusable internal visualization rules.

**Architecture:** Keep the existing self-contained SVG and focused Ruby/Minitest coverage. Parse connector geometry to reject diagonal/curved segments and detect label collisions, then supplement automated checks with native light/dark visual inspection.

**Tech Stack:** SVG path geometry, CSS `prefers-color-scheme`, Markdown, Ruby/RexML/Minitest, existing documentation validators.

**Spec:** `docs/superpowers/specs/2026-12-20-orthogonal-diagram-routing-design.md`

## Global Constraints

- Every MikroTik connection, including Wi-Fi/OOB, uses horizontal and vertical segments only.
- Preserve all host, port, VLAN, and address assignments and accessible light/dark behavior.
- Use separate lanes; avoid crossings, shared segments, node overlap, and label contact.
- Do not add dependencies, contact infrastructure, or expose sensitive identifiers.

## Review Focus

- Curves or diagonal `L` commands could survive in a visually small path: parse every connector and legend path with `line-oob`, `line-upstream`, `line-host`, or `line-wifi` classes.
- Orthogonal routes could cross labels or one another: run geometry checks and inspect both native-size themes.
- New internal rules could conflict with existing accessibility/privacy guidance: validate links and review the complete convention section.
- A route could imply an unintended junction: keep paths separate and visually inspect all bends and endpoints.

---

### Task 1: Apply and document orthogonal routing

**Files:**
- Modify: `docs/images/mikrotik-switch-connections.svg`
- Modify: `docs/documentation-conventions.md`
- Test: `test/mikrotik_connections_docs_test.rb`
- Existing design and plan: `docs/superpowers/specs/2026-12-20-orthogonal-diagram-routing-design.md`, `docs/superpowers/plans/2026-12-20-orthogonal-diagram-routing.md`

**Interfaces:**
- Consumes: the existing SVG connector classes `line-oob`, `line-upstream`, `line-host`, and `line-wifi`.
- Produces: axis-only SVG `path` data and reusable geometry assertions; no production API changes.

- [ ] **Step 1: Replace the diagonal-specific test with failing orthogonal-geometry tests**

Add `test_connection_paths_use_only_right_angle_segments` and `test_connector_labels_have_clear_space`. Parse all connector/legend paths with the four connection classes; accept only absolute `M`, `H`, `V`, and axis-aligned `L` commands. For each exact port label (`ether1`, `ether2`, `ether9`, `ether17`, `ether18`, `ether19`, `ether24`), assert its conservatively estimated glyph box does not intersect any path segment. Remove the obsolete diagonal-path fixture and interpolation logic.

- [ ] **Step 2: Watch the new geometry test fail for the current diagram**

Run: `ruby test/mikrotik_connections_docs_test.rb`
Expected: FAIL because current Wi-Fi paths use `C` curves and wired host paths contain diagonal `L` segments.

- [ ] **Step 3: Route every connection with right angles and update internal guidance**

Convert all physical and Wi-Fi/OOB paths to grid-aligned horizontal/vertical segments with distinct lanes and clear horizontal label positions. Keep endpoint assignments unchanged. Add `Connection and schematic routing` under the SVG requirements in `docs/documentation-conventions.md`, covering grid alignment, right-angle connectors, minimal bends/crossings, explicit junction semantics, clear labels, line-style legends, and native light/dark review; cite the KiCad, SparkFun, and DHTMLX sources from the spec.

- [ ] **Step 4: Run focused and repository validation**

Run: `ruby test/mikrotik_connections_docs_test.rb && ruby test/validate_docs_test.rb && ruby script/validate-docs.rb && ruby script/validate-release.rb && git diff --check`
Expected: all commands pass, including the new geometry and label-clearance assertions.

- [ ] **Step 5: Render and inspect both themes**

Render the final SVG at its native `1500 × 1450` dimensions under emulated light and dark `prefers-color-scheme` values. Inspect every route, bend, endpoint, label, legend entry, and card for crossings, unintended junctions, clipping, overlap, contrast, and sensitive data. Correct and rerender if necessary.

- [ ] **Step 6: Commit the routing standard and diagram**

```bash
git add docs/images/mikrotik-switch-connections.svg docs/documentation-conventions.md test/mikrotik_connections_docs_test.rb docs/superpowers/specs/2026-12-20-orthogonal-diagram-routing-design.md docs/superpowers/plans/2026-12-20-orthogonal-diagram-routing.md
git commit -m "docs: standardize orthogonal diagram routing"
```
