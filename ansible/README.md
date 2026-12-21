# Ansible bare-metal baseline and monitoring

The `common` role provides the shared baseline for every current bare-metal host:

- administration and diagnostic tools, including `iotop`, `iftop`, `ncdu`, `mtr`, `dnsutils`, `pciutils`, and `tcpdump`;
- hardware and performance health collection through `sysstat`, SMART/NVMe, and `lm-sensors`;
- persistent systemd journal storage;
- `chrony`, `smartmontools`, `sysstat`, and `unattended-upgrades` services;
- security updates with automatic reboots explicitly disabled; and
- `/usr/local/sbin/h0me-health`, a read-only summary of cloud release, component versions, system, filesystem, network, time, sensor, disk, update, and reboot status; and
- `/usr/local/sbin/h0me-host-metrics`, a two-minute systemd-timed collector exporting atomic SMART, reboot, pending-update, and freshness metrics through node exporter's textfile collector.

The role never runs `sensors-detect`, changes firewall rules, or installs compute/Ceph services. Unsupported hardware capabilities are reported by the health command rather than treated as installation failures.

The deployed monitoring baseline also:

- installs Ubuntu's `prometheus-node-exporter` package on every current inventory host and enables it on TCP port `9100`;
- installs Prometheus on current management hosts to scrape every current inventory host every 15 seconds with host, role, region, and zone labels, plus read-only MGR metrics from all three Ceph hosts through the `ceph` job;
- installs Alertmanager on current management hosts and routes alerts to an internal `null` receiver without external notifications;
- installs Grafana OSS on current management hosts with provisioned Prometheus/Alertmanager data sources and seven linked dashboards covering cloud, host, backup, UPS, Ceph, and individual-node health;
- configures the native Ceph dashboard on all three MGRs with management-only HTTPS listeners and per-host SSH forwarding, without deploying a second monitoring stack; and
- creates verified root-only local and encrypted Azure recovery points, exports event-driven health metrics, and evaluates low-noise failed/stale/missing-metric alerts.

Node exporter also enables aggregate process metrics for the individual-host view; process arguments and command lines are not collected. See the monitoring guide for dashboard navigation and current template compatibility.

Prometheus retention is explicitly set to 15 days through `prometheus_tsdb_retention`. Configuration and rules are recreated from this repository; TSDB history is not backed up, so disaster recovery starts with fresh metrics. The admin and lifecycle APIs remain disabled. See [Monitoring backup and recovery](../docs/monitoring-backup-recovery.md#prometheus-history-decision) for the accepted data loss and management-host rebuild sequence.

Prometheus, Grafana, and Alertmanager listen only on loopback and are accessed through SSH forwarding. See [Bare-metal host monitoring](../docs/bare-metal-monitoring.md) for the architecture, dashboard access, end-to-end verification, and operational limitations.

The inventory distinguishes current and planned hosts with `deployment_status`. Current hosts are `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03`. Planned Munich hosts are `mgmt-02` and `cmp-02`. Playbooks and Prometheus scraping target only the `current` group; planned hosts retain their addresses and topology without requiring them to be online. Current wired VLANs and the CRS326 are configured and validated. All three Ceph hosts run MONs, MGRs, read-only MGR metrics endpoints, and native dashboard listeners; one MGR is active and two are standbys. They also run nine OSDs with separate SSD/HDD device-class pools. Only ceph-01 retains the `_admin` administrative path. The initial Kolla-Ansible OpenStack controller runs on mgmt-01, and cmp-01 is enrolled as the first Nova compute/KVM/libvirt host. VM resources/workloads, RBD client integration, full recovery operations, live migration, and multi-controller HA remain later work.

## Prerequisites

- Ubuntu Server 24.04 LTS hosts installed with the autoinstall template.
- Static host IPv4 addresses matching `inventory/hosts.yml`.
- SSH access as `cloudadmin` using the corresponding private key or SSH agent.
- Ansible Core on the administration machine.
- Internet access on the hosts for Ubuntu packages.

No private key, Wi-Fi passphrase, sudo password, or other secret is stored in this directory.

## OpenStack management nodes

`playbooks/openstack.yml` is the focused Ceph-style entry point for current management hosts. It runs serially through reviewed host prerequisites, the pinned Kolla-Ansible toolchain, host bootstrap, prechecks, deployment, protected credential generation, OVN listener hardening, and container/API validation. Apply it with `./h0me-openstack apply mgmt-01` or `ansible-playbook playbooks/openstack.yml --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin`.

The `openstack_controller` role delegates Kolla's supported lifecycle commands to an explicit unprivileged local connection on the deployment workstation. Its Ansible output is hidden because upstream Kolla task output can include generated secrets; raw `h0me-openstack` stages remain available for diagnostics. Planned hosts are rejected. A future host requires reviewed normal inventory and Kolla controller/network/storage/monitoring role mappings before the same focused playbook is used. This does not itself provide multi-controller HA. See [OpenStack controller](../docs/openstack-controller.md) for operations and limitations.

## OpenStack compute nodes

`playbooks/openstack-compute.yml` targets `compute:&current` serially through the read-only assessment and `openstack_compute` role. Use `./h0me-openstack apply cmp-01`: the wrapper first converges the controller VLAN 20 dependency through `openstack-network-node.yml`, then runs Kolla bootstrap/prechecks/deployment and Nova/OVN/Placement validation on the requested compute host. `H0ME_OPENSTACK_TARGET=cmp-01 ./h0me-openstack check` repeats the compute health check.

The Kolla inventory assigns API `enp1s0.10`, tunnel `enp1s0.20`, and migration `enp1s0.50` on cmp-01, plus tunnel `enp2s0.20` on mgmt-01. `network_interface` is deliberately per host because globals override inventory values. The `baremetal` children include compute so bootstrap actually installs Docker/SDK dependencies. Local ephemeral storage is selected; no image, VM, external NAT, Ceph integration, or live-migration claim is made. See [OpenStack compute and first VM](../docs/openstack-compute.md).

## OpenStack VM resources

Run `./h0me-openstack resources` on the management target to converge the persistent veth/NAT service and idempotent image/flavor/network/router/security/keypair resources. The image is CirrOS 0.6.3 with a pinned official SHA256. The private VM key is generated once under `~/private/h0me-cl0ud/credentials/` and preserved. Resource reconciliation creates no server and assigns no floating IP; #160 performs launch and acceptance. See [OpenStack compute and first VM](../docs/openstack-compute.md) for exact resources, NAT boundaries, and evidence.

## First OpenStack VM

Run `./h0me-openstack vm` to create or validate `h0me-test-01` without disrupting its lifecycle, and `vm-check` for read-only acceptance. Explicit `vm-reboot` performs a soft VM reboot; `vm-recover` restarts only `nova_compute` and verifies restored access. The VM stays running and uses the protected key/known-host files under `~/private/h0me-cl0ud/`. See [OpenStack compute and first VM](../docs/openstack-compute.md) for the floating IP, SSH command, Horizon access, and acceptance evidence.

## UPS discovery on management hosts

The `nut` role installs and configures read-only Eaton 5E700UD discovery on `management:&current`. It starts the USB driver and loopback-only NUT data server, but keeps `nut-monitor` stopped and disabled; no automatic shutdown is active. A hardened 15-second collector exports allowlisted UPS metrics through node exporter's existing textfile collector. The focused `ansible-playbook playbooks/ups.yml --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin` command applies NUT, Prometheus, and Grafana, including the **UPS power health** dashboard and seven synthetic-tested UPS alerts. The focused play selects only the UPS synthetic suite; normal site/audit runs retain all host, backup, UPS, Ceph, and availability tests. The NUT role also runs during `site.yml` management onboarding, and `audit.yml` includes telemetry, metric-content, Prometheus-scrape, and dashboard checks. See [UPS power protection](../docs/ups-power-protection.md) for access, metric semantics, and unmeasured runtime limitations.

## MikroTik switch management

The `switches` inventory group is separate from the bare-metal `current` group, so host playbooks never target `sw-01`. The `routeros_switch` role uses the pinned `community.routeros` 3.23.0 collection and `librouteros` 3.2.1 over validated API-SSL. See [MikroTik switching](../docs/mikrotik-switching.md) for the OOB, management, VLAN, and recovery design.

Run the idempotent setup from the repository root:

```bash
ruby script/bootstrap-local.rb
```

It creates the Git-ignored virtual environment, installs the pinned Python dependency, and installs the pinned collection when missing. See [Local development environment](../docs/local-development-environment.md) for private paths, fresh startup, archive backup, and migration.

Place the validated public CA certificate at `~/private/h0me-cl0ud/certificates/ca-v2.crt`; private CA/server keys remain outside every Git worktree. Store the API password in macOS Keychain under service `h0me-cl0ud-sw01-api`, then export it only for the current process:

```bash
read -s "H0ME_ANSIBLE_PASSWORD?Enter h0me-ansible API password: "; echo; export H0ME_ANSIBLE_PASSWORD
```

Preview the configuration with VLAN filtering disabled:

```bash
ansible-playbook playbooks/switches.yml --check --diff
```

Apply the preparatory configuration and require a zero-change rerun:

```bash
ansible-playbook playbooks/switches.yml
```

The role preserves the independent `ether1` OOB address `192.168.88.1/24`, creates `vlan10` with `192.168.10.2/24`, configures the documented host trunks, disables unused ports and factory DHCP, and leaves filtering disabled. It does not change hosts or routing.

Enable filtering only after #81 or explicit recovery-risk acceptance, with OOB connected:

```bash
ansible-playbook playbooks/switches.yml -e routeros_switch_enable_vlan_filtering=true -e routeros_switch_recovery_risk_accepted=true
```

After serial validation, `routeros_switch_serial_recovery_validated=true` can replace the explicit risk-acceptance variable. Both final runs must be idempotent and preserve OOB access.

## Wired management on mgmt-01

The `wired_management` role configures `enp2s0.10` on `mgmt-01` with `192.168.10.11/24`, preserving the Wi-Fi address and default route. The CRS326 port is `ether2`, carrying tagged VLAN 10. The switch management address is `192.168.10.2`; the independent OOB address remains `192.168.88.1`.

Preview and apply only to `mgmt-01`:

```bash
ansible-playbook playbooks/wired-management.yml --check --diff --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/wired-management.yml --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin
```

The role brings up `enp2s0`, installs `/etc/netplan/60-h0me-wired.yaml` with mode `0600`, runs `netplan generate`, then uses `networkctl reload` and interface-specific reconfiguration rather than restarting Wi-Fi with a full `netplan apply`. It verifies the VLAN address and preserved Wi-Fi default route and pings the switch through VLAN 10. Post-apply assertions are skipped in check mode because the future interface does not yet exist.

## Compute networking on cmp-01

The `compute_network` role configures tagged VLANs 10, 20, 30, and 50 on `enp1s0` with addresses `192.168.10.12`, `192.168.20.211`, `192.168.30.211`, and `192.168.50.211`. `cmp-01` connects to switch `ether9`; Wi-Fi remains the default route and recovery path. The role uses `networkctl reload` and interface-specific reconfiguration rather than a full Netplan apply.

```bash
ansible-playbook playbooks/compute-network.yml --check --diff --limit cmp-01 --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/compute-network.yml --limit cmp-01 --private-key ~/.ssh/h0me_cloud_admin
```

The role validates all four addresses and the preserved Wi-Fi default route, then verifies switch management at `192.168.10.2` through `enp1s0.10`.

## Storage networking on ceph-01

The `storage_network` role configures tagged VLANs 10, 30, and 40 on `enp2s0` with addresses `192.168.10.13`, `192.168.30.212`, and `192.168.40.212`. `ceph-01` connects to switch `ether17`; Wi-Fi remains the default route and recovery path. The role uses `networkctl reload` and interface-specific reconfiguration rather than a full Netplan apply.

```bash
ansible-playbook playbooks/storage-network.yml --check --diff --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/storage-network.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
```

The role validates all three addresses and the preserved Wi-Fi default route, then verifies switch management at `192.168.10.2` through `enp2s0.10`.

## Ceph cluster, dashboard, and device-class pools

Prepare the pinned cephadm prerequisites, explicit three-host MON/MGR control plane, native dashboard, and declared SSD/HDD pools through the existing administrative host:

```bash
ansible-playbook playbooks/ceph.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
```

`ceph_bootstrap` and `ceph_manage_pools` default to `false`; only `ceph-01` opts in. Apply `ceph.yml` to ceph-02 or ceph-03 to authorize ceph-01's public cephadm key and register the host through its declared VLAN 30 address without creating another cluster or distributing the administrator keyring. Explicit placement requires one MON/MGR on each current Ceph host, three MONs in quorum, and one active/two standby MGRs. The control plane uses VLANs 30/40; the duplicate cephadm monitoring stack remains disabled.

`ceph_observability_enabled` defaults to `false` and is enabled on all three current Ceph hosts. The role enables the supported MGR `prometheus` module and binds read-only HTTP metrics to `192.168.10.13:9283`, `192.168.10.14:9283`, and `192.168.10.15:9283` through per-daemon settings. Apply `./h0me-host site mgmt-01` afterward to configure all three targets in one `ceph` scrape job, seven synthetic-tested Ceph alerts, and the **Ceph health** dashboard. Only the active MGR supplies cluster metrics; standby responses are empty. The endpoints expose no administrative API or keyring. Response caching is disabled and the stale-cache policy is `fail`, so collection failures become scrape failures. Grafana gates current-state panels on fresh scrapes and displays `NO FRESH CEPH DATA` instead of replaying a stale healthy value.

`ceph_dashboard_enabled` defaults to `false` and opts in only through ceph-01's administrative apply, which configures all three MGRs. Native HTTPS listeners are exactly `192.168.10.13:8443`, `192.168.10.14:8443`, and `192.168.10.15:8443`; none binds Wi-Fi/OOB or a wildcard address. Use `./h0me-host dashboard ceph-01` and **https://localhost:8443**, selecting another current Ceph host manually after failure or standby HTTP 503. The admin password persists in `~/private/h0me-cl0ud/credentials/ceph-dashboard-admin-password` with a protected root-only input copy under `/etc/ceph` on ceph-01. Routine applies do not reset an existing account. The generated certificate is self-signed and lacks a `localhost` SAN. Non-GET API auditing is enabled and payload logging is disabled. See [Native Ceph dashboard](../docs/ceph-cluster.md#native-ceph-dashboard) for login, credential, certificate, and alternate-host instructions. Configuration and active-host login are verified; deliberate failover is not.

The separately approved `ceph-osds.yml` playbook permanently erases explicitly reviewed disks. It requires `ceph_osd_approval=initialize-<hostname>-approved`, exact physical-port/model/byte-capacity matches, unmounted devices, fresh health, and an unmanaged OSD service. Ceph administration delegates to ceph-01, existing OSD paths are skipped, and the exact final cluster count is required. Do not run it against changed hardware or use all-available-device discovery. See [Ceph cluster architecture and operations](../docs/ceph-cluster.md) for destructive commands, health checks, pool placement, secrets, media classes, and safe expansion.

## Offline wired-network audit

Run the read-only #41 validation while the CRS326 has no FRITZ!Box upstream:

```bash
export H0ME_ANSIBLE_PASSWORD
ansible-playbook playbooks/network-audit.yml --private-key ~/.ssh/h0me_cloud_admin
```

The audit targets only current hosts and `sw-01`. It checks exact host addresses and Wi-Fi default routes, management and storage-client connectivity, unauthorized-interface absence, RouterOS VLAN/port state, and OOB. The switch now has a static FRITZ!Box upstream at `192.168.1.209/24` with gateway and DNS `192.168.1.1`, configured idempotently through `switch-upstream.yml` over API-SSL. The focused apply requires the pinned collection and a forwarded API tunnel through `cmp-01`; see [Wired-network and upstream validation](../docs/network-validation.md). Host wired subnets still receive no implicit default gateway.

## Switch backup and recovery

Create a private text export, encrypted binary backup, and non-destructive import dry-run:

```bash
H0ME_SWITCH_BACKUP_PASSWORD=$(security find-generic-password -a sw-01 -s h0me-cl0ud-sw01-backup -w) ruby ../script/with-local-env.rb ansible-playbook playbooks/switch-backup.yml
```

Backups are downloaded to the persistent `~/private/h0me-cl0ud/switch-backups/` directory with restrictive permissions. No restore or reboot is performed. See [Switch backup and recovery](../docs/switch-backup-recovery.md) for retention, security handling, and the separately authorized restore procedure.

## Host-management shortcut

The `h0me-host` wrapper removes the repeated playbook, limit, and private-key parameters:

```bash
./h0me-host list
./h0me-host check cmp-01
./h0me-host apply cmp-01
./h0me-host site cmp-01
./h0me-host health cmp-01
./h0me-host tunnel
./h0me-host dashboard ceph-01
./h0me-host offsite-setup mgmt-01
./h0me-host recovery-test mgmt-01
./h0me-host recover mgmt-01 --approve
./h0me-host verify cmp-01 --reset-host-key
```

Use `all` instead of a hostname to target every current host with `check`, `apply`, or `site`; `health` and `verify` require one hostname. `tunnel` and offsite/recovery actions require one current management host; controlled recovery additionally requires `--approve`. `dashboard` defaults to ceph-01 and otherwise requires one current Ceph host; repeat it with another current Ceph host after failure or standby HTTP 503. Unknown and planned hosts are rejected before SSH. The verify action uses the same `.env` private-key override as every other wrapper action.

By default the wrapper uses `~/.ssh/h0me_cloud_admin`. To override it, copy `.env.example` to `.env`, set `H0ME_CLOUD_SSH_PRIVATE_KEY` to the private key's absolute path, and restrict the file to your account:

```bash
cp .env.example .env
chmod 600 .env
```

The `.env` file is Git-ignored and is parsed as data, never executed. Store only the key path, not private-key contents, passwords, SAS tokens, or other credentials. Azure SAS input uses the protected host credential file created by `offsite-setup`.

## Audit installed features

Use the read-only audit action after applying `common.yml` and `site.yml`:

```bash
./h0me-host audit cmp-01
./h0me-host audit all
```

The audit checks common packages and services, the executable health command, assigned cloud release, persistent journal storage, disabled automatic reboots, node-exporter installation and service state, the HTTP metrics endpoint, host-health timer, generated metric file, and textfile export. On current management hosts it also checks local Prometheus readiness, configured and runtime retention, configuration reload and storage health, disabled admin/lifecycle APIs, node and all configured Ceph target health and labels, at least one fresh active Ceph core-health sample, baseline and seven Ceph alert rules and synthetic tests, Alertmanager health and null-only routing, local Grafana health and authentication, exact loopback listeners, all seven provisioned dashboards, and queries through Grafana to Prometheus. The monitoring-backup audit checks the timer, last service result, directory and archive permissions, freshness and size, and verifies the latest archive and SQLite integrity. The offsite audit additionally checks protected SAS/recipient modes, the 02:37 timer, transfer results and freshness, pinned age v1.4.0, and encrypted Azure readback without exposing credentials. It also verifies local/offsite textfile and node-exporter samples, healthy Prometheus backup series, a quiet backup-alert path, synthetic backup alert tests, normalized availability recording rules and samples for every current host, availability SLI state tests, and the provisioned Backup health dashboard. It changes nothing. A missing package, stopped service, absent file, incorrect release, unreachable endpoint, stale backup, or failed security assertion fails the audit and exits nonzero.

`all` means every current host. Planned hosts are rejected. If node exporter is missing, the error tells you to run `h0me-host site HOSTNAME`; after applying it, rerun the audit.

## Apply the common baseline

Run commands from this `ansible/` directory. Check one host first, then apply only to that host:

```bash
ansible-playbook playbooks/common.yml --check --diff --limit cmp-01 --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/common.yml --limit cmp-01 --private-key ~/.ssh/h0me_cloud_admin
```

Verify the result and repeat the second command to confirm idempotence:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.202 'sudo h0me-health'
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.202 'systemctl is-active chrony smartmontools sysstat unattended-upgrades'
```

After applying `site.yml`, verify the additional monitoring service separately:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.202 'systemctl is-active prometheus-node-exporter'
```

Apply the same baseline to the other current hosts independently:

```bash
ansible-playbook playbooks/common.yml --check --diff --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/common.yml --limit ceph-01 --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/common.yml --check --diff --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/common.yml --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin
```

Use `playbooks/site.yml` only when also applying monitoring. It imports the common baseline before the monitoring roles, so running both `common.yml` and `site.yml` does not duplicate the role within either playbook.

## Monitoring state backups

Current management hosts receive a verified local Grafana and Alertmanager backup after installation and daily at 02:17 through `h0me-monitoring-backup.timer`. Stage a fresh recovery point manually before an upgrade and verify the latest archive without printing its contents:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'sudo systemctl start h0me-monitoring-backup.service'
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'sudo /usr/local/sbin/h0me-monitoring-backup --verify-latest'
./h0me-host audit mgmt-01
```

The root-only local archives are unencrypted. The offsite service encrypts them with post-quantum age v1.4.0, uploads `.tar.gz.age` objects and ciphertext checksums to the private Azure container at 02:37, verifies readback, and applies seven-daily/four-weekly retention locally and remotely. The SAS is stored only in `/etc/h0me-cl0ud/monitoring-backup/azure-backup.sas` on the management host, never in `.env` or Git. The private decryption identity remains on the operator laptop.

Configure or rotate protected offsite access, then run isolated restoration:

```bash
./h0me-host offsite-setup mgmt-01
./h0me-host recovery-test mgmt-01
```

Controlled Grafana/Alertmanager service recovery requires explicit approval and takes a fresh backup first:

```bash
./h0me-host recover mgmt-01 --approve
```

For a newly rebuilt replacement host, prevent empty state from becoming the remote latest and use the disaster path instead:

```bash
./h0me-host offsite-setup mgmt-01 --configure-only
./h0me-host recover mgmt-01 --approve --disaster-recovery
```

Afterward, reapply `site mgmt-01`, start `h0me-monitoring-offsite.service`, and run the full audit. Backup services export last-success/attempt timestamps, result, duration, and size to `monitoring-backup.prom` after every completion. Prometheus evaluates failed, 25-hour stale, and missing-metric alerts with 15/30-minute delays.

Open **Backup health** at http://localhost:3000/d/h0me-backup-health/backup-health while `./h0me-host tunnel` is running. Prometheus alerts remain at http://localhost:9090/classic/alerts and Alertmanager at http://localhost:9093. No external notification is sent. See [Monitoring backup and recovery](../docs/monitoring-backup-recovery.md) for object layout, retention, failure behavior, measured recovery results, rotation, alert response, and the complete host-rebuild sequence.

## Validate and apply

Run commands from this `ansible/` directory:

```bash
ansible-inventory --graph
ansible current -m ping --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/site.yml --check --diff --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/site.yml --private-key ~/.ssh/h0me_cloud_admin
```

Omit `--private-key` when the key is already loaded in SSH agent. Check mode reports planned changes but does not replace applying the playbook and verifying the services.

To target only the first host during initial validation:

```bash
ansible-playbook playbooks/site.yml --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin
```

## Verify collection

Check one exporter from each host type:

```bash
curl http://192.168.1.208:9100/metrics
curl http://192.168.1.202:9100/metrics
curl http://192.168.1.204:9100/metrics
```

Prometheus, Grafana, and Alertmanager listen only on the management host's loopback interface. Forward all three browser ports through SSH with the wrapper:

```bash
./h0me-host tunnel
```

The wrapper defaults to `mgmt-01`, reads its address from inventory, and uses the configured private key. `./h0me-host tunnel HOSTNAME` selects another current management host. Compute, Ceph, unknown, and planned hosts are rejected.

Keep that session open, then use `http://localhost:9090/classic/targets` for Prometheus, `http://localhost:3000` for Grafana, and `http://localhost:9093` for Alertmanager. Direct LAN access to ports `9090`, `3000`, and `9093` is intentionally unavailable. Planned hosts must not appear as scrape targets until their status changes to `current`.

See [Bare-metal host monitoring](../docs/bare-metal-monitoring.md) for the full verification, dashboard workflow, alert rules, and three test levels.

Node exporters listen without authentication or TLS on the trusted laboratory network. Never expose them to the internet; restrict their exposure when the management VLAN and firewall design is implemented.

### Host variables are missing during a playbook run

Shared variables belong in `inventory/group_vars/all.yml`, alongside the inventory's variable-resolution path. Playbooks under `playbooks/` do not load `group_vars/all.yml` from the Ansible root merely because the commands run from that directory. If a template reports that `HostVarsVars` has no `node_exporter_port`, verify the resolved variables with:

```bash
ansible-inventory --host cmp-01 --yaml
```

Keep shared variables in the inventory-relative location so ad-hoc commands and all playbooks resolve them consistently.

## Connectivity troubleshooting

### Public-key authentication is rejected

`Permission denied (publickey,password)` means the host did not accept the offered key; it is separate from host-key verification. Confirm that the wrapper uses the intended private key and compare its public half with the host's `/home/cloudadmin/.ssh/authorized_keys`. Do not compare against an unrelated key pair generated on the host.

With local access, check the account, permissions, and effective SSH policy:

```bash
id cloudadmin
sudo ssh-keygen -lf /home/cloudadmin/.ssh/authorized_keys
sudo stat -c '%U %G %a %n' /home/cloudadmin/.ssh /home/cloudadmin/.ssh/authorized_keys
sudo sshd -T | grep -E 'pubkeyauthentication|passwordauthentication|authorizedkeysfile|allowusers|denyusers'
sudo journalctl _COMM=sshd --since "30 minutes ago" --no-pager
```

The `.ssh` directory should be owned by `cloudadmin` with mode `700`, and `authorized_keys` with mode `600`. `pubkeyauthentication yes` is effective even when the stock configuration line is commented. If the account or effective policy is still unclear, check `sudo passwd -S cloudadmin`, `sudo chage -l cloudadmin`, and conditional SSH `Match` rules. Never print `/etc/shadow` or private-key contents into an issue.

### The remote host key changed

`REMOTE HOST IDENTIFICATION HAS CHANGED` means the presented host key differs from the cached key. A normal package installation or reboot does not regenerate host keys. Reinstalls intentionally change them; repeated unexplained changes can indicate an IP conflict, another installation, or a different device answering the address.

Before resetting anything, capture the presented key and network mapping:

```bash
ssh-keyscan -T 3 -t ed25519 192.168.1.208 2>/dev/null | ssh-keygen -lf -
arp -n 192.168.1.208
```

Replace the example address with the affected host. Compare the results with the physical host. After confirming an intentional reinstall, remove only that host's cached key and verify it:

```bash
./h0me-host verify mgmt-01 --reset-host-key
./h0me-host check mgmt-01
```

Never use `StrictHostKeyChecking=no`, `UserKnownHostsFile=/dev/null`, or automatic key replacement to suppress this warning. The `common` role does not change host keys, restart SSH, or run cloud-init, so a mismatch after applying it must not be attributed to the role without evidence.

The later SSH certificate work should also evaluate a host certificate authority. Trusted host certificates would allow intentional key replacement after reinstall without manually updating each client's `known_hosts` file.
