# Current cloud state and storage visualization design

## Intent

Issue #147 adds a readable, verified overview of the actual laboratory state. It should let a user understand what is deployed, healthy, available, and unfinished without reading every operational guide. It also explains the available storage types and replication in plain language and makes detailed monitoring screenshots easier to browse.

The overview is a dated snapshot, not a live monitoring interface. Grafana remains the live operational view. Documentation must not claim current health from an old verification or create duplicate inventory/release records.

## Goals

- Add `docs/current-state.md` with a clear verification timestamp and links to authoritative sources and operational guides.
- Summarize current/planned hosts, switching, service health, monitoring, backup, UPS, and known limitations.
- Explain ready S3 object storage, configured RBD pools without compute-client integration, VM images as RBD, and unavailable CephFS.
- Explain RBD size 2/min-size 1, host-separated copies, approximate raw-space cost, shared SSD/HDD capacity, and why replication is not a backup.
- Add an accessible `docs/images/cloud-current-state.svg` overview with verified summary values and explicit snapshot status.
- Correct stale README status statements and link prominently to the current-state overview.
- Show monitoring screenshots as smaller clickable previews linked to their unchanged full-resolution PNGs.
- Reuse existing accurate diagrams and add no visual merely for decoration.

## Non-goals and anti-goals

- No automatically generated live documentation, scheduled collector, new monitoring stack, or host configuration changes.
- No production-availability, independent-region, SCS-certification, or untested-recovery claims.
- No credentials, private keys, host fingerprints, MAC addresses, serial numbers, or other sensitive hardware identifiers in prose or images.
- No duplicated replacement for `inventory/hosts.yml`, `releases/manifest.yml`, or the address ledger.
- No resizing/re-encoding of original screenshot files and no loss of their native detail.
- No broad rewrite of historical design documents; current guidance links to them only when useful.

## Current documentation findings

The repository already has nine SVG assets and seven PNG screenshots covering topology, switching, object storage, monitoring flow, backup flow, autoinstall, dashboard hierarchy, component lifecycle, and Grafana views. These will be reused when accurate.

The README's current-status paragraph needs correction: it omits deployed RGW object storage, refers to seven Ceph alerts rather than the current core-plus-object suite, and does not distinguish the supervised MGR-only failover from untested host/MON/OSD failures. The detailed Ceph guide already contains the newer behavior and should remain the operational authority.

## Approaches considered

### Selected: current-state snapshot plus focused visual improvements

Create one dated overview, one overview diagram, and targeted corrections. Use existing visuals where they help and add no automatic reporting system. This gives the user a useful executive view with bounded maintenance.

### Rejected: extensive redesign of every document

Adding many new diagrams would increase maintenance and drift without necessarily improving operational understanding. A new visual must answer a specific question better than prose.

### Rejected: automatically generated live documentation

Grafana already supplies live metrics. A generator or scheduled collector would add code, credentials, and failure modes while providing no operational advantage over linking to the live dashboards.

## Current-state document structure

`docs/current-state.md` will contain:

1. **Verification boundary** — the date and exact read-only scopes used. Values are a snapshot, not a continuous health promise.
2. **Executive summary** — current host/switch counts, cluster health, monitoring state, and any active alerts found during verification.
3. **Infrastructure and access** — current/planned roles with links to inventory, topology, and SSH-forwarded interfaces. Planned hosts are clearly excluded from current health.
4. **Storage options** — a table with type, purpose, readiness, and fixed object quotas. RBD client integration and CephFS are explicitly unfinished.
5. **Capacity** — raw SSD/HDD/total capacity, current raw usage, Ceph pool planning values, and an explanation that pools sharing a device class are not additive. Values are dated and may be refreshed after reviewed changes.
6. **Replication and lifecycle** — size 2/min-size 1 in plain words, a 10 GiB virtual disk using approximately 20 GiB raw before overhead, no automatic object transition/expiration, and the need for separate backups.
7. **Monitoring, backup, power, and switching** — links to the existing detailed guides, current backup/UPS evidence available through read-only checks, and their known single-host/shared-device limitations.
8. **Unfinished work and limitations** — links to issues such as RBD client integration (#96), Ceph operations/recovery (#98), and broader failure handling (#99), plus untested failure scenarios.

The overview diagram will present the same categories visually: current hosts and switch, management/monitoring path, Ceph cluster and storage tiers, backup/power protection, and explicit lab limitations. It will include `role="img"`, unique title/description IDs, dimensions/viewBox, and internal light/dark styles.

## Storage clarification

The storage section will state:

- S3 hot `STANDARD` uses the SSD-backed `h0me-rgw-buckets-hot` pool with a 25 GiB logical quota.
- S3 cold `STANDARD_IA` uses the HDD-backed `h0me-rgw-buckets-cold` pool with a 250 GiB logical quota.
- Objects default to hot and stay there unless the owner explicitly selects cold or creates a lifecycle rule.
- RBD pools use two copies on different hosts. The copies are not a fixed mirrored disk pair.
- A 10 GiB virtual disk consumes approximately 20 GiB raw before Ceph overhead.
- `min_size 1` is a lab availability choice, not production-grade protection.
- Replication does not protect against all deletion/corruption scenarios and is not a backup.
- VM images normally use RBD; CephFS is not deployed, and RBD compute-client integration remains separate work.

## README and navigation

The README will link to `docs/current-state.md` near the documentation list and current-status section. Its long status paragraph will be corrected or reduced to a short current summary linking to the overview. It will not duplicate every capacity or health value.

The README's object-storage access section will point to the existing `h0me-ceph object-tunnel` instructions and protected owner credentials without printing secrets. Existing native-dashboard and Grafana instructions remain distinct.

## Screenshot previews

Screenshots in the monitoring and UPS guides will use an HTML anchor whose `href` is the original PNG, wrapping an `img` with the same `src`, meaningful `alt`, and a `width` of 560 pixels. The anchor opens the unchanged original PNG. The exact width may be adjusted per screenshot between 480 and 640 pixels for layout. The anchor opens the unchanged original PNG. Every preview retains meaningful alt text and a textual explanation. No image contents are generated or modified by this change.

`docs/documentation-conventions.md` will document this pattern, the 480–640 pixel range, accessibility, native-resolution privacy/readability review, and the rule that a preview must link to the original.

## Evidence and refresh behavior

Implementation will use read-only checks against current hosts only. Live values will be collected close to writing the snapshot, with any unavailable source reported as unknown rather than guessed. Existing inventory, release, and issue sources remain authoritative for their respective values.

The overview will not promise automatic freshness. Future changes that alter behavior or capacity should update the snapshot and its verification date in the same branch. This convention will be documented without introducing a scheduled job.

## Validation

- Run the repository documentation, release, link, image, and SVG checks.
- Render the new SVG in headless Chrome at native dimensions in light and dark themes; inspect text, connectors, contrast, and privacy.
- Check every screenshot preview link and original PNG dimensions. Inspect originals at native resolution for sensitive content.
- Run `git diff --check` and review the rendered Markdown structure.
- Make no host changes, rotate no credentials, and perform no failure tests.

## Builder discretion

The implementer may choose table wording, exact thumbnail widths within the approved range, SVG layout/styling, and section placement. They may not change evidence into a live-health claim, omit known limitations, expose secrets, add automatic reporting infrastructure, or create decorative diagrams without informational value.
