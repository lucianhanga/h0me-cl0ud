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
