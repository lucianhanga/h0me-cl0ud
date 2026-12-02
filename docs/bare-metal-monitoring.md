# Bare-metal host monitoring

The current monitoring baseline collects operating-system and hardware-adjacent metrics from every current bare-metal host before that host is specialized for management, compute, or Ceph services. It has been deployed and verified on `mgmt-01`, `cmp-01`, and `ceph-01`.

This is a metrics pipeline, not a centralized logging, tracing, alerting, or highly available observability system.

The verified deployment uses node exporter `1.7.0-1ubuntu0.3` and Prometheus `2.45.3+ds-2ubuntu0.3`. The [release manifest](../releases/manifest.yml) records these versions and their deployment hosts in `cloud-2026.12.1`.

## Architecture and data flow

```text
mgmt-01  -- node exporter :9100 --+
cmp-01   -- node exporter :9100 --+--> Prometheus on mgmt-01 :9090
ceph-01  -- node exporter :9100 --+    scrapes every 15 seconds
```

- The `node_exporter` Ansible role installs Ubuntu's `prometheus-node-exporter` package on every host in the inventory's `current` group. The exporter listens on TCP port `9100` and exposes host metrics over HTTP.
- The `prometheus` Ansible role installs Prometheus on hosts in `management:&current`. Currently that is only `mgmt-01`. Prometheus listens on TCP port `9090` and scrapes every current host under the `node` job.
- `playbooks/site.yml` applies the common baseline first, then node exporter, then Prometheus. Inventory changes therefore control both host onboarding and scrape membership.
- Planned hosts are neither contacted by the playbooks nor included as scrape targets. They become eligible only after an intentional inventory transition to `current`.

Prometheus records time-series data for CPU, memory, load, filesystems, disks, network interfaces, and other host state. The exact available series depend on the enabled collectors and host hardware.

The monitoring tools complement each other:

| Tool | Purpose |
| --- | --- |
| Prometheus and node exporter | Continuous time-series collection and PromQL queries |
| `h0me-host health HOST` | On-demand operator summary, including SMART/NVMe and sensor output |
| `sysstat` | Local historical system-activity collection |
| `journald` | Local persistent service and system logs |

The baseline does not yet add Ceph, OpenStack, application, or virtual-machine-specific exporters.

## Apply or update monitoring

Run these commands from the `ansible/` directory. Use one current host as the canary before expanding to all current hosts:

```bash
./h0me-host site cmp-01
./h0me-host site all
```

For subsequent convergence after a reviewed configuration change, apply `site all` again. Do not use `apply all`: that action installs only the common baseline and omits the monitoring roles.

The wrapper targets only current inventory hosts. See the [Ansible operations guide](../ansible/README.md) for prerequisites, private-key configuration, and lower-level playbook commands.

## Verify the result

### 1. Run the read-only host audit

```bash
./h0me-host audit all
```

Every current host must pass without unreachable or failed tasks. The audit checks the common baseline, node-exporter package and service, exporter HTTP endpoint, effective journald and reboot settings, and the assigned cloud release. It does not change host configuration.

After a reviewed change to the inventory's `cloud_release`, first run `./h0me-host apply all` to update the host release records. The audit intentionally reports a stale record until the hosts have converged.

### 2. Check exporter and Prometheus endpoints

```bash
curl -fsS http://192.168.1.202:9100/metrics >/dev/null
curl -fsS http://192.168.1.204:9100/metrics >/dev/null
curl -fsS http://192.168.1.208:9100/metrics >/dev/null
curl -fsS http://192.168.1.208:9090/-/ready
```

These checks prove that the endpoints respond. They do not replace checking Prometheus's scrape health.

### 3. Check every Prometheus scrape target

Open **http://192.168.1.208:9090/classic/targets** and confirm that all three `node` targets are `UP`.

The installed Prometheus 2.45 package serves the classic targets page at `/classic/targets`; `/targets` returns 404 on this deployment. For scripts, use the API instead of scraping the HTML UI:

```bash
curl -fsS http://192.168.1.208:9090/api/v1/targets |
  jq -r '.data.activeTargets[] | select(.labels.job == "node") | "\(.labels.instance) \(.health)"'
```

The output must contain `192.168.1.202:9100`, `192.168.1.204:9100`, and `192.168.1.208:9100`, each marked `up`. No planned-host address should appear.

### 4. Confirm useful metrics are being stored

Use the Prometheus query interface or API with queries such as:

- `up{job="node"}` — scrape health for each host;
- `node_cpu_seconds_total` — CPU time by core and mode;
- `node_memory_MemAvailable_bytes` — available memory;
- `node_filesystem_avail_bytes` — filesystem capacity; and
- `node_network_receive_bytes_total` — received network traffic.

For example, this API query returns one current `up` value per scrape target:

```bash
curl -fsS --get --data-urlencode 'query=up{job="node"}' \
  http://192.168.1.208:9090/api/v1/query |
  jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
```

All current instances must have the value `1`.

## Current limitations and security boundary

- Prometheus runs only on `mgmt-01`. Its loss interrupts central metric collection and access to stored metrics; this is not a highly available deployment.
- Node exporter and Prometheus currently listen without authentication or TLS. Their endpoints reveal detailed host information and must remain on the trusted laboratory network. Do not expose them to the internet.
- The initial configuration uses Ubuntu package defaults except for the rendered scrape configuration. Retention, capacity, remote storage, and long-term backup policies remain separate design work.
- Metrics do not replace logs, backups, security monitoring, or recovery testing.
- Grafana dashboards, alert rules, and Alertmanager routing are tracked separately in [issue #45](https://github.com/lucianhanga/h0me-cl0ud/issues/45).

## Add a host to monitoring

1. Complete its provisioning and SSH verification.
2. Assign its role and topology in `ansible/inventory/hosts.yml`, initially retaining `planned` status until it is ready.
3. Move the host to `current` through a reviewed inventory change.
4. Run `./h0me-host site HOSTNAME`, then `./h0me-host audit HOSTNAME`.
5. Confirm that its exporter appears as an `UP` target in Prometheus and returns representative metrics.

A management-role host in `current` also receives the existing independent Prometheus configuration. This does not automatically create a clustered or highly available monitoring system.
