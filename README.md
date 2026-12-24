# h0me-cl0ud

A documentation-first home laboratory for learning about [Sovereign Cloud Stack (SCS)](https://docs.scs.community/) and the infrastructure concepts behind an OpenStack-based cloud.

The laboratory aims to reproduce the **roles and interactions** of cloud infrastructure components at home-lab scale. It does not aim to reproduce production capacity, production-grade availability, or an SCS-certified environment.

## Component versions

[![Cloud release 2026.12.11](https://img.shields.io/badge/cloud-2026.12.11-blue.svg)](docs/versioning.md)
[![Common role 0.3.0](https://img.shields.io/badge/common_role-0.3.0-blue.svg)](docs/versioning.md)
[![Host metrics 0.1.0](https://img.shields.io/badge/host_metrics-0.1.0-blue.svg)](docs/versioning.md)
[![Host availability 0.1.0](https://img.shields.io/badge/host_availability-0.1.0-blue.svg)](docs/versioning.md)
[![Ubuntu 24.04.5 LTS](https://img.shields.io/badge/ubuntu-24.04.5_lts-orange.svg)](docs/versioning.md)
[![Kernel 6.8.0-151-generic](https://img.shields.io/badge/kernel-6.8.0--151--generic-blue.svg)](docs/versioning.md)
[![OpenSSH 9.6p1](https://img.shields.io/badge/openssh-9.6p1-blue.svg)](docs/versioning.md)
[![Node exporter 1.7.0-1ubuntu0.3](https://img.shields.io/badge/node_exporter-1.7.0--1ubuntu0.3-blue.svg)](docs/versioning.md)
[![Prometheus 2.45.3+ds-2ubuntu0.3](https://img.shields.io/badge/prometheus-2.45.3+ds--2ubuntu0.3-blue.svg)](docs/versioning.md)
[![Grafana 13.3.2](https://img.shields.io/badge/grafana-13.3.2-blue.svg)](docs/versioning.md)
[![Node Exporter Full rev42](https://img.shields.io/badge/node_exporter_full-rev42-blue.svg)](docs/versioning.md)
[![Alertmanager 0.26.0+ds-1ubuntu0.3](https://img.shields.io/badge/alertmanager-0.26.0+ds--1ubuntu0.3-blue.svg)](docs/versioning.md)
[![Monitoring backup 0.3.0](https://img.shields.io/badge/monitoring_backup-0.3.0-blue.svg)](docs/versioning.md)
[![age 1.4.0](https://img.shields.io/badge/age-1.4.0-blue.svg)](docs/versioning.md)
[![sysstat 12.6.1-2](https://img.shields.io/badge/sysstat-12.6.1--2-blue.svg)](docs/versioning.md)
[![smartmontools 7.4-2build1](https://img.shields.io/badge/smartmontools-7.4--2build1-blue.svg)](docs/versioning.md)
[![Ceph 20.2.5](https://img.shields.io/badge/ceph-20.2.5-blue.svg)](docs/versioning.md)
[![OpenStack 2025.2](https://img.shields.io/badge/openstack-2025.2-blue.svg)](docs/versioning.md)
[![Kubernetes planned](https://img.shields.io/badge/kubernetes-planned-lightgrey.svg)](docs/versioning.md)

Badges reflect the declared release in `releases/manifest.yml`, not live host convergence. See [Versioning and component lifecycle](docs/versioning.md) for the validation and update rules.

## Documentation

- [Current cloud state](docs/current-state.md) — dated host, health, capacity, storage, monitoring, backup, power, switching, and known-limitation overview.
- [Sovereign Cloud Stack overview](docs/scs-overview.md) — digital sovereignty, SCS principles, reference technologies, and the European ecosystem.
- [Cloud architecture concepts](docs/cloud-architecture.md) — compute, storage, networking, operational planes, resilience, provisioning, and physical failure domains.
- [Home-lab context](docs/lab-context.md) — the proposed mapping from data-center roles to laboratory roles, limitations, and open decisions.
- [Implementation epics](docs/implementation-epics.md) — the ten project epics that implement the laboratory role mapping.
- [Host onboarding](docs/host-onboarding.md) — epic #2's baseline for automated provisioning, secure access, role-specific VLANs, and monitoring.
- [Bare-metal host monitoring](docs/bare-metal-monitoring.md) — node-exporter, Prometheus, and Grafana architecture, SSH-forwarded access, dashboards, verification, security limits, and host onboarding.
- [Monitoring backup and recovery policy](docs/monitoring-backup-recovery.md) — local and encrypted Azure recovery points, retention, isolated/controlled restoration, backup-health metrics and alerts, Grafana visibility, and operational runbooks.
- [UPS power protection](docs/ups-power-protection.md) — Eaton 5E700UD USB/NUT discovery, Ansible management, read-only telemetry, and the remaining load/runtime evidence.
- [OpenStack controller](docs/openstack-controller.md) — Kolla-Ansible's role, one-command management-node deployment, private configuration, Ceph-backed Glance/Cinder services, validation, and rollback limits.
- [OpenStack compute and first VM](docs/openstack-compute.md) — validated compute/resources, the preserved local-disk h0me-test-01, RBD-backed new VMs, and disposable Ceph acceptance.
- [OpenTofu first-VM provisioning](docs/openstack-opentofu.md) — guarded OpenTofu VM/floating-IP provisioning, private state, and optional Ansible-over-SSH configuration.
- [OpenStack IP ranges and lab networking](docs/openstack-networking.md) — a visual guide to physical VLANs, Neutron subnets, floating IPs, and home/public addressing.
- [Interactive OpenStack tenant networking](https://lucianhanga.github.io/h0me-cl0ud/openstack-tenant-networking.html) — a self-contained HTML guide with clickable explanations of tenant ownership, shared floating pools, quotas, and packet flows; no local server or external assets are needed.
- [MikroTik switching](docs/mikrotik-switching.md) — CRS326 discovery, secure management bootstrap, recovery, and the direction for VLAN automation.
- [Offline wired-network validation](docs/network-validation.md) — read-only host and RouterOS management, storage, isolation, and offline-route checks.
- [Switch backup and recovery](docs/switch-backup-recovery.md) — private exports, encrypted backups, import dry-runs, retention, and restore limitations.
- [Ceph cluster architecture and operations](docs/ceph-cluster.md) — three MONs/MGRs and nine OSDs across three cephadm hosts, guarded OSD initialization, device-class pools, validated RBD/NBD access, Ceph-backed OpenStack images/volumes/new VM disks, native dashboard access, observability, and safe host expansion.
- [Ceph storage discovery](docs/ceph-storage-discovery.md) — historical read-only assessment of the earlier, rejected two-disk set.
- [Local development environment](docs/local-development-environment.md) — persistent private data, idempotent setup, autoinstall dongles, archive backup/restore, and deployment commands.
- [Versioning and component lifecycle](docs/versioning.md) — component versions, immutable cloud releases, upgrade strategies, and retirement rules.
- [Documentation and diagram conventions](docs/documentation-conventions.md) — evidence states, operational safety, links, accessibility, and SVG requirements.
- [Parallel development](docs/parallel-development.md) — isolated worktrees, shared agent context, and ticket-linked sessions.
- [Headless Ubuntu autoinstall](autoinstall/README.md) — unattended installer and NoCloud dongles with static Wi-Fi-based simulated OOB access.
- [Ansible bare-metal baseline and monitoring](ansible/README.md) — common host configuration, health collection, node exporter on current hosts, and Prometheus plus Grafana on `mgmt-01`.

## Laboratory topology

Hostnames retain the stable `<role>-<ordinal>` form. Regions use `<country>-<site>-<deployment-number>`, and availability zones append a zone letter. The current Munich deployment is `de-muc-1`; the planned Timișoara deployment is `ro-tsr-1`.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cloud-topology-dark.svg">
  <img src="docs/images/cloud-topology-light.svg" alt="Cloud topology. Current Munich hosts: mgmt-01, cmp-01, ceph-01, ceph-02, and ceph-03. Planned Munich hosts: mgmt-02 and cmp-02. Timișoara is a planned region.">
</picture>

Munich currently uses `de-muc-1` and simulated zone `de-muc-1a`. Current hosts are `mgmt-01` (management), `cmp-01` (compute), and registered Ceph hosts `ceph-01`, `ceph-02`, and `ceph-03`. Planned Munich hosts are `mgmt-02` and `cmp-02`; outlined chips in the diagram mark them as planned. Timișoara is planned as `ro-tsr-1`, initially `ro-tsr-1a`, with no hosts deployed yet. Region and zone labels organize the laboratory; they do not by themselves create independent failure domains. See [Host onboarding](docs/host-onboarding.md#host-and-topology-naming) for the naming rules.

## Development workflow

All changes to this repository follow **GitHub Flow**:

1. Update the local default branch with `git switch main` and `git pull --ff-only origin main`.
2. Create a short-lived topic branch such as `docs/lab-topology` or `feat/host-provisioning`.
3. Make focused commits on the topic branch and push it with `git push -u origin <branch-name>`.
4. Open a pull request with `gh pr create --fill`, review the proposed changes, and link relevant work in the [h0me-cl0ud GitHub project](https://github.com/users/lucianhanga/projects/20).
5. Resolve review conversations and merge with a squash or rebase merge to preserve linear history.
6. Delete the merged topic branch and update the local `main` branch again.

The `main` branch is protected: direct pushes, force-pushes, and branch deletion are blocked, and pull requests with resolved conversations are required. These rules also apply to repository administrators. No external approval count is required while the repository is maintained individually.

## Current status

**Iteration 1 implementation is in progress.**

See [Current cloud state](docs/current-state.md) for the dated, verified snapshot, including active alerts. **Dated health and capacity observations** live there rather than being repeated as permanently current README claims. The deployment provides host monitoring, a validated CRS326 network with FRITZ!Box upstream, encrypted monitoring backups, UPS telemetry, and a three-host Ceph Tentacle cluster with S3-compatible hot SSD and cold HDD object storage. OpenStack 2025.2 runs one controller, one compute host, and the preserved `h0me-test-01`; Glance, Cinder, and Nova now use dedicated Ceph RBD pools for new resources. Grafana dashboards cover host, Ceph, object, backup, and UPS health.

The supervised MGR-only failover, scoped RBD client, and disposable OpenStack Ceph lifecycles were verified. The existing VM remains on local storage; migration, Cinder backup, and workload recovery are not implemented. Host failure, MON quorum loss, OSD recovery, and transparent client/tunnel failover remain untested. CephFS remains undeployed; shared USB enclosures, size 2/min-size 1, one monitoring host, one controller, one compute host, and one switch remain lab limitations. No production-grade availability or SCS certification is implied.

## Access monitoring and Ceph web interfaces

Create all three encrypted tunnels with one shortcut and keep that session open:

```bash
cd ansible
./h0me-host tunnel
```

The wrapper reads the management host's address from inventory and the SSH key path from `ansible/.env` (defaulting to `~/.ssh/h0me_cloud_admin`). It prints the local URLs and closes all tunnels when you press Ctrl+C. You can also name another current management host with `./h0me-host tunnel HOSTNAME`.

Then open:

- **Cloud health executive dashboard:** http://localhost:3000/d/h0me-cloud-health/cloud-health
- **Backup health dashboard:** http://localhost:3000/d/h0me-backup-health/backup-health
- **Ceph health dashboard:** http://localhost:3000/d/h0me-ceph-health/ceph-health
- **Node Exporter Full host details:** http://localhost:3000/d/h0me-node-exporter-full/node-exporter-full
- **Bare-metal resource dashboard:** http://localhost:3000/d/h0me-bare-metal-resources/bare-metal-resources
- **Prometheus targets:** http://localhost:9090/classic/targets
- **Prometheus alerts:** http://localhost:9090/classic/alerts
- **Alertmanager:** http://localhost:9093
- **Prometheus API:** http://localhost:9090/api/v1/targets
- **Grafana health:** http://localhost:3000/api/health

The destination `127.0.0.1` addresses are evaluated on `mgmt-01`; the browser `localhost` addresses are evaluated on your laptop. Direct access to ports `3000`, `9090`, and `9093` on `192.168.1.208` is intentionally unavailable. See [Bare-metal host monitoring](docs/bare-metal-monitoring.md#3-forward-the-management-interfaces-through-ssh) for dashboard login, password retrieval, verification, and three-level alert testing.

For the separate native Ceph management interface, run `./h0me-host dashboard ceph-01` from `ansible/` and open **https://localhost:8443**. Sign in as `admin` using `~/private/h0me-cl0ud/credentials/ceph-dashboard-admin-password`; never copy that protected password into Git, logs, tickets, or chat. The self-signed certificate has no `localhost` SAN, so browser certificate/hostname warnings are expected lab limitations. A standby returns HTTP 503: close the tunnel and repeat with `./h0me-host dashboard ceph-02` or `./h0me-host dashboard ceph-03`; do not force a manager transition. Exact management endpoints, TLS details, credential handling, and untested failover boundaries are in the [Ceph dashboard guide](docs/ceph-cluster.md#native-ceph-dashboard). This second web interface does not deploy a second monitoring stack.

For S3-compatible object storage, run `./h0me-ceph object-tunnel ceph-01` from `ansible/` and use **https://localhost:9443** with path-style bucket access. The initial owner is `h0me-lab`; its generated keys are in `~/private/h0me-cl0ud/credentials/ceph-rgw-h0me-lab-credentials.json`, and the public CA bundle is `~/private/h0me-cl0ud/credentials/ceph-rgw-tls.crt`. Do not print the keys or disable TLS verification. Objects default to hot SSD storage and remain there unless the owner explicitly selects cold HDD storage or creates a lifecycle rule. See [S3 object storage](docs/ceph-cluster.md#s3-compatible-object-storage) for quotas, alternate hosts, and acceptance checks.
