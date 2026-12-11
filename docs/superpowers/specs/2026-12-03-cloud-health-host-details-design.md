# Executive cloud health and individual-host dashboard design

## Intent

Provide a clear operational hierarchy for the current cloud: a concise executive health view, the existing bare-metal overview and resource details, and a pinned community dashboard for deep individual-host diagnosis.

## Approaches

1. **Custom executive dashboard plus adapted Node Exporter Full — selected.** A small owned executive view answers "is the cloud healthy?" while the established community template supplies detailed host diagnostics. This follows Grafana's general-to-specific and linked-dashboard guidance.
2. **Only Node Exporter Full.** Rejected because its large detailed panel set is not a concise executive overview.
3. **Duplicate dashboards per host or add more panels to the overview.** Rejected because template variables and repeated panels avoid dashboard sprawl and excessive cognitive load.

## Cloud health dashboard

Create **Cloud health** with UID `h0me-cloud-health`, existing host/region/zone selectors, a 30-second refresh, and a six-hour default range. Use descriptive tiles with explicit units and thresholds, not an arbitrary composite health score.

Global tiles:

- Hosts UP and total configured hosts
- Current availability percentage
- Firing critical and warning alert counts
- Disks reporting unhealthy/unconfirmed SMART status
- Hosts requiring reboot and hosts with pending updates
- Active management services: Prometheus, Alertmanager, and Grafana

Reusable host tiles use the multi-select `hostname` variable and horizontal panel repetition:

- UP/DOWN status
- Firing alert count
- CPU utilization
- Memory utilization
- Root filesystem utilization

The global tiles reflect the same host/region/zone filters. Zero-alert and zero-problem queries return explicit zero rather than an empty tile. Per-host repetition is defined once; no per-host dashboard copies exist.

## Individual-host details

Provision **Node Exporter Full**, community dashboard ID 1860, revision 42, from the official Grafana dashboard API. Preserve source attribution in documentation and repository design notes.

Adaptations:

- Stable UID `h0me-node-exporter-full` and non-editable provisioning.
- The existing `node` variable selects the `hostname` label rather than an IP:port instance.
- Remove the redundant `nodename` selector and use `job="node"` and the provisioned Prometheus datasource.
- Preserve the upstream schema and panel structure. Hardware-dependent or unavailable-collector sections may show no data and must be documented; they are not rendered as healthy zeroes.
- Enable node exporter's processes collector to support the template's process views. This adds aggregate process metrics, not command lines or process arguments.

## Navigation

Use the hierarchy:

![Dashboard navigation from Cloud health through Bare-metal hosts and Bare-metal resources to Node Exporter Full for progressively deeper diagnosis.](../../images/dashboard-hierarchy.svg)

Add reciprocal links. Where possible, links preserve time and translate the current hostname into the destination's variable. Node Exporter Full's `node` variable receives `$hostname`; the executive dashboard's `hostname` receives `$node` on the way back.

## Verification and release

- Validate all dashboard JSON, stable UIDs, links, selector mappings, and process-collector configuration.
- Execute every distinct executive query with finite results and all applicable host series. Verify excluded-host behavior.
- Execute every distinct Node Exporter Full expression through Prometheus and require successful parsing; record sections with no current data instead of treating them as failures.
- Apply to `mgmt-01` and all current hosts as required by the exporter change, require zero changes on the final run, and keep the full monitoring audit green.
- Update operator documentation, release metadata, and badges, including Node Exporter Full `rev42`.
- Do not change alerts, notification routing, firewall rules, or MikroTik work.
