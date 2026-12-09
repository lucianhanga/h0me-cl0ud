# Host availability history and health metrics design

## Intent

Turn the existing `up` history into permanent Grafana visualizations and extend each current host's node-exporter output with useful local health state. Keep the implementation read-only with respect to workloads and avoid sensitive hardware identifiers.

## Approaches

1. **Host-local collector plus textfile export — selected.** A common-role script gathers local SMART, reboot, and update state, writes atomically, and is run by a hardened systemd service/timer. Node exporter reads the resulting file. This fits the existing bare-metal Ansible design and needs no new service exposed to the network.
2. **Dedicated hardware exporter.** A separate NVMe/SMART exporter would add deployment and security complexity without providing necessary additional data for the current hosts.
3. **Manual Grafana panels.** Rejected because the repository owns dashboard JSON and UI edits are disabled.

## Availability visualizations

Extend the existing **Bare-metal hosts** dashboard with:

- A red/green **state timeline** using `up{job="node"}` over the selected time range.
- **Availability percentage** per host using `100 * avg_over_time(up{...}[$__range])`.
- **Approximate downtime seconds** using `sum_over_time((1 - up{...})[$__range:15s]) * 15`, based on the configured 15-second scrape interval.
- **Availability transitions** using `changes(up{...}[$__range])`.

Document that a failed configured scrape produces zero, while no series produces a gap rather than an automatic red interval. Results are limited by Prometheus retention and the selected range. Availability does not prove workload health.

## Host health metrics

The common role installs `/usr/local/sbin/h0me-host-metrics` and a service/timer that runs after boot and every two minutes. It writes `/var/lib/h0me-cl0ud/metrics/health.prom` through a temporary file in the same directory followed by an atomic rename.

Metrics:

- `h0me_host_smart_healthy{device="/dev/..."}`: 1 for a recognized healthy SMART result, 0 for unhealthy or unconfirmed results. The same smartctl overall-health check supports SATA and NVMe devices.
- `h0me_host_reboot_required`: 1 when `/var/run/reboot-required` exists, otherwise 0.
- `h0me_host_pending_updates`: number of packages currently reported by `apt-get -s upgrade`; this is based on the local APT cache, not a fresh network update on every collection.
- `h0me_host_metrics_last_run_timestamp_seconds`: Unix timestamp of the latest completed collection, used to detect stale data.

The collector uses no serial numbers, MAC addresses, WWNs, or other hardware identifiers as labels. Device paths are runtime-local identifiers only. No external calls or workload changes occur. The service uses basic systemd hardening and writes only to its metrics directory.

The current three hosts expose SATA disks and no NVMe devices. Do not add an empty NVMe-utilization panel; SMART health remains generic and will cover a later NVMe device when smartctl reports it.

## Grafana and auditing

Extend **Bare-metal resources** with SMART health, reboot-required, pending-update, and collector-age panels using the existing selectors. Extend the audit with the timer, generated metric file, node-exporter textfile output, expected labels, and collector freshness.

## Verification and release

- Validate Bash, systemd units, dashboard JSON, Ansible syntax, and production lint.
- Apply one current host first, then all current hosts; require idempotence and no workload interruption.
- Verify every current host produces the expected metrics and all new PromQL expressions return finite data and honor exclusion filters.
- Run the full monitoring audit, including existing alert tests.
- Document collection timing, availability semantics, SMART/NVMe behavior, security, and limitations.
- Publish the next cloud release with common-role and host-metrics versions and updated badges. No alert or firewall behavior changes.
