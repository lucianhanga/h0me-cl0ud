# Host onboarding

This document records the scope of [epic #2 — Add new hosts to the data center](https://github.com/lucianhanga/h0me-cl0ud/issues/2). It defines the baseline for adding management, Ceph, and compute hosts. The initial open design has since been refined through linked implementation work; current software and network assignments are recorded below rather than presented as undecided.

## Objective

Establish a repeatable process that takes a new host from initial provisioning to secure administration, role-appropriate network connectivity, and metrics visibility.

The process should be implemented as reviewable Infrastructure as Code and changed through GitHub Flow. Reapplying configuration should converge the host to the same declared state rather than depend on undocumented interactive steps.

## Host and topology naming

Hostnames use `<role>-<ordinal>` and remain globally unique across laboratories. The ordinal does not restart when a host belongs to another region, so a future compute host cannot reuse an existing name such as `cmp-01`. Topology changes do not require host renaming.

Regions use `<country>-<site>-<deployment-number>`; availability zones append a zone letter. Both use lowercase DNS-safe identifiers. The assigned values are:

| Location | Region | Initial availability zone | Status |
| --- | --- | --- | --- |
| Munich, Germany | `de-muc-1` | `de-muc-1a` | Current |
| Timișoara, Romania | `ro-tsr-1` | `ro-tsr-1a` | Planned |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/cloud-topology-dark.svg">
  <img src="images/cloud-topology-light.svg" alt="Current Munich hosts are mgmt-01, cmp-01, ceph-01, ceph-02, and ceph-03. Planned Munich hosts are mgmt-02 and cmp-02. Timișoara is a planned region.">
</picture>

The diagram distinguishes current hosts (`mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03`) from planned Munich hosts (`mgmt-02` and `cmp-02`) and shows the planned second location. It does not imply independent availability zones or regions beyond the laboratory's actual physical and operational isolation.

A second independent deployment at the same site increments the deployment number, such as `de-muc-2`. Additional zones use successive letters, such as `de-muc-1b`. Availability zones are simulated until their required physical and operational independence exists.

Record topology as Ansible inventory metadata rather than in the autoinstall address ledger:

```yaml
cmp-01:
  ansible_host: 192.168.1.202
  region: de-muc-1
  availability_zone: de-muc-1a
  deployment_status: current
```

The address ledger remains responsible for provisioning identity and addresses. Wireless device names are detected at installation and verification time rather than stored as topology or provisioning metadata. Actual OpenStack region configuration belongs to the relevant topology epics, not to initial host installation.

## Onboarding scope

The epic covers these workstreams:

1. **Automatic provisioning:** bootstrap the operating system and apply the baseline host configuration automatically.
2. **Certificate authentication:** configure SSH certificate authentication for administrative and automation access.
3. **Automation privileges:** configure a dedicated Ansible automation account with passwordless sudo through managed sudoers configuration.
4. **Simulated OOB access:** provide a management-access path over the home WLAN and document its dependencies and limitations.
5. **Ansible IaC:** prepare inventory, role-aware variables, and reusable baseline configuration for management, Ceph, and compute hosts. The `common` role applies shared packages, health collection, persistent logs, and security updates before role-specific configuration.
6. **Switch partitioning:** configure the required VLANs on the managed switch.
7. **Role-specific networking:** configure host LAN interfaces and VLANs according to the assigned host type.
8. **Host metrics:** enable Prometheus metrics collection on every onboarded host.
9. **Central observability:** install and configure Prometheus and Grafana on the first management node.

Detailed tasks and implementation choices will be refined in issues linked to epic #2.

The common role leaves `openipmi.service` unmanaged by default. Set `common_openipmi_supported: false` only after reviewing the host and confirming that it has no usable IPMI hardware or `/dev/ipmi*` device. On those hosts Ansible stops and masks the unsupported service and clears its stale failed state; the Prometheus service-failure alert remains enabled and clears after the next metrics refresh. New or unknown hosts retain the safe default until their hardware is reviewed.

## Access and privilege model

### SSH certificates

SSH certificate authentication is the intended mechanism for administrative and Ansible access. The implementation must define how the SSH certificate authority is protected and how certificates are issued, rotated, and revoked.

The certificate design should also evaluate host certificates signed by a trusted host CA. That would let an intentionally reinstalled host replace its SSH key without requiring every administration machine to replace a cached host key. Until then, `h0me-host verify HOSTNAME --reset-host-key` is the explicit recovery path after physical confirmation; it uses the configured private-key override and never bypasses host-key verification or replaces keys automatically.

Certificate authentication replaces ordinary password-based automation access; it should not be treated as a substitute for protecting the signing authority or the automation account.

### Passwordless sudo for automation

The dedicated Ansible automation account will be allowed to perform its required sudo operations without an interactive password prompt. This corresponds to a managed `NOPASSWD` sudoers policy.

This privilege is intentionally limited to the automation identity. The implementation should minimize the account's exposure, protect its credentials and certificates, and avoid storing private keys, signing keys, or other secrets in the repository.

## Simulated out-of-band management

The home WLAN provides the initial path for remote administration and recovery-oriented access. It simulates some operational aspects of an out-of-band management network, but it is **not** equivalent to dedicated BMC infrastructure or an independent management fabric.

The design must record dependencies such as WLAN availability, home-router health, host operating-system state, power, and any shared switching. If the host OS or the home network is unavailable, this path may also be unavailable.

The relationship between the WLAN path, wired management interfaces, and switch VLANs will be defined in the network design.

## LAN and VLAN configuration

The managed switch will be partitioned into VLANs for the approved logical traffic domains. Host interfaces will then be configured according to their roles. Switch discovery, management bootstrap, and recovery are recorded in [MikroTik switching](mikrotik-switching.md).

The initial connectivity requirements are:

| Host type | Logical connectivity to consider |
| --- | --- |
| Management | Management and automation access, WLAN-based simulated OOB path, metrics collection, and required external access |
| Ceph | Management access, storage-client traffic, Ceph cluster replication/recovery traffic, and metrics |
| Compute | Management access, tenant-overlay traffic, storage-client traffic, virtual-machine migration, and metrics |

This table describes logical requirements, not a final VLAN allocation. A traffic domain does not automatically require a dedicated VLAN, and metrics traffic does not necessarily require its own network.

The initial CRS326 assignments are VLAN 10 for management and metrics on dedicated subnet `192.168.10.0/24`, VLAN 20 for tenant overlay, VLAN 30 for storage client, VLAN 40 for storage cluster, and VLAN 50 for compute migration. `mgmt-01` uses `enp2s0.10` with `192.168.10.11/24` on switch `ether2`; `cmp-01` uses `enp1s0.10`, `.20`, `.30`, and `.50` with `192.168.10.12`, `192.168.20.211`, `192.168.30.211`, and `192.168.50.211` on switch `ether9`; `ceph-01` uses `enp2s0.10`, `.30`, and `.40` with `192.168.10.13`, `192.168.30.212`, and `192.168.40.212` on switch `ether17`; `ceph-02` uses `enp1s0` with `192.168.10.14/24`, `192.168.30.213/24`, and `192.168.40.213/24` on `ether18`; `ceph-03` uses `enp1s0` with `192.168.10.15/24`, `192.168.30.214/24`, and `192.168.40.214/24` on `ether19`. All hosts retain their Wi-Fi addresses and default routes as recovery paths. The full switch and connection design is recorded in [MikroTik switching](mikrotik-switching.md).

After this networking baseline is verified, Ceph hosts use the guarded cephadm prerequisites, control-plane, and OSD initialization process in [Ceph cluster architecture and operations](ceph-cluster.md). New storage hosts must become current through the normal onboarding process before any contact and require separate disk discovery and destructive approval.

Management hosts assigned the OpenStack controller role use the focused `openstack.yml` workflow in [OpenStack controller](openstack-controller.md). After the host is current and its reviewed Kolla controller/network/storage/monitoring role mappings exist, `./h0me-openstack apply HOST` performs prerequisites, Kolla deployment, credential protection, listener hardening, and validation. The command does not replace the separate multi-controller HA design.

**Subnet-assignment warning:** never assign the same IP subnet to a host's Wi-Fi/OOB interface and a wired management VLAN. The overlapping connected routes cause ambiguous source/interface selection, failed ARP and return traffic, and apparent OOB loss. Assign a distinct subnet to each management path and add routes only through an explicit gateway design.

Remaining decisions for later host roles include final trunk/access-port behavior for additional services, WLAN integration details, and shared interfaces. Each host should receive only the connectivity required by its assigned role and approved shared services.

## Prometheus and Grafana

Every onboarded host must expose the metrics selected during implementation and be registered as a Prometheus scrape target.

The first management node now hosts Prometheus for target configuration, metric scraping, storage, querying, and baseline alert evaluation; Alertmanager for internal alert grouping and inspection; and Grafana for provisioned dashboards and Alertmanager access. Every current host runs node exporter on TCP port `9100`, and Prometheus scrapes it every 15 seconds with host, role, region, and zone labels. A common host-local timer also exports SMART health, reboot status, pending updates, and collector freshness through node exporter's textfile collector. All management browser interfaces listen on loopback and are accessed through SSH forwarding. External notification delivery remains follow-up work.

The monitoring design must include all management, Ceph, and compute hosts in its target inventory and alert rules. Retention, shared-user authentication, HTTPS access, network exposure, and notification channels remain implementation decisions. See [Bare-metal host monitoring](bare-metal-monitoring.md) for the implemented data flow, dashboard access, alert testing, operational verification, and security boundary.

A single first management node is an initial laboratory convenience, not a highly available monitoring deployment.

## Completion outcomes

Epic #2 is complete when:

- the documented process can onboard each supported host type repeatably;
- SSH certificate authentication and passwordless automation sudo work as designed;
- WLAN-based management access and its limitations are documented and tested;
- switch and host configuration provide the approved role-specific LAN/VLAN connectivity;
- all onboarded hosts are scraped by Prometheus and visible in Grafana; and
- the corresponding configuration is reviewable Infrastructure as Code maintained through GitHub Flow.

These outcomes establish an operational baseline. They do not establish production-grade availability, security certification, or SCS conformance.
