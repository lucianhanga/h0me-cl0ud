# Implementation epics

The laboratory is organized into ten epics that implement the [real-data-center-to-lab mapping](lab-context.md#conceptual-role-mapping). Epic #2 establishes the shared host-onboarding foundation, while the other epics address specific infrastructure roles and capabilities. They are tracked as repository issues with the `epic` label and in the [h0me-cl0ud GitHub project](https://github.com/users/lucianhanga/projects/20).

The shared objective is to make each physical and software component play the same role it would in a genuine cloud. The objective is **not** to pretend that the lab offers production-grade availability.

## Epic traceability

| Epic | Real data-center role | h0me-cl0ud laboratory target |
| --- | --- | --- |
| [#2 — Add new hosts to the data center](https://github.com/lucianhanga/h0me-cl0ud/issues/2) | Adding and integrating new physical hosts | [Automated, role-aware onboarding](host-onboarding.md) for management, Ceph, and compute hosts |
| [#3 — Ceph storage cluster](https://github.com/lucianhanga/h0me-cl0ud/issues/3) | Dedicated Ceph storage servers | Three mini PCs running Ceph |
| [#4 — MikroTik switching environment](https://github.com/lucianhanga/h0me-cl0ud/issues/4) | Redundant top-of-rack or leaf-spine fabric | [MikroTik discovery, management access, and switching](mikrotik-switching.md) |
| [#5 — OpenStack controller hosts](https://github.com/lucianhanga/h0me-cl0ud/issues/5) | Dedicated controller servers | Smaller hosts or virtual machines providing OpenStack controller services |
| [#6 — Network gateways](https://github.com/lucianhanga/h0me-cl0ud/issues/6) | Network gateway appliances or servers | Virtualized or small physical gateways |
| [#7 — Remote management access](https://github.com/lucianhanga/h0me-cl0ud/issues/7) | Separate out-of-band management network | SSH and available remote-management alternatives |
| [#8 — Laboratory network capacity](https://github.com/lucianhanga/h0me-cl0ud/issues/8) | 25/100 GbE high-speed connectivity | Initially 1 GbE with selective 2.5/10 GbE |
| [#9 — Reusable host provisioning](https://github.com/lucianhanga/h0me-cl0ud/issues/9) | Automated bare-metal provisioning | Ansible-based reusable host provisioning |
| [#10 — Simulated availability zones](https://github.com/lucianhanga/h0me-cl0ud/issues/10) | Multiple availability zones | Simulated host groups and failure domains, initially `de-muc-1a` |
| [#11 — Future second location](https://github.com/lucianhanga/h0me-cl0ud/issues/11) | Geographically distributed regions | Current Munich region `de-muc-1` and planned Timișoara region `ro-tsr-1` |

The laboratory targets describe intended roles and directions. They are not mandatory SCS components, an approved bill of materials, or evidence that production-equivalent redundancy exists.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/cloud-topology-dark.svg">
  <img src="images/cloud-topology-light.svg" alt="Current Munich hosts are mgmt-01, cmp-01, ceph-01, ceph-02, and ceph-03; planned Munich hosts are mgmt-02 and cmp-02. Timișoara is planned.">
</picture>

The current Munich deployment and planned Timișoara deployment provide geographic context for the epics. Current Munich hosts are `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03`; `mgmt-02` and `cmp-02` remain planned. Simulated zone labels do not satisfy production availability requirements by themselves.

## Completed cross-cutting operations

The role-focused epics are complemented by completed **epic #56 — Monitoring backup and recovery**. Its linked tickets #57–#62 established recovery objectives, consistent Grafana/Alertmanager backups, fresh-history Prometheus recovery, encrypted Azure storage and retention, isolated and controlled restoration, and [operational metrics, alerts, dashboards, and runbooks](monitoring-backup-recovery.md). Full hardware-replacement RTO remains explicitly unmeasured; completion does not imply production-grade disaster recovery.

Within **epic #3**, ticket **#97 — Add Ceph health, capacity, and OSD observability** connects read-only MGR metrics from all three Ceph hosts to the existing Prometheus, Alertmanager, and Grafana stack. Ticket **#136 — Deploy a resilient SSH-forwarded Ceph dashboard** adds three MONs in quorum, one active/two standby MGRs, management-only HTTPS dashboard listeners, protected admin credentials, and manual alternate-host access. The [Ceph operations guide](ceph-cluster.md) documents the provisioned Grafana dashboard, native dashboard, seven synthetic-tested alerts, and current failure boundaries. A supervised MGR-only failover verified manager switching, fresh telemetry, and manual alternate-host dashboard access; host failure, MON quorum loss, and OSD recovery remain untested. Shared USB dependencies, pool size 2/min-size 1, and the single mgmt-01 monitoring stack remain limitations. This does not complete RBD client integration or recovery testing.

## Active cloud control-plane work

Within **epic #5**, ticket **#148 — Deploy the initial OpenStack controller on mgmt-01** uses pinned Kolla-Ansible 21.3.0 and OpenStack 2025.2 for a single controller with existing monitoring/NUT services outside Kolla. A focused, serial `openstack.yml` playbook and `h0me-openstack apply HOST` command provide Ceph-style management-node preparation, deployment, listener hardening, and validation for reviewed current inventory entries. The [OpenStack controller guide](openstack-controller.md) explains Kolla-Ansible, assessed capacity, private configuration, deployment and validation commands, and the dummy external-interface and management-HTTP limitations. It does not configure compute, integrate Ceph, create workloads, or claim HA.

**Epic #156 — Enable OpenStack compute and the first VM** is implemented through tickets #157–#160. It provides assessment/design, validated Nova compute/KVM/libvirt/OVN, checksum-verified resources and scoped external NAT, and `h0me-test-01` ACTIVE on cmp-01 with floating IP `192.168.100.13`. Console/DHCP/metadata/SSH/DNS/HTTPS, soft reboot, and Nova recovery passed. The [compute and first-VM guide](openstack-compute.md) records operations and evidence. The VM remains available for inspection; local storage and one NAT path do not establish Ceph integration, live migration, HA, or production readiness.

Within **epic #3**, ticket **#96 — Configure and validate an RBD pool and cmp-01 client access** now provides a least-privilege `aes256k` CephX identity and Tentacle 20.2.5 `ceph-common`/`rbd-nbd` client on `cmp-01`. The workflow validates both approved RBD pools, denies RGW access, and passes repeated disposable-image checksum I/O and verified unmap/delete cleanup. This proves direct client access only; the first VM stays on local ephemeral storage. Recovery work #98 and failure validation #99 remain open.

**Epic #169 — Integrate Ceph-backed storage with OpenStack** is implemented through tickets #170 and #171. It adds dedicated SSD pools and scoped `aes256k` identities for Glance, Cinder, and Nova; direct management storage networking; reproducible Tentacle-enabled Kolla images; and Ansible-only lifecycle acceptance. New images, volumes, and VM root disks use RBD while the existing image remains readable and `h0me-test-01` stays on local storage. Disposable acceptance verified all three pools, console/DHCP, attachment, and complete cleanup. Cinder backup, existing-VM migration, live migration, HA, and workload recovery remain outside its scope.

## Active cross-cutting operations

**Epic #72 — UPS power protection and graceful shutdown** is in progress for the Eaton 5E Gen2 5E700UD. Its tickets #73–#80 cover measured load/runtime, secured NUT primary/secondary deployment, ordered shutdown, telemetry, alerts, supervised power testing, and operational documentation. Ticket #73 has verified USB/NUT compatibility and read-only local telemetry through the management `nut` role; ticket #77 adds allowlisted Prometheus metrics and the **UPS power health** Grafana dashboard through the existing SSH tunnel, and #78 adds seven synthetic-tested power alerts with response runbooks. Representative load/runtime and safe shutdown margins remain unmeasured. No automatic shutdown or forced power test is enabled. See [UPS power protection](ups-power-protection.md).

## Working with epics

- Keep each epic focused on its data-center role and its relationship with the other roles.
- Refine implementation work into smaller, linked issues with explicit dependencies, decisions, and acceptance criteria.
- Use the project board as the current source of status; new epics start in `Todo` and move through the documented lifecycle.
- Make repository changes on topic branches and submit them through pull requests using GitHub Flow.
- Record important implementation decisions and limitations in the repository documentation rather than leaving them only in issue discussions.
- Do not treat simulated host groups or a future second location as independent availability zones or regions until the required physical and operational independence actually exists.

Detailed phases and acceptance criteria are refined in each epic. Epic #2 defines the initial [host-onboarding baseline](host-onboarding.md); its remaining implementation choices will be settled in linked issues.
