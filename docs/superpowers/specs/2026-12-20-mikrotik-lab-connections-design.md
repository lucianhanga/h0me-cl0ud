# MikroTik lab connection-map design

## Intent

Enhance the existing MikroTik switching diagram into one complete, accurate picture of current lab connectivity. The reader should be able to identify every physical switch connection, distinguish wired VLANs from Wi-Fi/OOB recovery paths, and navigate from the diagram to the detailed switching guide.

## Goals and boundaries

- Center `sw-01` and show the development laptop on `ether1`, FRITZ!Box upstream on `ether24`, `mgmt-01` on `ether2`, `cmp-01` on `ether9`, and Ceph hosts on `ether17`–`ether19`.
- Show each current host's wired VLANs and addresses, plus its separate Wi-Fi/OOB path through the FRITZ!Box.
- Summarize disabled/reserved port ranges without implying planned hosts are connected.
- Make solid and dashed lines, labels, and a legend communicate connection type without relying on color alone.
- Do not depict Ceph replication, application traffic, or monitoring flows as additional physical cables.
- Do not add hardware identifiers, credentials, host fingerprints, or claims of redundant switching or production-grade availability.

## Approaches

1. **Enhance `docs/images/mikrotik-switch-connections.svg` (selected).** Reuse the documented port map, existing light/dark styling, and current switching-guide location. This avoids duplicate diagrams and keeps one authoritative visual.
2. Create a separate overview SVG. This could simplify layout but would duplicate port assignments and require readers to reconcile two similar pictures.
3. Add only a Markdown table. This is accessible but does not satisfy the request for a visual connection map.

## Implementation decisions

- Keep a self-contained SVG with explicit dimensions, `role="img"`, and accessible title/description.
- Use solid lines for physical Ethernet links and dashed lines for Wi-Fi/OOB paths; state this in the legend and textual equivalent.
- Use the existing internal `prefers-color-scheme` light/dark theme support.
- Update the switching guide's alt text and surrounding explanation only where needed to describe the added Wi-Fi/OOB paths.
- Render and inspect both themes at native dimensions, then run the documentation and release validators and `git diff --check`.

Issue: [#150](https://github.com/lucianhanga/h0me-cl0ud/issues/150).
