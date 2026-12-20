# Documentation and diagram conventions

Use these rules when changing architecture, onboarding, operations, recovery, or historical design material. They are intended to keep the repository understandable across parallel development sessions and to prevent documentation from claiming more than the implementation proves.

## Sources and evidence

- Read `AGENTS.md`, `ansible/inventory/hosts.yml`, `autoinstall/address-ledger.yml`, and `releases/manifest.yml` before duplicating values in prose.
- Link to the authoritative source when a value changes frequently. Do not create a second inventory or release record in a context file.
- Mark content accurately as **current**, **verified**, **planned**, **unmeasured**, or **technical debt**. A closed ticket alone is not implementation evidence.
- Date validation claims and record the tested scope. A service-restore test is not proof of full host replacement; one switch is not a redundant fabric; a region label is not an independent region.
- Use authoritative upstream references for external behavior, such as [Prometheus recording-rule practices](https://prometheus.io/docs/practices/rules/), [Google's SRE guidance](https://sre.google/sre-book/service-level-objectives/), and vendor documentation.

## Operational writing

- Prefer explicit commands, expected output, recovery steps, and failure signs over general statements.
- Identify which host, inventory group, interface, or service each command affects.
- Keep check mode and read-only audits separate from real applies. Never imply that check mode proves post-apply health.
- Require explicit approval for destructive operations, reboot, power removal, forced shutdown, restore, reset, or host-key replacement.
- Do not hide service impact, accepted data loss, missing recovery paths, or unmeasured objectives.
- Keep historical plans/specs as historical evidence. Link to current operational guidance rather than continually rewriting their original intent.

## Security and privacy

- Never commit credentials, private keys, SAS tokens, password hashes, private installer seeds, private exports, backup payloads, or logs.
- Do not add serial numbers, MAC addresses, host fingerprints, software IDs, or similar hardware identifiers to shared diagrams or documents.
- Describe where protected material lives without printing its contents. `.env` is for non-secret settings or private-key paths only; tokens and passwords do not belong there.
- Review both source text and generated diagrams for sensitive data before committing.

## Markdown and links

- Use relative links for repository documents and images. Include useful link text and meaningful image alt text.
- Link to a section only when its heading exists and its computed anchor is stable.
- Keep code fences for commands, configuration, output, and directory trees; do not use an ASCII block as a substitute for a real architecture or flow diagram.
- Follow GitHub's [image accessibility guidance](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/quickstart-for-writing-on-github) and provide a textual equivalent for visual information.

## SVG requirements

- Store local diagrams as `.svg` under `docs/images/`.
- Include `role="img"`, unique `title` and `desc` elements, and matching `aria-labelledby` references. These provide an accessible name/description; see the W3C [accessible-name computation](https://www.w3.org/TR/accname-1.2/).
- Include explicit `width`, `height`, and `viewBox`. Keep text and connectors within the canvas, use readable font sizes, and do not rely on color alone for state.
- Support light and dark rendering with either paired files selected by `<picture>` or an internal `prefers-color-scheme` media query.
- Do not embed scripts, event handlers, external images, remote stylesheets, or private content.
- Render and inspect both themes at native dimensions after every visual change. Automated XML checks do not detect every overlap or contrast problem.

### Connection and schematic routing

- Align nodes, endpoints, bends, and labels to a consistent coordinate grid. Use consistent source and destination sides so readers can follow the layout without guessing.
- For network, infrastructure, and circuit-style diagrams, use only horizontal and vertical connector segments. Do not use diagonal or curved paths unless the diagram's subject explicitly requires them.
- Give independent connections separate lanes. Minimize bends and crossings; never route a connector through a node, label, legend, or unrelated connector.
- Avoid non-connected crossings wherever possible. If one is unavoidable, use a documented bridge or gap rather than implying a join. Reserve junction dots and shared segments for intentional connections.
- Keep labels horizontal and next to a straight segment with clear space around the full text. Use meaningful connection or net labels instead of unnecessarily long routes when that makes the picture clearer.
- Explain every line style in a legend and do not rely on color alone. Physical links, wireless/recovery paths, and logical relationships must remain distinguishable in grayscale.
- Where practical, add geometry checks for axis-only paths, label clearance, and pairwise intersections between independent paths. Always supplement them with native-size light/dark visual inspection for crossings, implied junctions, clipping, and contrast.

These rules adapt established schematic and diagramming practices: [KiCad documents 90-degree wiring, grid alignment, and explicit junctions](https://docs.kicad.org/9.0/en/eeschema/eeschema.html); [SparkFun explains junction semantics, clear labels, functional blocks, and avoiding non-connected overlaps](https://learn.sparkfun.com/tutorials/how-to-read-a-schematic/all); and [DHTMLX describes orthogonal layouts with minimal crossings, overlaps, and bends](https://dhtmlx.com/blog/using-layout-algorithms-arrange-diagram-shapes-automatically/).

### Grafana dashboard presentation

- Give every dashboard a meaningful overall description covering its purpose, live-data source, intended drill-down, and important limitations.
- Use clear section titles and a general-to-specific progression. Avoid unexplained abbreviations and raw variable names as the only section explanation.
- Give every content panel a concise, unique, human-readable title and substantive information (`description`) text. Explain what the signal means, units or aggregation, healthy/problem interpretation, missing-data behavior, and relevant limitations; do not merely repeat the title.
- Use explicit status text alongside color. Keep operational, warning, critical, planned, no-data, stale, and not-assigned states distinct. Never infer health from installation, enabled state, or a declared version alone.
- Prefer slim summaries and collapsible rows for progressive drill-down. Preserve active alerts and missing-data indicators when sections are collapsed, and keep detail links consistent with host/time context.
- Do not add persistent animation, flashing, decorative motion, or custom browser code to provisioned status dashboards. Grafana-native disclosure is sufficient.
- Recursively test panels nested inside rows. Verify stable UIDs, existing health queries, inventory/release synchronization, panel help, light/dark themes, narrow viewports, and screenshots after deployment.
- Follow [Grafana's dashboard best practices](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/) for clear goals, cognitive load, variables, drill-downs, and version-controlled JSON. For status summaries, follow [UptimeRobot's guidance](https://uptimerobot.com/knowledge-hub/monitoring/guide-to-building-a-status-page/) on explicit status vocabulary, component grouping, incidents, accessibility, and avoiding distracting animation.

## UI screenshots

- Use SVG for diagrams. Genuine user-interface screenshots may be PNG under `docs/images/` with filenames ending in `-screenshot.png`.
- Include meaningful alt text and a textual explanation of the visual information. Inspect screenshots at native dimensions for readability and sensitive content before committing.
- Do not capture credentials, tokens, private keys, serial numbers, MAC addresses, host fingerprints, private logs, or backup payloads. Prefer the smallest view that demonstrates the feature.
- Treat live values as examples, not permanent health claims. The validator checks the PNG signature and dimensions; visual and privacy review remain mandatory.
- Show screenshots as clickable previews when a smaller layout improves readability. Use an HTML anchor linking to the unchanged original PNG around an image with the same path, meaningful alt text, and width between 480 and 640 pixels. Do not resize or re-encode the original. Inspect the original at native resolution for readability, overlap, and privacy; the preview must not be the only place where essential information is explained.

## Validation

Run from the repository root:

```bash
ruby test/validate_docs_test.rb
ruby script/validate-docs.rb
ruby script/validate-release.rb
git diff --check
```

The documentation validator checks local links/anchors, local image formats, SVG structure, accessibility metadata, and prohibited embedded content. Visual review remains mandatory for alignment, overflow, and readability.
