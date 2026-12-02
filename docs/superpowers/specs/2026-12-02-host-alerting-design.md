# Host alerting and three-level validation design

## Intent

Complete the baseline monitoring loop with actionable Prometheus alerts, a loopback-only Alertmanager, Grafana Alertmanager integration, and repeatable operator tests. Keep notification delivery internal until an external channel is explicitly selected.

## Approved decisions

- Run Prometheus Alertmanager natively on `mgmt-01` using Ubuntu's pinned `prometheus-alertmanager` package.
- Bind Alertmanager to `127.0.0.1:9093`, disable its cluster listener, and extend `h0me-host tunnel` to forward Grafana `3000`, Prometheus `9090`, and Alertmanager `9093`.
- Use an Alertmanager receiver named `null` with no integrations. Prometheus delivers alerts to Alertmanager, where operators can inspect them, but no email, chat, webhook, or other external notification is sent.
- Provision a Grafana Alertmanager data source with UID `alertmanager`, implementation `prometheus`, and `handleGrafanaManagedAlerts: false`.
- Keep alerts few and actionable, following [Prometheus alerting practices](https://prometheus.io/docs/practices/alerting/) and linking them to the provisioned dashboards.

## Alert rules

Create `/etc/prometheus/rules/host.yml` from inventory-aware Ansible configuration:

- `HostDown`: a current `node` target has been down for two minutes; critical.
- `HostMetricsMissing`: a current host has no `up` series for five minutes; critical; generated per current host using `absent()` so a newly admitted host cannot fail silently.
- `RootFilesystemSpaceLow`: root filesystem utilization exceeds 85% for 15 minutes; warning.
- `RootFilesystemInodeLow`: root filesystem inode utilization exceeds 85% for 15 minutes; warning.
- `ClockNotSynchronized`: `node_timex_sync_status` is zero for two minutes; critical.
- `HostServiceFailed`: a systemd unit has `state="failed"` for two minutes; critical.
- `PrometheusScrapeFailing`: the local Prometheus self-scrape has been down for two minutes; critical. This detects scrape failure while Prometheus is running; a completely stopped Prometheus cannot deliver its own alert, so external black-box monitoring remains future work.

Prometheus loads `/etc/prometheus/rules/*.yml`, sends alerts to `127.0.0.1:9093`, and self-scrapes its loopback metrics endpoint under the `prometheus` job.

## Validation strategy

Use [Prometheus rule unit tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/) and live tests at three explicitly separated levels.

### Level 1 — nonintrusive

No service interruption and no workload effect:

- Run release, JSON/YAML, Ansible syntax/lint, and read-only audit checks.
- Run `promtool check config`, `promtool check rules`, and synthetic `promtool test rules` cases for alert timing and labels.
- Inspect Prometheus rules, Alertmanager status, and Grafana data sources.
- Confirm healthy current hosts do not fire the tested alerts and no external receiver exists.

### Level 2 — intrusive without affecting workloads

Stop only the node-exporter service on `cmp-01`; host applications continue running:

1. Stop `prometheus-node-exporter` on `cmp-01`.
2. Watch `HostDown` progress from pending to firing in Prometheus and arrive in Alertmanager/Grafana after grouping delay.
3. Query Alertmanager's API through the SSH tunnel and record the firing alert.
4. Start node exporter, confirm the target recovers and the alert resolves, then run the host audit.

This creates a metrics gap but does not stop compute workloads.

### Level 3 — intrusive with host interruption

**Use `systemctl reboot` on `cmp-01` only. Never substitute `shutdown`, `poweroff`, halt, or a powered-off state.** The operator is remote and must be able to recover the host.

1. Warn and drain/interrupt any workloads on `cmp-01` deliberately.
2. Reboot `cmp-01` while Prometheus and Alertmanager remain running on `mgmt-01`.
3. Observe `HostDown` firing, wait for SSH and node exporter to return, and confirm alert resolution and host audit health.

Do not use `mgmt-01` for this test because it hosts the monitoring system. Do not use a Ceph host once cluster quorum or data availability could be affected. Level 3 is performed manually only after the operator accepts the interruption; implementation verification uses Levels 1 and 2.

## Security and operations

- Keep all three browser interfaces on loopback and use `h0me-host tunnel` for encrypted access.
- Store no notification credential because no external receiver is configured.
- Do not add high-CPU, high-memory, disk-latency, or other noisy alerts initially.
- Update audits, documentation, the cloud release, and the Alertmanager badge after live verification.

## Non-goals

External notification channels, HTTPS/multi-user access, external black-box monitoring, Alertmanager clustering, high availability, and centralized logs/traces remain separate work.
