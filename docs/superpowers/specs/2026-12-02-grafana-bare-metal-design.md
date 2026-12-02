# Grafana bare-metal visualization and secure access design

## Intent

Add a reproducible Grafana visualization layer to the existing bare-metal monitoring baseline and reduce exposure of the Prometheus UI and API. The implementation must preserve metric collection from `mgmt-01`, `cmp-01`, and `ceph-01`, must not contact planned hosts, and must prepare the labels needed for future regions and telemetry types.

## Approved decisions

- Run Grafana OSS directly on the bare-metal management host, initially `mgmt-01`, rather than introducing a VM or Kubernetes dependency.
- Bind Grafana to `127.0.0.1:3000` and Prometheus to `127.0.0.1:9090` on the management host.
- Access both browser interfaces through SSH local port forwarding. Grafana reaches Prometheus through the management host's loopback interface.
- Keep node exporters reachable on their inventory addresses at TCP port `9100`; Prometheus makes outbound scrape connections to them. Restricting exporter access with firewall policy is separate network work.
- Install a pinned Grafana OSS package from Grafana's signed stable APT repository using Ansible.
- Provision the Prometheus data source and a custom bare-metal dashboard from version-controlled files. Grafana file provisioning owns those resources and manual UI edits are not the source of truth.
- Use a small custom dashboard rather than importing the large community Node Exporter Full dashboard.

## Approaches considered

### Runtime and access

1. **Bare metal with SSH forwarding — selected.** It keeps infrastructure monitoring independent of the future compute control plane, avoids a container runtime, encrypts administrative browser access, and requires no certificate authority. The cost is single-host availability and an SSH tunnel requirement for each operator session.
2. **Bare metal with LAN HTTPS.** This is more convenient for multiple users but requires certificate issuance, trust, and lifecycle management. It remains a future option.
3. **VM or Kubernetes deployment.** This offers orchestration benefits only after a suitable management cluster exists. Running foundational monitoring on the infrastructure it observes creates an undesirable failure dependency.

### Dashboard ownership

1. **Custom provisioned JSON — selected.** It provides a focused host overview and reviewable changes. UI experiments must be exported and reviewed before becoming managed configuration.
2. **Community dashboard import.** Node Exporter Full can provide detailed drill-down later, but it is larger, changes independently, and is not necessary for the initial operational view.

## Implementation

### Prometheus

- Add `prometheus_listen_address` and `prometheus_port` variables, defaulting to `127.0.0.1` and `9090`.
- Render the management service's listen address through the Ubuntu package's service configuration and restart Prometheus when it changes.
- Add a separate static scrape configuration per current host with bounded labels: `hostname`, `role`, `region`, and `availability_zone`. Derive the role from inventory groups rather than duplicating it.
- Retain the `node` job, 15-second scrape interval, and existing metric storage behavior.

### Grafana

- Add a `grafana` Ansible role to `playbooks/site.yml` for `management:&current` after Prometheus.
- Install the Grafana signing key, stable APT repository, and an explicitly selected OSS package version.
- Generate a random initial admin password on the management host before the package first starts. Preserve it across reapplications, store it only in the root-readable Grafana configuration with masked Ansible output, and document how the operator can retrieve it over SSH.
- Configure loopback listening, no anonymous access, no self-registration, secure cookie SameSite policy, content security policy, hidden version details for anonymous users, and disabled analytics reporting. `cookie_secure` remains disabled because browser access traverses SSH forwarding rather than direct HTTPS.
- Provision a Prometheus data source with UID `prometheus` and URL `http://127.0.0.1:9090`.
- Provision a `Bare-metal hosts` dashboard with host, region, and zone selectors; availability, CPU, memory, root filesystem space/inodes, disk I/O, network throughput, time offset, and uptime panels; and a stable UID.

### Audit and operations

- Extend the read-only audit so Prometheus health and labels are checked locally on `mgmt-01` rather than through its former LAN address.
- Add Grafana service, local HTTP health, data source, dashboard, listener, and anonymous-access checks.
- Provide `./h0me-host tunnel` to forward local ports `3000` and `9090` using inventory and the configured private key, and document local browser URLs, admin-password retrieval, verification, limitations, and recovery.
- Update the release manifest, inventory release assignment, and README badges only after the deployed result is verified. Host release records must then be converged with the existing wrapper.

## Security and secret handling

- No password, generated secret, key contents, or host fingerprint may enter Git, issue text, or Ansible output.
- Secret-bearing tasks use `no_log`. The initial password is generated and retained on the management host rather than generated repeatedly on the controller.
- Loopback listeners reduce network exposure but do not create high availability or replace future HTTPS when shared LAN access is introduced.
- Node-exporter traffic remains on the trusted laboratory LAN and retains its documented limitations.

## Verification

- Validate dashboard JSON and provisioning YAML before deployment.
- Run release validation, all playbook syntax checks, and production lint.
- Apply the management canary, verify a second run is idempotent, and do not target planned hosts.
- Confirm both listeners are loopback-only, former LAN UI/API addresses no longer respond, and SSH forwarding works.
- Confirm all three scrape targets remain `UP` and carry the expected inventory labels.
- Query Grafana through its local API and confirm the provisioned data source and dashboard return data for all three hosts.
- Confirm anonymous access is rejected, no default admin credential remains, and the full host audit is green after release-record convergence.

## Non-goals for this increment

- Alert rules, Alertmanager delivery, and notification credentials remain the following increment of #45.
- Loki, Tempo, Alloy, centralized logs, traces, and application instrumentation are future data-source increments.
- HTTPS LAN access, multi-user identity, firewall changes, high availability, and long-term metric storage redesign are out of scope.
