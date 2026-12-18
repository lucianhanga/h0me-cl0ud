# Ceph observability design

## Intent and scope

Issue #97 adds Ceph health, capacity, and OSD observability to the existing monitoring stack. The current three-host/nine-OSD cluster has no direct Ceph telemetry in Prometheus or Grafana. The result must expose actionable state without claiming production availability or enabling automatic recovery.

## Approved approach

Use Ceph's supported MGR `prometheus` module on `ceph-01`, bound to its management address `192.168.10.13:9283`. Enable no Ceph dashboard and no duplicate cephadm monitoring stack. The endpoint provides read-only metrics, not Ceph administration; no keyring or administrative API is exposed by this increment. HTTP on the trusted management VLAN is an explicit lab boundary, equivalent in transport protection to the existing node exporter.

Prometheus on `mgmt-01` scrapes the active MGR every 15 seconds with `honor_labels: true`, following the upstream MGR documentation. Keep the existing node, backup, and UPS jobs and alerts unchanged. Write the reviewed listener before initial module enablement. Disable MGR response caching and set the stale-cache policy to `fail`, so collection failures do not replay stale healthy data. A 60-second `timestamp(up{job="ceph"})` predicate gates dashboard panels at query time, including failed-scrape and target-removal cases, while alerts also require the core `ceph_health_status` series rather than accepting an empty successful scrape.

Add one provisioned **Ceph health** Grafana dashboard covering cluster health, MON quorum, OSD up/in state, raw and pool capacity, latency, and recovery activity. Add low-noise alerts for degraded health, down OSDs, high capacity, stale/missing telemetry, and unexpected daemon versions. Do not alert on the documented single-MON/MGR configuration merely because it exists.

## Alternatives and tradeoffs

- A privileged custom textfile collector would avoid a listener but require privileged Ceph commands, custom parsing, and incomplete cluster coverage.
- cephadm's full monitoring stack would duplicate Prometheus/Grafana and change the existing operational model.
- Direct MGR metrics provide supported cluster-level coverage with less custom code. The tradeoff is one read-only HTTP listener on the management VLAN and a dependency on the active MGR.

## Constraints and safety

- No RBD pool/client changes. The issue's #96 dependency is administrative, not technical for this integration.
- No Ceph outage, OSD stop, power event, or destructive disk operation is needed for validation.
- Use promtool synthetic fixtures for alert timing and recovery before inspecting live metrics.
- Do not expose Wi-Fi/LAN administration or add credentials to metrics, logs, dashboards, or documentation.
- Keep the existing backup and UPS behavior intact.

## Validation

Validate rendered Ansible configuration and dashboard JSON, run all role tests and production lint, apply only the reviewed management/Ceph scope, and verify the MGR listener, Prometheus scrape, dashboard queries, loaded alerts, and quiet healthy state. Any broader audit failure must be reported separately rather than hidden.
