# OpenStack controller

Ticket #148 establishes the first persistent OpenStack control plane on `mgmt-01`. The selected deployment uses **Kolla-Ansible 21.3.0** and **OpenStack 2025.2**. It remains a single-controller increment with one reviewed compute node and one preserved local-disk VM. Epic #169 adds Ceph-backed Glance images, Cinder volumes, and Nova disks for new resources; high availability is not claimed.

## What Kolla-Ansible is

Kolla-Ansible is OpenStack's official Ansible-based deployment and lifecycle tool. It combines Ansible playbooks with Kolla's versioned container images to install host dependencies, render service configuration, start containers, and repeat deployment or reconfiguration consistently. It also provides prechecks, container checks, post-deploy credential generation, upgrades, and recovery commands.

Kolla-Ansible does not replace the repository's existing host baseline. Prometheus, Grafana, Alertmanager, monitoring backups, node exporter, and NUT remain managed outside Kolla. Containers and multiple controller hosts also do not automatically provide HA: database/message-queue quorum and failure testing require a separate design.

## Assessed capacity

The read-only assessment on 2026-12-20 found:

| Requirement/evidence | mgmt-01 |
| --- | --- |
| CPU | 4 threads |
| Memory | 11 GiB total, approximately 10 GiB available before deployment |
| Swap | 4 GiB, unused before deployment |
| Free root disk | Approximately 210 GiB |
| Host OS | Ubuntu 24.04.5 LTS, supported by Kolla-Ansible 2025.2 |
| Time | Synchronized |
| Container runtime | Absent initially; Kolla bootstrap installs Docker |
| Management | `enp2s0.10` at `192.168.10.11/24` |
| Recovery/default route | Wi-Fi through `192.168.1.1` |

Kolla's documented minimum is two network interfaces, 8 GiB RAM, and 40 GiB disk. The host meets the resource minimum, but the second interface is a deliberately unnumbered dummy for this controller-only stage rather than a working provider network.

## Selected services and boundaries

The controller runs MariaDB, RabbitMQ, Memcached, Keystone, Glance, Cinder API/scheduler/volume, Placement, Nova API/conductor/scheduler, Neutron/OVN, and Horizon. Cinder backup, Heat, Kolla monitoring, central logging, HAProxy, ProxySQL, and keepalived are disabled. Kolla 2025.2 enables ProxySQL with MariaDB by default, so `enable_proxysql: "no"` is explicit; otherwise its load-balancer role also starts HAProxy and conflicts with MariaDB on port 3306.

OpenStack management traffic uses `enp2s0.10`; Ceph client traffic uses `enp2s0.30` at `192.168.30.11/24`. The physical `enp2s0` trunk is never attached to OVS because it carries management VLAN 10. Neutron uses a persistent `kolla-external` veth in `br-ex`, paired with `kolla-nat` for the reviewed laboratory external path. This preserves physical networking while providing bounded tenant/external connectivity through #159; it is not provider-network redundancy.

`cmp-01` is the reviewed current compute member. Tickets #158–#159 configure compute and the verified VM resources/network. Ticket #160 leaves `h0me-test-01` ACTIVE with floating IP `192.168.100.13` after console/DHCP/metadata/SSH/DNS/HTTPS, soft-reboot, and Nova recovery acceptance. See [OpenStack compute and first VM](openstack-compute.md).

## Configuration and secrets

Versioned non-secret configuration is in `openstack/`:

- `globals.yml` — pinned release, images, service selection, and network choices;
- `inventory/controller` — controller and future-compute role mapping;
- `requirements.txt` — pinned Kolla-Ansible package;
- `passwords.example.yml` — blank upstream template, not credentials.

Private runtime configuration belongs in `~/private/h0me-cl0ud/openstack/`:

- `passwords.yml`, generated once and preserved by later setup/convergence;
- `globals.yml`, synchronized from the reviewed non-secret repository configuration on every Kolla action;
- `clouds.yaml` and the four `*-openrc*.sh` files, generated once by post-deploy for administrative CLI validation and shell-based clients respectively. Every generated credential file is protected with mode `0600`.
- `config/glance`, `config/cinder`, and `config/nova`, containing non-secret Ceph client configuration and pool-scoped CephX keyrings for Kolla's custom configuration. Keyrings are mode `0600`; secret-bearing reconciliation uses `no_log`.

The directory and secret files use restrictive permissions. Do not print or commit passwords or cloud credentials, and do not place them in `.env`. The optional `docker_registry_password` remains blank because public images are used.

The Kolla virtual environment uses Python 3.12 and its own compatible `ansible-core` (`>=2.18,<2.20`). It is isolated from both the repository's newer system Ansible and macOS Python 3.15.

## Ceph-backed services

Glance retains its file backend for the existing `h0me-cirros-0.6.3` image and uses `h0me-openstack-images` by default for new uploads. Cinder uses `h0me-openstack-volumes`; backup remains disabled. Nova uses `h0me-openstack-vms` only for new root disks and can access the Cinder pool for attachments. Separate `client.glance`, `client.cinder`, and `client.nova` identities use `aes256k` with exact pool-scoped `profile rbd` capabilities.

The Ceph-facing Glance/Cinder images on mgmt-01 and Nova compute/libvirt images on cmp-01 are built locally from pinned official digests with Tentacle `20.2.5` clients. Only those images use the `2025.2-h0me-ceph-20.2.5` tag. Other services retain the standard release tag; in particular, `nova_tag` is not overridden, and `nova-libvirt` preserves the stock root runtime user.

## Operations

For normal deployment or convergence, run the focused workflow from `ansible/`:

```bash
./h0me-openstack apply mgmt-01
```

The equivalent direct Ansible command is:

```bash
ansible-playbook playbooks/openstack.yml --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin
```

`openstack.yml` targets only `management:&current` and uses `serial: 1`. Its `openstack_prerequisites` role validates reviewed host addressing and capacity, `openstack_ceph` reconciles scoped identities/protected configuration and builds compatible Ceph-facing images, then `openstack_controller` runs setup, Kolla bootstrap, prechecks, deployment, protected credential generation, OVN listener hardening, and container/API validation. Kolla output is suppressed inside this role because upstream task output can contain generated secrets; use the raw stages below for detailed recovery diagnostics.

For a future management host, first review its normal host variables and addresses, mark it current only after installation, and add the matching reviewed Kolla controller, network, storage, and monitoring role mappings. Then run the same focused playbook with that host's limit. Planned hosts are rejected and never contacted. This automates installation and convergence, but it does not by itself design or prove HA: shared endpoints, database/message-queue quorum, failover, capacity, and recovery remain a separate multi-controller change. Only `mgmt-01` is deployed and tested here.

Kolla 2025.2 resets OVN NB/SB listeners to wildcard addresses during deployment. The focused role restores them to the host's reviewed management address and requires the OVS manager to remain unset. These listener-restoration changes are expected after a Kolla deployment. A raw deployment must therefore be followed by the focused playbook before considering network hardening complete.

### Recovery and advanced stages

The wrapper also exposes individual stages for diagnostics and recovery:

```bash
./h0me-openstack setup
./h0me-openstack prepare
./h0me-openstack bootstrap
./h0me-openstack prechecks
./h0me-openstack deploy
./h0me-openstack post-deploy
./h0me-openstack check
```

- `setup` installs the isolated toolchain and creates non-replacing private configuration.
- `prepare` asserts capacity/OS/network prerequisites and creates only the dummy interface; a repeated run must report zero changes.
- `bootstrap` installs Kolla's host dependencies and Docker.
- `prechecks` and `deploy` run Kolla's supported deployment path rather than ad-hoc container commands.
- `post-deploy` creates protected administrative CLI configuration once; later runs preserve existing credentials and enforce their file permissions.
- `check` verifies Kolla containers, management-only OVN listeners, and OpenStack APIs through the existing `kolla_toolbox` container. Credentials travel over SSH standard input, never command arguments or logs.

For Horizon:

```bash
./h0me-openstack tunnel
```

Open **http://localhost:8080**. Sign in as `admin` using `keystone_admin_password` from the protected private `passwords.yml`. Do not paste it into tickets, Git, logs, or chat.

## Validation evidence

Controller-only validation on 2026-12-20, before the #158 compute increment:

- The successful controller deployment completed with `ok=294`, `failed=0`. The complete `apply mgmt-01` convergence then completed with `ok=23`, `changed=3`, `failed=0`; the three changes were Kolla convergence and the two expected OVN listener corrections. Password and CLI-credential hashes were unchanged.
- The standalone check completed with `ok=39`, `changed=0`, `failed=0` and passed Keystone token/catalog, enabled/up Nova control services without compute enrollment, live Neutron OVN agents, management-only OVN listeners, Glance, authenticated Placement, and Horizon HTTP.
- All 29 Kolla containers were running. No container was exited, dead, or unhealthy; HAProxy, ProxySQL, keepalived, and `nova-compute` were absent. OVN ports `6641`/`6642` listened only on `192.168.10.11`, OVS port `6640` on loopback, and the management/Wi-Fi routes remained unchanged.
- Post-deployment audits passed on `mgmt-01` (`ok=164`, `changed=0`, `failed=0`) and `cmp-01` (`ok=31`, `changed=0`, `failed=0`). Docker and compute enrollment remained absent from `cmp-01`.
- Repository validation passed 61 Ruby tests with 407 assertions, all 15 role test directories, every listed playbook syntax check, production lint across 74 files, release validation, and documentation validation across 58 Markdown files and 206 links.

Ceph integration validation on 2026-12-23:

- The corrected raw management deployment completed `ok=327`, `failed=0`; focused management apply completed `ok=47`, `changed=4`, `failed=0`, including the two expected OVN listener corrections.
- Final controller and compute checks completed `ok=41` and `ok=19`, both with zero changes/failures. The management monitoring audit completed `ok=164`, `changed=0`, `failed=0`.
- Repeat Ceph-facing image builds kept identical IDs on both hosts with `changed=0`. Disabling BuildKit provenance prevents attestation-only manifest changes from restarting services on every convergence.
- Disposable acceptance completed `ok=3`, `failed=0`: the existing file-backed image remained readable, a new image appeared in `h0me-openstack-images`, a VM root disk appeared in `h0me-openstack-vms`, and a Cinder volume attached and appeared in `h0me-openstack-volumes`. Console/DHCP passed and all disposable resources were removed.
- The original `h0me-test-01` again passed ACTIVE/floating-IP, console, DHCP, metadata, SSH, DNS, and HTTPS checks. Ceph remained `HEALTH_OK` with 17 pools and 129 active+clean PGs.

## Ceph rollback guard

**Backend-disabling rollback is forbidden whenever any non-disposable Ceph-backed image, volume, or VM remains unless that resource is first explicitly migrated or deleted.** Delete the exact disposable acceptance resources before any rollback. Disabling Glance, Cinder, or Nova RBD backends does not migrate their data back to file or local storage and would strand retained workloads. Keep the existing Glance file backend and `h0me-test-01` local disk intact during convergence and recovery.

## Current limitations

- One controller is a single point of failure; there is no floating VIP, HAProxy, ProxySQL, keepalived, or tested failover.
- Initial API/Horizon traffic uses the trusted management VLAN without Kolla TLS. Browser access is through SSH forwarding. This is an explicit lab limitation, not production security guidance.
- External access uses a single management-host veth/NAT path with no provider-network redundancy or production security claim.
- One persistent test VM and one disposable Ceph-backed VM have passed lifecycle/network acceptance; multi-tenant workloads, additional compute failure tests, live migration, persistent image migration, and workload recovery remain unproven.
- `h0me-test-01` remains on local ephemeral storage; no existing-VM migration, live migration, evacuation, or Cinder backup is implemented.
- Existing RGW resources, object credentials, and pre-existing pools are unchanged; only the three dedicated OpenStack pools and their scoped identities were added.
- Existing monitoring backups do not cover Kolla/OpenStack databases and configuration; controller backup and recovery testing remain separate work.
- Later controller expansion needs a quorum and failure-test design; adding `mgmt-02` alone would not establish safe HA.
