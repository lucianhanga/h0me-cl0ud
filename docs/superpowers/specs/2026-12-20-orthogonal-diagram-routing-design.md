# Orthogonal diagram-routing design

## Intent

Make the MikroTik lab connection map easier to trace by using circuit-style horizontal and vertical connectors throughout. Record the same routing and readability rules in the repository's internal documentation conventions so future diagrams follow them consistently.

## Research basis

- [KiCad's Schematic Editor manual](https://docs.kicad.org/9.0/en/eeschema/eeschema.html) supports 90-degree wiring, grid alignment, and explicit junctions to remove connection ambiguity.
- [SparkFun's schematic guide](https://learn.sparkfun.com/tutorials/how-to-read-a-schematic/all) recommends avoiding non-connected overlaps, marking intentional junctions, using meaningful net labels, and organizing functional blocks in a consistent reading direction.
- [DHTMLX's layout guide](https://dhtmlx.com/blog/using-layout-algorithms-arrange-diagram-shapes-automatically/) describes orthogonal routing as horizontal/vertical connectors with minimal crossings, overlaps, and bends for readable system and circuit diagrams.

## Goals and boundaries

- Convert every MikroTik connection, including Wi-Fi/OOB paths, to horizontal and vertical SVG segments only.
- Use separate lanes and consistent endpoints; minimize bends and avoid crossings, shared segments, node overlap, and label contact.
- Preserve all current host, port, VLAN, and address assignments and the existing accessible light/dark SVG behavior.
- Add general internal rules for grid alignment, orthogonal routing, crossings, junctions, labels, legends, and native-theme visual review.
- Do not add a diagram dependency, change live infrastructure, contact hosts, or add sensitive identifiers.

## Approaches

1. **Update the existing SVG and conventions (selected).** Keep one authoritative diagram and extend the established test and documentation guide. This satisfies the request without new tooling.
2. Change only diagonal Ethernet links. This is smaller but leaves curved Wi-Fi/OOB paths and fails the requested consistent circuit style.
3. Introduce automatic diagram-layout tooling. This could help future large graphs but adds dependencies and generated-output complexity disproportionate to the current static documentation.

## Implementation decisions

- Use explicit SVG `M`, `H`, `V`, and axis-aligned `L` segments on a consistent coordinate grid.
- Give each host's wired and wireless paths separate lanes; no crossing or touching another connector or label.
- Keep port labels adjacent to horizontal segments with clear space around all glyphs.
- Replace the diagonal-label regression with geometry checks that reject curves/diagonals and verify label clearance.
- Add a `Connection and schematic routing` subsection to `docs/documentation-conventions.md`, including the research references above.
- Render and inspect both themes at native dimensions after the routing change and run all relevant project validators.

Issue: [#152](https://github.com/lucianhanga/h0me-cl0ud/issues/152).
