# Bare-metal resource dashboard design

## Intent

Add a second, focused Grafana dashboard for diagnosing resource saturation and hardware/network health without overcrowding the existing **Bare-metal hosts** overview. Follow Grafana's USE method—utilization, saturation, and errors—and link the dashboards for directed drill-down. See [Grafana dashboard best practices](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/).

## Approaches

1. **Separate linked resource dashboard — selected.** It preserves the overview's readability, follows the general-to-specific progression, and provides deeper diagnostics only when needed.
2. **Expand the existing dashboard.** Rejected because adding many detailed panels to the overview increases cognitive load.
3. **Import a large community dashboard.** Rejected because the current inventory, labels, security model, and verified metric coverage are better served by a small owned dashboard.

## Dashboard content

Create **Bare-metal resources** with stable UID `h0me-bare-metal-resources`, the existing host/region/zone selectors, a 30-second refresh, and six-hour default range. Use meaningful units, descriptions, and no stacked series.

Panels:

1. Load per CPU core, with 1/5/15-minute load normalized by each host's core count.
2. CPU, memory, and I/O pressure-stall percentages.
3. Swap bytes used.
4. Disk utilization percentage from I/O time.
5. Read and write disk latency in seconds per operation.
6. Read and write disk IOPS.
7. Network receive/transmit error and drop rates.
8. Hardware temperatures by host, chip, and sensor.
9. Clock synchronization status with explicit synchronized/not-synchronized mappings.
10. Active-state health for core host services and the management-only Prometheus/Grafana units.

Add a **Resource details** link from the overview and a **Host overview** link back, preserving time and variable selections.

## Constraints

- Use only metrics confirmed to return data on all relevant current hosts.
- Do not add process-running/blocked panels; those metrics are absent in this deployment.
- Do not claim SMART monitoring: the current exporter configuration does not provide it as a dashboard metric.
- Keep dashboard JSON provisioned and UI edits disabled. No host, role, release, or credential changes are required for this increment.
- This is additional visualization work under #45, not the alert increment.

## Verification

- Parse both dashboard JSON files and require stable UIDs and reciprocal links.
- Require all ten resource panels and selector variables in every query.
- Apply only to `mgmt-01` and require zero changes on the following run.
- Verify the new dashboard through the authenticated Grafana API.
- Execute every new PromQL expression against live Prometheus and require data for all applicable current hosts; excluded-host variants must return no data.
- Update the monitoring guide and PR #48 without closing the remaining alert work.
