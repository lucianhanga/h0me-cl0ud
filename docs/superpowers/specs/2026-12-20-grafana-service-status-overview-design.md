# Grafana service-status overview and dashboard-guidance design

## Intent and why

Make Grafana's existing **Cloud health** dashboard the slim operational entry point for the lab. A viewer should immediately see whether anything needs attention, expand a host to inspect its managed services and current resources, and follow links into deeper dashboards. Versions and component inventory must be visible without implying that installation or a declared version proves health.

The same change will audit every provisioned Grafana dashboard for clear section titles, useful panel information descriptions, consistent terminology, and accurate limitations. This addresses the current inconsistent help experience rather than polishing only the landing page.

Issue: [#154](https://github.com/lucianhanga/h0me-cl0ud/issues/154).

## Research basis

- [Grafana dashboard best practices](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/): answer a clear question, reduce cognitive load, use hierarchical drill-downs and meaningful color, reuse variables, and keep dashboard JSON in version control.
- [UptimeRobot status-page guidance](https://uptimerobot.com/knowledge-hub/monitoring/guide-to-building-a-status-page/): show current health, use explicit status vocabulary and text/icons alongside color, group components logically, expose incidents, and avoid distracting animation.
- [Atlassian status-page examples](https://www.atlassian.com/blog/statuspage/statuspage-examples-25-status-pages-showcasing-excellent-customization-design-incident-communication): prioritize rapid incident comprehension, focused components, clean grouping, and links to detail.
- Modern web guidance consulted for this task: native accessible disclosure patterns, status text independent of color, responsive layouts, and motion only as reduced-motion-aware progressive enhancement. Grafana's provisioned JSON controls rows and panels; no custom HTML/JavaScript application is introduced.

## Goals

- Keep **Cloud health** live through the existing Prometheus, Alertmanager, and Grafana deployment.
- Provide a slim summary with explicit status badges, active issues, and clear section names.
- Use collapsible host rows for progressive drill-down into host health, managed systemd services, and essential resources.
- Provide managed-component and declared-version visibility using the release manifest, clearly separated from runtime health.
- Give every dashboard an overall description and every content panel a meaningful title and information (`description`) explanation.
- Use clear section titles throughout, including expanded names for abbreviated Node Exporter Full sections.
- Preserve stable dashboard UIDs, inventory variables, existing deep diagnostics, and links that preserve selected host/time context.
- Update operator documentation and screenshots after visual verification.

## Non-goals and anti-goals

- No standalone web application, additional collector stack, public status page, or new authentication path.
- No claim that every operating-system package is a separately monitored cloud service.
- No synthetic composite health score that hides a critical alert or missing telemetry.
- No green status inferred solely from a package being installed, a service being enabled, or a version being declared.
- No persistent animation, flashing, auto-refresh change, or animation that interferes with incident readability.
- No credentials, private configuration, hardware identifiers, or sensitive labels in panels, help text, or screenshots.

## Approaches considered

1. **Extend the existing Grafana dashboards (selected).** Reuse live Prometheus health, existing access control, current dashboards, variables, and Ansible provisioning. It provides the requested drill-down with the least operational duplication. Visual polish comes from concise badges, consistent spacing, grouped rows, and descriptive help rather than arbitrary browser animation.
2. Build a standalone live web page. This offers more visual control but creates another application to secure, test, deploy, and recover. Rejected because the user selected the integrated Grafana approach.
3. Generate a static documentation status page. Useful for historical snapshots but not operational health. Rejected for this task; `docs/current-state.md` remains the dated snapshot.

## Cloud health information architecture

### 1. Cloud status

A compact first section answers "Does anything need attention now?" It retains or consolidates the existing host, alert, availability, disk, reboot/update, and monitoring-service indicators into slim stat/gauge badges. Each badge has a literal title, explicit text where applicable, thresholds appropriate to the underlying signal, and an information description explaining source, meaning, and limitations.

The cloud release badge identifies the declared release from the inventory/release model. It is labeled **Declared cloud release**, not presented as proof that every host has converged.

### 2. Issues requiring attention

The existing active-alert list remains prominent below the summary. Its title and help explain firing versus pending instances, evaluated host labels, empty results, and links to detailed dashboards. Critical and warning counts never replace the actual alert instances.

### 3. Hosts and managed services

Each current host has a collapsible row named by hostname. Rows are collapsed by default for a slim initial view, while global problem indicators remain visible. Expanding a row reveals:

- host scrape availability with explicit **UP**/**DOWN** text;
- firing-alert count with an explicit zero state;
- active managed systemd services as named badges using `node_systemd_unit_state` and the repeated host selector;
- failed managed services with explicit text and an empty/healthy explanation, rather than treating absent data as proof of health;
- current CPU, memory, and root-filesystem resource badges; and
- clear links to **Bare-metal hosts**, **Bare-metal resources**, and **Node Exporter Full** with host/time context preserved.

Only services represented by existing telemetry are called monitored. Missing service series, standby Ceph managers, and absent role-specific services remain distinguishable in the detailed views. The first increment does not invent per-package health for tools such as smartmontools or sysstat.

### 4. Managed components and declared versions

A collapsed secondary section lists the managed cloud components relevant to each role and their declared versions from `releases/manifest.yml`. Titles and help explicitly distinguish:

- **Declared version:** the reviewed release target;
- **Runtime health:** current service/scrape/alert evidence; and
- **Deployment scope:** hosts or roles declared by the manifest/inventory, which may lag actual convergence until audited.

The section uses compact text/table presentation where Grafana has no native text-valued metric. Key service badges may include a short declared version in their title, but long package revisions remain in the component table and panel help. OpenStack and Kubernetes remain **Planned**, never healthy or deployed.

## Health semantics

- Existing Prometheus expressions, alerts, and dashboard-specific semantics remain the source of truth unless a separately demonstrated defect requires a query fix.
- Host availability continues to use the normalized `h0me_host:availability` model for history and raw `up` only where current scrape status is intended.
- A failed managed unit is visible through systemd state; an active unit alone does not prove application correctness.
- Ceph standby MGRs are not marked down for empty cluster series. Cluster health comes from the active manager; scrape and missing-data alerts retain their existing meaning.
- No data, stale data, not assigned, planned, and healthy are different states and must not share misleading green wording.
- UPS runtime remains an estimate, and backup freshness does not prove workload-data recovery.

### Builder-check decisions

The independent builder check identified three decisions that could otherwise cause material ambiguity. The design resolves them as follows; these are implementation calls, not additional user requirements:

1. **Managed-unit catalog:** active-service badges cover persistent common units (`chrony.service`, `prometheus-node-exporter.service`, `ssh.service`, `smartmontools.service`, `sysstat.service`, and `unattended-upgrades.service`), the common `h0me-host-metrics.timer`, management units (`prometheus.service`, `prometheus-alertmanager.service`, and `grafana-server.service`), NUT server/driver units without exposing device identifiers, and the backup/UPS collection timers. Oneshot collectors are represented by their active timers and existing result/freshness metrics; their normally inactive service units are not marked down. The failed-unit badge still uses the existing all-unit `HostServiceFailed` signal so a failed oneshot remains visible. Ceph uses existing cluster/scrape/RGW telemetry rather than exposing generated systemd unit names.
2. **Inventory-complete hosts:** Cloud health's host choices and repeated rows must include every inventory-`current` host even when no `up` series exists. Use a static custom host variable synchronized to `ansible/inventory/hosts.yml` by tests. Missing telemetry produces an explicit neutral **NO DATA** state and the existing missing-data alert; it must not silently remove the host. Region/zone and detail-host variables retain their existing behavior unless tests demonstrate a defect.
3. **Version synchronization:** retain the existing unmodified JSON copy provisioning. Store declared versions in the dashboard JSON and add synchronization tests against `releases/manifest.yml` and current inventory. This avoids a new template/rendering path; the trade-off is that a release or current-host change deliberately requires a reviewed dashboard update.

## Dashboard-wide title and information audit

Current audit baseline: seven dashboards, 206 content panels, 22 content panels without descriptions, and five dashboards without an overall description. Every content panel already has a title.

For all seven dashboards:

- Add/review the dashboard-level description with purpose, intended audience, live-data source, important limitations, and starting links.
- Give every content panel a concise, unique, human-readable title and a non-empty information description.
- Information text explains what is displayed, units/aggregation where relevant, healthy versus warning meaning, missing-data behavior, and any important limitation. Avoid restating only the title.
- Add or revise row/section titles to create a clear general-to-specific reading order. Remove unexplained abbreviations from section titles while retaining necessary metric names in help.
- Preserve upstream Node Exporter Full queries and revision attribution. Add its five missing quick-summary descriptions and expand abbreviated section titles without renaming its stable UID.
- Keep existing meaningful descriptions where they already meet the standard; do not rewrite text merely for style.

Dashboard-specific section organization:

| Dashboard | Clear section progression |
| --- | --- |
| Cloud health | Cloud status → Issues requiring attention → Hosts and managed services → Managed components and declared versions |
| Bare-metal hosts | Current host status → Resource utilization → Availability and reboot history |
| Bare-metal resources | CPU and memory pressure → Disk and network behavior → Hardware, services, and update health |
| Ceph health | Cluster status → Capacity and object storage → Latency, recovery, and daemon inventory |
| Backup health | Current recovery points → Backup attempts → Age and result history |
| UPS power health | Current power status → Battery and load → Power history |
| Node Exporter Full | Existing upstream diagnostic hierarchy with expanded, understandable section titles |

## Visual, accessibility, and motion rules

- Use status text and icon/shape cues in addition to color. Green, orange/red, blue, and neutral states retain consistent meanings.
- Prefer compact badges and collapsible rows over dense always-visible panels. Avoid visual glow, flashing, animated gradients, and motion purely for decoration.
- Any Grafana-native row expansion transition is non-essential; all information remains available without animation and without custom JavaScript.
- Titles, values, units, and help must remain readable in Grafana light/dark themes and at desktop and narrower browser sizes.
- Information (`i`) content is available through Grafana's native panel description mechanism. Do not put essential operating instructions exclusively behind hover when a visible section or link can carry them.

## Implementation and verification boundaries

- Modify version-controlled Grafana JSON and its focused Python tests; use existing Ansible provisioning. Do not add a front-end dependency.
- Add tests that recursively inspect nested row panels and require dashboard descriptions, content-panel titles/descriptions, section titles, stable UIDs, existing health semantics, and the new collapsed host drill-down structure.
- Validate all dashboard JSON, focused tests, full project tests, Ansible syntax, production lint, documentation links, and `git diff --check`.
- Apply only to `mgmt-01` after explicit authorization or provide the reviewed command for the operator to run. Do not contact planned hosts.
- Verify through the existing SSH tunnel: row expansion, host selection, alert instances, service badges, links, no-data states, panel help, light/dark themes, and narrow viewport layout.
- Refresh affected documentation screenshots only after deployment and inspect originals for readability and sensitive data.

## Deferred work

- A public or independently available status page remains unnecessary and would require a separate availability/security design.
- Per-package runtime version verification is not fabricated from the release manifest. Add it later only through reviewed, non-sensitive telemetry with a demonstrated need.
- External black-box monitoring and notification delivery remain separate existing limitations.
