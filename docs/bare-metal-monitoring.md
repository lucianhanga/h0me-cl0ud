# Bare-metal host monitoring

The current monitoring baseline collects operating-system and hardware-adjacent metrics from every current bare-metal host before that host is specialized for management, compute, or Ceph services. It has been deployed and verified on `mgmt-01`, `cmp-01`, and `ceph-01`.

This is a metrics pipeline, not a centralized logging, tracing, alerting, or highly available observability system.

The verified deployment uses node exporter `1.7.0-1ubuntu0.3`, Prometheus `2.45.3+ds-2ubuntu0.3`, and Grafana OSS `13.3.2`. The [release manifest](../releases/manifest.yml) records versions and deployment hosts for the current cloud release.

## Architecture and data flow

```text
mgmt-01  -- node exporter :9100 --+
cmp-01   -- node exporter :9100 --+--> Prometheus  127.0.0.1:9090
ceph-01  -- node exporter :9100 --+       |              ^
                                         v              |
                                    Grafana    127.0.0.1:3000

Operator laptop -- SSH local forwarding --> Prometheus and Grafana on mgmt-01
```

- The `node_exporter` Ansible role installs Ubuntu's `prometheus-node-exporter` package on every host in the inventory's `current` group. The exporter listens on TCP port `9100` and exposes host metrics over HTTP.
- The `prometheus` Ansible role installs Prometheus on hosts in `management:&current`. Currently that is only `mgmt-01`. Prometheus scrapes every current host under the `node` job every 15 seconds and adds `hostname`, `role`, `region`, and `availability_zone` labels from inventory.
- The `grafana` role installs Grafana OSS on `management:&current` after Prometheus. Grafana queries `http://127.0.0.1:9090` and visualizes the same inventory labels.
- Prometheus listens on `127.0.0.1:9090` and Grafana on `127.0.0.1:3000`. Their browser interfaces are not exposed on the LAN; operators reach them through SSH local port forwarding.
- `playbooks/site.yml` applies the common baseline first, then node exporter, Prometheus, and Grafana. Inventory changes therefore control host onboarding, scrape membership, labels, and dashboard variables.
- Planned hosts are neither contacted by the playbooks nor included as scrape targets. They become eligible only after an intentional inventory transition to `current`.

Prometheus records time-series data for CPU, memory, load, filesystems, disks, network interfaces, and other host state. The exact available series depend on the enabled collectors and host hardware.

The monitoring tools complement each other:

| Tool | Purpose |
| --- | --- |
| Prometheus and node exporter | Continuous time-series collection and PromQL queries |
| Grafana | Provisioned dashboards and interactive exploration through the Prometheus data source |
| `h0me-host health HOST` | On-demand operator summary, including SMART/NVMe and sensor output |
| `sysstat` | Local historical system-activity collection |
| `journald` | Local persistent service and system logs |

The baseline does not yet add Ceph, OpenStack, application, or virtual-machine-specific exporters.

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

Every current host must pass without unreachable or failed tasks. The audit checks the common baseline, node-exporter package and service, exporter HTTP endpoint, effective journald and reboot settings, and the assigned cloud release. On `mgmt-01` it also checks local Prometheus readiness and labels, local Grafana health and authentication, loopback listeners, provisioned resources, and Grafana-to-Prometheus queries. It does not change host configuration.

After a reviewed change to the inventory's `cloud_release`, first run `./h0me-host apply all` to update the host release records. The audit intentionally reports a stale record until the hosts have converged.

### 2. Check the exporter endpoints

```bash
curl -fsS http://192.168.1.202:9100/metrics >/dev/null
curl -fsS http://192.168.1.204:9100/metrics >/dev/null
curl -fsS http://192.168.1.208:9100/metrics >/dev/null
```

These checks prove that the exporters respond. They do not replace checking Prometheus's scrape health.

### 3. Forward the management interfaces through SSH

Run this shortcut from the `ansible/` directory and keep the session open while using the browser interfaces:

```bash
./h0me-host tunnel
```

The wrapper defaults to `mgmt-01`, reads its address from inventory, and opens forwarding-only SSH connections for both services using the configured private key. `./h0me-host tunnel HOSTNAME` selects another current management host; non-management, unknown, and planned hosts are rejected. Both destination `127.0.0.1` addresses are evaluated on the management host; the matching browser addresses below are evaluated on your laptop. Direct access to `192.168.1.208:9090` or port `3000` is intentionally unavailable. Press Ctrl+C to close both tunnels.

### 4. Check every Prometheus scrape target

Open **http://localhost:9090/classic/targets** and confirm that all three `node` targets are `UP`. The installed Prometheus 2.45 package returns 404 at `/targets`; use the classic UI path or the API.

```bash
curl -fsS http://localhost:9090/api/v1/targets |
  jq -r '.data.activeTargets[] | select(.labels.job == "node") | "\(.labels.hostname) \(.labels.role) \(.labels.region) \(.labels.availability_zone) \(.health)"'
```

The output must contain `mgmt-01`, `cmp-01`, and `ceph-01` with their inventory roles, regions, and zones, each marked `up`. No planned hostname should appear.

For a PromQL check, this query returns one current `up` value per scrape target:

```bash
curl -fsS --get --data-urlencode 'query=up{job="node"}' \
  http://localhost:9090/api/v1/query |
  jq -r '.data.result[] | "\(.metric.hostname) \(.value[1])"'
```

All current hostnames must have the value `1`.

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
- disk and network throughput; and
- clock offset.

For detailed diagnosis, follow the dashboard's **Resource details** link or open **Bare-metal resources** directly at **http://localhost:3000/d/h0me-bare-metal-resources/bare-metal-resources**. This second view follows the [USE method](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/) for infrastructure resources and provides:

- load per CPU core and CPU/memory/I/O pressure;
- swap usage;
- disk utilization, latency, and IOPS;
- network errors and drops;
- hardware temperatures;
- clock synchronization; and
- common and management-specific service health.

The **Host overview** link returns to the first dashboard. Links preserve the selected time range and host, region, and zone variables. The resource dashboard queries only metrics verified on the current hosts; missing role-specific services are expected rather than shown as failures.

Grafana health is available at `http://localhost:3000/api/health`. Its Prometheus data source uses `http://127.0.0.1:9090` on `mgmt-01`, not on the operator laptop.

The dashboards and data source are owned by Ansible file provisioning. UI edits are disabled; change the dashboard JSON in `ansible/roles/grafana/files/` or the provisioning templates through Git and apply `site mgmt-01` again.

## Current limitations and security boundary

- Prometheus and Grafana run only on `mgmt-01`. Losing that host interrupts central collection, dashboards, and access to stored metrics; this is not a highly available deployment.
- Prometheus and Grafana listen only on loopback and require SSH forwarding for browser access. Grafana rejects anonymous access and self-registration, and its generated admin password and encryption key remain in its protected host configuration. No credential is stored in Git.
- Node exporters listen without authentication or TLS on the trusted laboratory network. Their endpoints reveal detailed host information. Do not expose them to the internet; restrict them to the management host when the firewall design is implemented.
- Retention, capacity, remote storage, Grafana database backup, and long-term metric backup policies remain separate design work.
- Metrics and dashboards do not replace logs, backups, security monitoring, or recovery testing.
- Alert rules and Alertmanager routing remain the following increment of [issue #45](https://github.com/lucianhanga/h0me-cl0ud/issues/45). Future logs and traces should use separate backends such as Loki and Tempo with matching host, role, region, and zone labels; Grafana alone does not store those signals.

## Add a host to monitoring

1. Complete its provisioning and SSH verification.
2. Assign its role and topology in `ansible/inventory/hosts.yml`, initially retaining `planned` status until it is ready.
3. Move the host to `current` through a reviewed inventory change.
4. Run `./h0me-host site HOSTNAME`, then `./h0me-host audit HOSTNAME`.
5. Confirm that its exporter appears as an `UP` target in Prometheus and returns representative metrics.

A management-role host in `current` also receives the existing independent Prometheus configuration. This does not automatically create a clustered or highly available monitoring system.
