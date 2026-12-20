# Bare-metal host monitoring

The current monitoring baseline collects operating-system and hardware-adjacent metrics from every current bare-metal host before that host is specialized for management, compute, or Ceph services. It has been deployed and verified on `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03`. Ceph also provides a separate native management web interface through SSH forwarding; it uses the same three-host MGR control plane but is not an independent monitoring stack.

This baseline provides metrics, dashboards, and internal alert routing. It is not centralized logging, tracing, external notification delivery, or a highly available observability system.

The verified deployment uses node exporter `1.7.0-1ubuntu0.3`, Prometheus `2.45.3+ds-2ubuntu0.3`, Alertmanager `0.26.0+ds-1ubuntu0.3`, and Grafana OSS `13.3.2`. The [release manifest](../releases/manifest.yml) records versions and deployment hosts for the current cloud release.

## Architecture and data flow

![Bare-metal monitoring data flow: node exporter on mgmt-01, cmp-01, ceph-01, ceph-02, and ceph-03 feeds Prometheus on mgmt-01; Prometheus serves Grafana and sends alerts to Alertmanager, while the operator reaches the loopback-only interfaces through SSH local forwarding.](images/monitoring-data-flow.svg)

- The `node_exporter` Ansible role installs Ubuntu's `prometheus-node-exporter` package on every host in the inventory's `current` group. The exporter listens on TCP port `9100` and exposes host metrics over HTTP.
- The `prometheus` Ansible role installs Prometheus on hosts in `management:&current`. Currently that is only `mgmt-01`. Prometheus scrapes every current host under the `node` job every 15 seconds and adds `hostname`, `role`, `region`, and `availability_zone` labels from inventory.
- The `ceph` role enables Ceph's supported MGR `prometheus` module on `ceph-01`, `ceph-02`, and `ceph-03`. They expose read-only cluster metrics at `192.168.10.13:9283`, `192.168.10.14:9283`, and `192.168.10.15:9283` on the management VLAN. Prometheus scrapes all three endpoints under one `ceph` job every 15 seconds with `honor_labels: true`; only the active MGR supplies cluster metrics. These metric endpoints expose no administrative API or keyring. The separately SSH-forwarded native Ceph dashboard is a management interface, not a second monitoring stack, and no duplicate cephadm monitoring stack is deployed.
- The `alertmanager` role installs Alertmanager on current management hosts. Prometheus sends grouped alerts to `http://127.0.0.1:9093`; the `null` receiver intentionally sends no external notifications.
- The `grafana` role installs Grafana OSS on `management:&current` after Prometheus and Alertmanager. Grafana queries Prometheus at `http://127.0.0.1:9090` and Alertmanager at `http://127.0.0.1:9093` and visualizes the same inventory labels.
- Prometheus listens on `127.0.0.1:9090`, Grafana on `127.0.0.1:3000`, and Alertmanager on `127.0.0.1:9093`. Their browser interfaces are not exposed on the LAN; operators reach them through SSH local port forwarding.
- `playbooks/site.yml` applies the common baseline first, then node exporter, Prometheus, Alertmanager, and Grafana. Inventory changes therefore control host onboarding, scrape membership, labels, and dashboard variables.
- Planned hosts are neither contacted by the playbooks nor included as scrape targets. They become eligible only after an intentional inventory transition to `current`.

Prometheus records time-series data for CPU, memory, load, filesystems, disks, network interfaces, and other host state. The exact available series depend on the enabled collectors and host hardware.

The monitoring tools complement each other:

| Tool | Purpose |
| --- | --- |
| Prometheus and node exporter | Continuous time-series collection and PromQL queries |
| Grafana | Provisioned dashboards and interactive exploration through the Prometheus data source |
| Alertmanager | Alert grouping, active/resolved state, and silences without external notification delivery |
| `h0me-host health HOST` | On-demand operator summary, including SMART/NVMe and sensor output |
| `sysstat` | Local historical system-activity collection |
| `journald` | Local persistent service and system logs |

The baseline does not yet add OpenStack, application, or virtual-machine-specific exporters. Ceph cluster telemetry comes from the MGR module described above rather than a custom privileged collector.

## Apply or update monitoring

Run these commands from the `ansible/` directory. Use the management host as the canary for monitoring-server changes before expanding to all current hosts:

```bash
./h0me-host site mgmt-01
./h0me-host site all
```

For subsequent convergence after a reviewed configuration change, apply `site all` again. Do not use `apply all`: that action installs only the common baseline and omits the monitoring roles.

The wrapper targets only current inventory hosts. See the [Ansible operations guide](../ansible/README.md) for prerequisites, private-key configuration, and lower-level playbook commands.

## Verify the result

### 1. Run the read-only host audit

```bash
./h0me-host audit all
```

Every current host must pass without unreachable or failed tasks. The audit checks the common baseline, node-exporter package and service, exporter HTTP endpoint, effective journald and reboot settings, assigned cloud release, health-metrics timer, generated metric file, and textfile export. On `mgmt-01` it also checks local Prometheus readiness, target labels, alert rules and synthetic tests, host-health freshness, local Grafana health and authentication, loopback listeners, all seven provisioned dashboards, and Grafana-to-Prometheus queries. When Ceph observability is enabled, it requires every configured `ceph` target, at least one fresh active core-health sample, and all seven core Ceph alert rules. With object storage enabled, it also requires the two object-service alert types, exact fresh hot/cold quotas, and fresh metadata from every RGW host. The object audit validates the complete RGW service/daemon set, committed zonegroup classes and local zone mapping, exact management-only listeners, and CA-verified HTTPS on every current endpoint. It does not change host configuration.

After a reviewed change to the inventory's `cloud_release`, first run `./h0me-host apply all` to update the host release records. The audit intentionally reports a stale record until the hosts have converged.

### 2. Check the exporter endpoints

```bash
curl -fsS http://192.168.1.202:9100/metrics >/dev/null
curl -fsS http://192.168.1.204:9100/metrics >/dev/null
curl -fsS http://192.168.1.205:9100/metrics >/dev/null
curl -fsS http://192.168.1.207:9100/metrics >/dev/null
curl -fsS http://192.168.1.208:9100/metrics >/dev/null
```

These checks prove that the exporters respond. They do not replace checking Prometheus's scrape health.

### 3. Forward the management interfaces through SSH

Run this shortcut from the `ansible/` directory and keep the session open while using the browser interfaces:

```bash
./h0me-host tunnel
```

The wrapper defaults to `mgmt-01`, reads its address from inventory, and opens forwarding-only SSH connections for Grafana, Prometheus, and Alertmanager using the configured private key. `./h0me-host tunnel HOSTNAME` selects another current management host; non-management, unknown, and planned hosts are rejected. All destination `127.0.0.1` addresses are evaluated on the management host; the matching browser addresses below are evaluated on your laptop. Direct access to ports `3000`, `9090`, and `9093` on `192.168.1.208` is intentionally unavailable. Press Ctrl+C to close all tunnels.

The native Ceph dashboard uses a separate `./h0me-host dashboard HOST` tunnel and **https://localhost:8443**. It complements this Grafana interface for Ceph management; it does not create another Prometheus/Grafana stack. See [Ceph dashboard access and recovery](ceph-cluster.md#native-ceph-dashboard) for credentials, the self-signed certificate/localhost-SAN limitation, standby HTTP 503 handling, and manual alternate-host recovery.

### 4. Check every Prometheus scrape target

Open **http://localhost:9090/classic/targets** and confirm that all five current `node` targets are `UP`. The installed Prometheus 2.45 package returns 404 at `/targets`; use the classic UI path or the API.

```bash
curl -fsS http://localhost:9090/api/v1/targets |
  jq -r '.data.activeTargets[] | select(.labels.job == "node") | "\(.labels.hostname) \(.labels.role) \(.labels.region) \(.labels.availability_zone) \(.health)"'
```

The output must contain `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03` with their inventory roles, regions, and zones, each marked `up`. No planned hostname should appear.

For a PromQL check, this query returns one current `up` value per scrape target:

```bash
curl -fsS --get --data-urlencode 'query=up{job="node"}' \
  http://localhost:9090/api/v1/query |
  jq -r '.data.result[] | "\(.metric.hostname) \(.value[1])"'
```

All current hostnames must have the value `1`. The `ceph` job must additionally contain `ceph-01`, `ceph-02`, and `ceph-03`, all marked `up`, with at least one fresh `ceph_health_status` sample from the active manager. Empty cluster-series responses from standby managers are expected and must not be treated as failed scrapes.

### 5. Open the bare-metal Grafana dashboard

Open **http://localhost:3000**. Sign in as `admin` with the initial password retained in the management host's protected configuration. Retrieve it only through an SSH session and do not paste it into tickets, logs, or Git:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  "sudo sed -n 's/^admin_password = //p' /etc/grafana/grafana.ini"
```

In the **Bare metal** folder, open **Bare-metal hosts**. The dashboard provides:

- host, region, and availability-zone selectors;
- scrape availability and uptime;
- CPU and memory utilization;
- root filesystem space and inode utilization;
- disk and network throughput;
- clock offset;
- a red/green host-availability state timeline;
- availability percentage, approximate downtime, and observed nines over the selected range; and
- instant boot uptime and reboot counts from `node_boot_time_seconds`.

For detailed diagnosis, follow the dashboard's **Resource details** link or open **Bare-metal resources** directly at **http://localhost:3000/d/h0me-bare-metal-resources/bare-metal-resources**. This second view follows the [USE method](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/) for infrastructure resources and provides:

- load per CPU core and CPU/memory/I/O pressure;
- swap usage;
- disk utilization, latency, and IOPS;
- network errors and drops;
- hardware temperatures;
- clock synchronization;
- common and management-specific service health;
- SMART disk health;
- reboot-required status;
- pending package updates; and
- host-health collector age.

The **Host overview** link returns to the first dashboard. Links preserve the selected time range and host, region, and zone variables. The resource dashboard queries only metrics verified on the current hosts; missing role-specific services are expected rather than shown as failures.

Grafana health is available at `http://localhost:3000/api/health`. Its Prometheus data source uses `http://127.0.0.1:9090` on `mgmt-01`, not on the operator laptop.

The dashboards and data source are owned by Ansible file provisioning. UI edits are disabled; change the dashboard JSON in `ansible/roles/grafana/files/` or the provisioning templates through Git and apply `site mgmt-01` again.

## Current Grafana coverage

All seven provisioned dashboards are in the **Bare metal** folder and are managed from version-controlled JSON. The current coverage is:

| Dashboard | What it shows |
| --- | --- |
| **Cloud health** | Slim cloud-status badges, active alert instances, inventory-complete collapsible host rows with managed-service and resource badges, and declared cloud/component versions |
| **Bare-metal hosts** | CPU, memory, root space/inodes, disk and network throughput, clock offset, instant uptime, availability history, selected-range availability, downtime, observed nines, and reboot count |
| **Bare-metal resources** | Load, pressure stalls, swap, disk utilization/latency/IOPS, network errors/drops, hardware temperatures, clock synchronization, service health, SMART, reboot/update state, and health-collector age |
| **Backup health** | Local and Azure recovery-point age, attempt state, recovery-point size, attempt duration, firing backup alerts, and age/result history |
| **UPS power health** | Utility/battery/low-battery state, charge, estimated runtime, load, supported real power, collection age, and voltage/frequency/power-state history |
| **Ceph health** | Overall cluster health, scrape freshness, MON quorum, OSD up/in/down/out state, raw and pool capacity, per-OSD apply/commit latency, recovering PGs, active health-check history, named hot/cold object quotas and usage, and RGW daemon inventory |
| **Node Exporter Full** | Pinned revision 42 with deep single-host CPU, memory, process, timing, systemd, filesystem, storage, network, socket, and node-exporter diagnostics |

**Cloud health** is the executive starting point. Its **Active alerts** panel shows current firing and pending instances with evaluated hostnames and summaries, rather than raw annotation templates from the rule-management screen. Open **Bare-metal hosts** for availability and utilization, **Bare-metal resources** for hardware and collector diagnosis, **Backup health** for recovery-point freshness, **Ceph health** at **http://localhost:3000/d/h0me-ceph-health/ceph-health** for cluster state, and **Node Exporter Full** for deep single-host troubleshooting.

### Live dashboard examples

These screenshots are examples captured from the provisioned dashboards; live values and active alerts change over time.

**Cloud health** provides the executive summary and links into host details. The **Issues requiring attention** section follows the status badges, with collapsed host and component sections below.

<a href="images/grafana-cloud-health-screenshot.png">
  <img src="images/grafana-cloud-health-screenshot.png" alt="Cloud health dashboard showing five hosts up, critical and warning badges, current availability, maintenance indicators, active alerts, and collapsed sections for all five hosts and declared component versions." width="560">
</a>

Expanding a host reveals its availability, active-alert count, managed active units, failed-unit state, and resource badges. Zero counts are emitted only for currently scrapeable hosts; missing telemetry remains NO DATA.

<a href="images/grafana-cloud-host-drilldown-screenshot.png">
  <img src="images/grafana-cloud-host-drilldown-screenshot.png" alt="Expanded Cloud health host rows showing host availability, per-host alert counts, active managed-service badges, failed-service state, and CPU, memory, and root-filesystem gauges." width="560">
</a>

Every content panel provides information (`i`) help describing the signal and its limitations. Hover or focus the panel's information control to reveal the description.

<a href="images/grafana-panel-information-screenshot.png">
  <img src="images/grafana-panel-information-screenshot.png" alt="Cloud health Hosts UP panel with its information tooltip open, explaining that the value counts current hosts with successful node-exporter scrapes." width="560">
</a>

Expanding an alert rule and then an instance exposes its current state, host labels, and evaluated annotations without relying on the raw rule template.

<a href="images/grafana-active-alerts-screenshot.png">
  <img src="images/grafana-active-alerts-screenshot.png" alt="Cloud health Active alerts panel with an expanded HostServiceFailed instance and its evaluated host, role, service, severity, and state labels." width="560">
</a>

**Bare-metal hosts** combines host availability with current and historical utilization.

<a href="images/grafana-bare-metal-hosts-screenshot.png">
  <img src="images/grafana-bare-metal-hosts-screenshot.png" alt="Bare-metal hosts dashboard with all five hosts up and CPU, memory, root filesystem, and inode utilization history." width="560">
</a>

**Bare-metal resources** exposes lower-level resource pressure, disk, and device behavior for diagnosis.

<a href="images/grafana-bare-metal-resources-screenshot.png">
  <img src="images/grafana-bare-metal-resources-screenshot.png" alt="Bare-metal resources dashboard with per-host load, pressure stalls, swap, disk utilization, latency, and IOPS." width="560">
</a>

**Backup health** makes stale or failed recovery points visible instead of treating successful backup commands as proof of freshness.

<a href="images/grafana-backup-health-screenshot.png">
  <img src="images/grafana-backup-health-screenshot.png" alt="Backup health dashboard with local and Azure recovery-point age, attempt results, recovery-point size, duration, firing alerts, and age history." width="560">
</a>

**UPS power health** exposes current utility and battery state plus telemetry freshness. Estimated runtime is explicitly an estimate, not a measured shutdown guarantee.

<a href="images/grafana-ups-health-screenshot.png">
  <img src="images/grafana-ups-health-screenshot.png" alt="UPS power health dashboard showing online utility power, battery state and charge, estimated runtime, load, collection age, real power, and voltage, frequency, and power-state history." width="560">
</a>

**Ceph health** uses the supported MGR exporters on all three Ceph hosts to show cluster, OSD, capacity, latency, and recovery state from the active manager.

<a href="images/grafana-ceph-health-screenshot.png">
  <img src="images/grafana-ceph-health-screenshot.png" alt="Ceph health dashboard showing HEALTH_OK, fresh telemetry, MON quorum, nine up/in OSDs, zero down/out OSDs, neutral-blue capacity values, and per-OSD apply/commit latency." width="560">
</a>

Only the active MGR supplies cluster telemetry. `CephScrapeFailing` identifies an individual failed target, while `CephMetricsMissing` reports the absence of fresh core health from every manager rather than treating an empty standby response as a total outage. During the supervised 2026-12-18 MGR failover, fresh core health continued from the new active ceph-03 manager without a Ceph alert; host, MON, and OSD failure scenarios remain untested. Dashboards do not provide centralized logs, external notifications, or backup recovery by themselves.

The same view also includes named hot/cold object-pool stored bytes, 25/250 GiB logical quotas, quota percentages, and per-host RGW metadata. `CephObjectPoolQuotaHigh` warns above 80% for 15 minutes. `CephRGWMetricsMissing` uses a five-minute `absent_over_time` window and requires fresh manager telemetry; it does not infer failure from idle request counters. The 2026-12-19 audit verified both alert types, exact quotas, and all three RGW metadata series without filling a pool or stopping a daemon.

## Dashboard hierarchy and executive cloud health

Use the linked hierarchy for progressively deeper diagnosis:

![Grafana dashboard hierarchy from Cloud health through Bare-metal hosts and Bare-metal resources to Node Exporter Full, moving from executive health tiles to deep single-host diagnostics.](images/dashboard-hierarchy.svg)

### Cloud health

Open **http://localhost:3000/d/h0me-cloud-health/cloud-health** for the executive view. It uses essential badges rather than an arbitrary composite score and progresses from general to specific through four sections:

1. **Cloud status** shows hosts UP, total hosts, current availability, critical/warning alerts, disk/reboot/update indicators, active monitoring services, and the declared cloud release. Alert/problem badges return numeric zero instead of disappearing when everything is healthy. The release badge is a declared target, not proof of host convergence.
2. **Issues requiring attention** lists firing and pending alert instances with evaluated hostnames and summaries. Firing means the configured alert duration has elapsed; pending is still within that delay.
3. **Hosts and managed services** provides a collapsed row for every inventory-current host, synchronized to the reviewed inventory even if no `up` series exists. Expand a hostname to reveal UP/DOWN or **NO DATA**, firing alerts, active managed services, all failed systemd units, and CPU/memory/root-filesystem badges. Active-service badges cover persistent managed units and collection timers; oneshot collectors are represented by their timers and result/freshness metrics rather than being marked down for normal inactivity. Active systemd state does not prove application correctness. Ceph application health remains in **Ceph health**, where empty standby-manager cluster series are expected.
4. **Managed components and declared versions** lists all manifest components, lifecycle states, versions, and declared deployment scopes in a collapsed table. These values come from `releases/manifest.yml`; they are not live runtime-version measurements. OpenStack and Kubernetes remain planned and have no health badge.

Use **Bare-metal overview**, **Resource diagnostics**, and **Full host details** for progressively deeper diagnosis. Detail links preserve host/time context as documented below. Every provisioned dashboard has an overall description, clear section titles, and information (`i`) text for every content panel. Panel help explains the displayed signal, units or aggregation, healthy/problem meaning, missing-data behavior, and relevant limitations rather than merely repeating the title.

### Individual host details

Open **http://localhost:3000/d/h0me-node-exporter-full/node-exporter-full** for deep diagnostics. This is [Node Exporter Full](https://grafana.com/grafana/dashboards/1860-node-exporter-full/), community dashboard ID 1860, pinned at revision 42. The provisioned copy retains its panel structure and source attribution, but its **Host** selector uses the existing `hostname` label rather than raw IP:port instances.

The process collector is enabled on every current host for this view. It exposes aggregate process counts and state, never command lines or process arguments. Hardware-dependent or unavailable-collector sections can legitimately show no data; they are not converted to healthy zeroes. The current compatibility check parsed all 270 distinct template expressions successfully, with 247 returning current data after deployment.

Dashboard links preserve time. The custom dashboards provide a separate single-select **Detail host** variable for Node Exporter Full, so **Full host details** works even when the multi-select **Host** variable is set to All or several hosts. The destination's `node` variable receives `detail_hostname`; returning to the custom views maps that one host back to `hostname`. UI edits remain disabled; all dashboards are provisioned from version-controlled JSON.

## Availability history semantics

Prometheus generates one `h0me_host:availability` recording rule per current host. The normalized SLI has only host, role, region, and zone labels and evaluates every 15 seconds:

- **1 / UP** means the configured node target was scraped successfully.
- **0 / DOWN** means the scrape explicitly failed **or no `up` series existed**. An `absent()`-gated fallback produces zero only when the series is missing, avoiding duplicate samples while ensuring reboots do not disappear as uncounted gaps.

The **Host availability history** timeline and all selected-range calculations use this normalized SLI rather than raw `up`. Planned hosts have no recording rule. SLI history begins when the recording group is deployed; earlier raw samples are not backfilled.

The dashboard uses the same `$__range` for all three calculations:

```promql
availability_percent = 100 * avg_over_time(h0me_host:availability{...}[$__range])
downtime_seconds = sum_over_time((1 - h0me_host:availability{...})[$__range:15s]) * 15
nines = -log10(1 - avg_over_time(h0me_host:availability{...}[$__range]))
```

Examples for exactly 60 seconds of observed downtime:

| Window | Availability | Observed nines |
| --- | --- | --- |
| 24 hours | 99.930556% | 3.16 |
| 30 days | 99.997685% | 4.64 |

A perfect observed window can display **Perfect (observed)** or `+Inf`. That means zero downtime was observed in the selected data; it does **not** claim infinite real-world availability. Very short events are approximate at the 15-second scrape/evaluation resolution, and network or Prometheus failures can make a host unavailable even when its OS is running. This is a laboratory scrape-based SLI, not a user-facing cloud SLA or proof of application health.

**Uptime** is independent of the SLI. Both host dashboards now use instant `time() - node_boot_time_seconds` queries, so the value resets after a detected boot. **Reboots in selected range** uses `changes(node_boot_time_seconds[$__range])`; it can detect a boot-time change even when a short reboot is difficult to measure precisely through scrapes.

For an optional manual check, select `cmp-01` and a one-hour range, note uptime/downtime/nines, then follow the [Level 3 reboot procedure](#level-3--intrusive-with-host-interruption). Use `systemctl reboot`, never shutdown. After the target returns, uptime should be small, reboot count should increase, and availability/downtime/nines should reflect the observed interruption at scrape resolution. Do not perform this test on `mgmt-01` or a storage host with quorum/data-at-risk concerns.

The current Prometheus binary documents a default retention of 15 days, and Ansible now sets it explicitly with `--storage.tsdb.retention.time=15d`. The audit checks both configured and runtime retention, successful configuration reload, zero reported storage corruption, and disabled admin/lifecycle APIs. Retention is a bounded local metrics policy, not a backup or long-term archive; disaster recovery intentionally starts with fresh history as defined in [Monitoring backup and recovery](monitoring-backup-recovery.md#prometheus-history-decision).

## Host health collection

Every current host runs `/usr/local/sbin/h0me-host-metrics` after boot and every two minutes through `h0me-host-metrics.timer`. The collector writes `/var/lib/h0me-cl0ud/metrics/health.prom` using a temporary file in the same directory followed by an atomic rename, so node exporter never reads a partially written file. Node exporter enables its textfile collector on that directory.

| Metric | Meaning |
| --- | --- |
| `h0me_host_smart_healthy{device="..."}` | 1 for a recognized healthy SMART result; 0 for unhealthy or unconfirmed |
| `h0me_host_reboot_required` | 1 when `/var/run/reboot-required` exists; otherwise 0 |
| `h0me_host_pending_updates` | Packages reported by `apt-get -s upgrade` using the local APT cache |
| `h0me_host_metrics_last_run_timestamp_seconds` | Unix timestamp of the latest completed collection |

SMART collection uses smartctl's overall-health result for every detected device and supports SATA and NVMe devices. The current hosts expose SATA disks and no NVMe devices, so there is deliberately no empty NVMe-utilization panel. Device paths are runtime-local labels; no serial number, MAC address, WWN, or other sensitive hardware identifier is exported as a label.

APT simulation does not refresh package lists, install packages, or change package state. Pending-update counts therefore depend on the local cache maintained by the normal unattended-upgrades process. Collection makes no external call and does not interrupt workloads.

To request an immediate collection without waiting for the timer, run:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.202 \
  'sudo systemctl start h0me-host-metrics.service'
```

The audit requires fresh timestamps no more than 300 seconds old on every current host. The Grafana **Bare-metal resources** dashboard shows collector age, and a value above 300 seconds indicates stale data. No alert is generated merely because updates or a reboot are pending.

## Backup health visibility

The **Backup health** dashboard at http://localhost:3000/d/h0me-backup-health/backup-health shows local and Azure backup age, attempt status, recovery-point size, duration, firing-alert count, and history. It uses event-driven samples collected after each backup service and node exporter's existing textfile collector. No credential, object name, checksum, or backup content is exported.

Prometheus continuously evaluates backup age, so a stale alert can develop between backup events. See [Monitoring backup and recovery](monitoring-backup-recovery.md#operational-monitoring-and-viewing-guide) for metric definitions, exact thresholds, terminal commands, and alert-response runbooks.

## Alert rules and delivery

Prometheus loads `ansible/roles/prometheus/templates/host-alerts.yml.j2` into `/etc/prometheus/rules/host.yml` and evaluates the rules every 15 seconds. Alert annotations link to the relevant provisioned dashboard through the operator's Grafana tunnel.

| Alert | Condition | Fires after | Severity |
| --- | --- | --- | --- |
| `HostDown` | A current node-exporter target is down | 2 minutes | Critical |
| `HostMetricsMissing` | A current host has no `up` series at all | 5 minutes | Critical |
| `RootFilesystemSpaceLow` | Root filesystem utilization exceeds 85% | 15 minutes | Warning |
| `RootFilesystemInodeLow` | Root filesystem inode utilization exceeds 85% | 15 minutes | Warning |
| `ClockNotSynchronized` | The kernel clock is not synchronized | 2 minutes | Critical |
| `HostServiceFailed` | A systemd unit reports failed state | 2 minutes | Critical |
| `PrometheusScrapeFailing` | Prometheus cannot scrape its own local metrics | 2 minutes | Critical |
| `CephHealthDegraded` | A Ceph warning/error health check is active | 1 minute | Warning |
| `CephMONQuorumLost` | A MON reports quorum status zero | 1 minute | Critical |
| `CephOSDDown` | An OSD reports up state zero | 5 minutes | Critical |
| `CephCapacityHigh` | Raw Ceph utilization exceeds 80% | 15 minutes | Warning |
| `CephScrapeFailing` | Any configured MGR scrape is failing | 2 minutes | Critical |
| `CephMetricsMissing` | No Ceph `up` series exists, or no active manager supplies core `ceph_health_status` | 5 minutes | Critical |
| `CephUnexpectedDaemonVersion` | An OSD version does not contain the declared Ceph release | 15 minutes | Warning |
| `CephObjectPoolQuotaHigh` | A hot/cold object-data pool exceeds 80% of its logical quota | 15 minutes | Warning |
| `CephRGWMetricsMissing` | A current Ceph host has supplied no RGW metadata for five minutes while manager telemetry is fresh | Five-minute absence window | Critical |
| `MonitoringBackupFailed` | A local/offsite backup attempt is unsuccessful | 15 minutes | Warning |
| `MonitoringBackupStale` | A local/offsite last success exceeds 25 hours | 30 minutes beyond the threshold | Critical |
| `MonitoringBackupMetricsMissing` | A management target has no backup samples | 30 minutes | Warning |

`HostMetricsMissing` is generated separately for each current host using `absent()`. This catches a newly admitted host that has never produced an `up` series. Planned hosts are not included.

Alertmanager groups alerts by `alertname` and `hostname`, waits 30 seconds before grouping a notification, and uses a receiver named `null`. **No email, chat, webhook, or other external notification is sent.** Alerts remain visible in Prometheus, Alertmanager, and Grafana. An external channel requires a separate reviewed configuration and secret-handling design.

`PrometheusScrapeFailing` detects a failed self-scrape while Prometheus is running. A completely stopped Prometheus cannot deliver an alert about itself; external black-box monitoring remains future work.

### View alerts

Start or restart the tunnel after updating the wrapper:

```bash
cd ansible
./h0me-host tunnel
```

- **Prometheus alerts:** http://localhost:9090/classic/alerts
- **Alertmanager:** http://localhost:9093
- **Grafana Alerting:** http://localhost:3000/alerting
- **Grafana Cloud health:** http://localhost:3000/d/h0me-cloud-health/cloud-health
- **Grafana Backup health:** http://localhost:3000/d/h0me-backup-health/backup-health
- **Grafana UPS power health:** http://localhost:3000/d/h0me-ups-health/ups-power-health
- **Grafana Ceph health:** http://localhost:3000/d/h0me-ceph-health/ceph-health

The **Active alerts** panel in Cloud health lists firing and pending alert instances with their evaluated hostnames, labels, and annotation summaries. It hides rules with zero instances and sorts active alerts by importance. Grafana's rule-management view displays raw annotation templates such as `{{ $labels.hostname }}`; use the Active alerts panel or expand an alert instance to see the evaluated value.

In Grafana, choose the provisioned **Alertmanager** data source to inspect alerts and manage silences. Prometheus Alertmanager contact points and notification policies are read-only in Grafana; this deployment manages them through Ansible.

## Test alerts at three levels

Use the levels in order. Level 1 is always safe. Level 2 intentionally creates a metrics outage on `cmp-01` without stopping its workloads. Level 3 intentionally interrupts the host and its workloads.

### Level 1 — nonintrusive

No host or service state is changed.

1. Run the full read-only audit:

   ```bash
   cd ansible
   ./h0me-host audit all
   ```

2. Run the synthetic alert timing and label tests on the management host:

   ```bash
   ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
     'sudo promtool test rules /etc/prometheus/tests/host-alerts.test.yml && sudo promtool test rules /etc/prometheus/tests/ceph-alerts.test.yml'
   ```

   Expected: `SUCCESS` for both suites. The tests cover pending/firing timing and labels for host downtime, clock synchronization, filesystem pressure, failed services, and all core and object-storage Ceph alerts, including quota pressure, missing telemetry, and recovery. No OSD, host, or power interruption is required.

3. Validate the deployed Prometheus and Alertmanager configuration without restarting anything:

   ```bash
   ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
     'sudo promtool check config /etc/prometheus/prometheus.yml && sudo promtool check rules /etc/prometheus/rules/host.yml && sudo amtool check-config /etc/prometheus/alertmanager.yml'
   ```

4. With the tunnel running, inspect Prometheus alerts, Alertmanager, and Grafana Alerting. On healthy hosts, no baseline alert should be firing. The Alertmanager status must show cluster `disabled`, and the configured receiver must remain `null`.

### Level 2 — intrusive without affecting workloads

This test stops **only** `prometheus-node-exporter` on `cmp-01`. Compute processes continue running, but metrics for that host are unavailable during the test. Keep Prometheus, Alertmanager, and the tunnel running on `mgmt-01`.

1. Confirm no `HostDown` alert is active, then stop the exporter:

   ```bash
   ssh -t -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.202 \
     'sudo systemctl stop prometheus-node-exporter'
   ```

2. Watch http://localhost:9090/classic/alerts. `HostDown{hostname="cmp-01"}` should become **pending**, then **firing** after approximately two minutes of failed scrapes. Allow up to three minutes including scrape and evaluation intervals.

3. Watch http://localhost:9093 and Grafana Alerting. Alertmanager should receive the alert as **active** after its grouping delay. To verify the delivery through the API:

   ```bash
   curl -fsS http://localhost:9093/api/v2/alerts |
     jq -r '.[] | select(.labels.alertname == "HostDown" and .labels.hostname == "cmp-01") | "\(.labels.hostname) \(.status.state)"'
   ```

   Expected output: `cmp-01 active`. No external notification is sent because the receiver is `null`.

4. Restore the exporter:

   ```bash
   ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.202 \
     'sudo systemctl start prometheus-node-exporter'
   ```

5. Confirm that the exporter target returns to `UP`, `HostDown` resolves, and the host audit is green:

   ```bash
   ./h0me-host audit cmp-01
   ```

Always perform the start and recovery checks even if the test is interrupted. The implementation's own Level 2 verification uses an automatic restart trap for this reason.

### Level 3 — intrusive with host interruption

> **Warning:** This interrupts `cmp-01` and every workload running on it. Drain or deliberately stop workloads first. Use **only** `systemctl reboot`. Never substitute shutdown, poweroff, or halt: the operator is remote and must be able to recover the host. Do not run this test on `mgmt-01`, which hosts monitoring, or on a Ceph host when quorum or data availability could be affected.

1. Start the tunnel and confirm Prometheus, Alertmanager, and Grafana are healthy on `mgmt-01`.
2. Reboot the compute host:

   ```bash
   ssh -t -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.202 \
     'sudo systemctl reboot'
   ```

   The SSH command is expected to disconnect during reboot.

3. Watch `HostDown{hostname="cmp-01"}` in Prometheus. If the outage lasts long enough, it becomes pending and can then fire and reach Alertmanager/Grafana. A fast reboot can recover before firing. **Do not delay recovery to force an alert.** Level 2 is the deterministic firing and Alertmanager-delivery test; Level 3 verifies reboot detection as observed plus complete recovery.
4. Wait for `cmp-01` to boot, return to SSH, and start its services. Do not assume that a successful SSH connection alone proves that metrics have recovered.
5. In **Bare-metal hosts**, select `cmp-01` and the reboot window. Confirm instant **Uptime** restarted near zero, **Reboots in selected range** increased, and **Approximate downtime** / **Observed nines** reflect the detected interruption. Very fast reboots remain approximate at scrape resolution.
6. Confirm the Prometheus target is `UP`, the alert resolves, and the host passes its audit:

   ```bash
   ./h0me-host audit cmp-01
   ```

7. Confirm any intentionally drained workloads are restored according to their own workload-recovery procedure.

Level 3 is a manual operator-approved test. It is not run by the normal audit or implementation workflow.

## Current limitations and security boundary

- Prometheus, Alertmanager, and Grafana run only on `mgmt-01`. Losing that host interrupts central collection, dashboards, alert evaluation, and alert inspection; this is not a highly available deployment.
- Prometheus, Grafana, and Alertmanager listen only on loopback and require SSH forwarding for browser access. Grafana rejects anonymous access and self-registration, and its generated admin password and encryption key remain in its protected host configuration. No credential is stored in Git.
- Node exporters listen without authentication or TLS on the trusted laboratory network. Their endpoints reveal detailed host information. Do not expose them to the internet; restrict them to the management host when the firewall design is implemented.
- The Ceph MGR metrics endpoints likewise use unauthenticated HTTP on the three Ceph hosts' management-VLAN addresses. They are read-only and expose no administrative API or keyring. Prometheus scrapes every manager so another active MGR can supply telemetry after Ceph failover; the supervised MGR-only test verified fresh ceph-03 telemetry, while host/MON/OSD failure remains untested. Scrape/missing-data alerts are detection mechanisms rather than recovery mechanisms. The native dashboard uses separate HTTPS listeners and manual SSH alternate-host recovery as documented in the Ceph guide.
- Backup retention, encrypted Azure storage, recovery verification, and backup-health monitoring are operational through epic #56. Full hardware-replacement RTO remains unmeasured, and long-term historical metrics are intentionally excluded from disaster backups. See [Monitoring backup and recovery](monitoring-backup-recovery.md) for implemented targets, security boundaries, and recovery procedures.
- Metrics and dashboards do not replace logs, backups, security monitoring, or recovery testing.
- The `null` receiver provides no external notification. Adding one requires an explicit channel choice and secret handling. A stopped monitoring host cannot notify about its own failure; external black-box monitoring remains future work.
- Future logs and traces should use separate backends such as Loki and Tempo with matching host, role, region, and zone labels; Grafana alone does not store those signals.

## Add a host to monitoring

1. Complete its provisioning and SSH verification.
2. Assign its role and topology in `ansible/inventory/hosts.yml`, initially retaining `planned` status until it is ready.
3. Move the host to `current` through a reviewed inventory change.
4. Run `./h0me-host site HOSTNAME`, then `./h0me-host audit HOSTNAME`.
5. Confirm that its exporter appears as an `UP` target in Prometheus and returns representative metrics.

A management-role host in `current` also receives the existing independent Prometheus configuration. This does not automatically create a clustered or highly available monitoring system.
