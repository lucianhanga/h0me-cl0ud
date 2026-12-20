# OpenStack controller

Ticket #148 establishes the first persistent OpenStack control plane on `mgmt-01`. The selected deployment uses **Kolla-Ansible 21.3.0** and **OpenStack 2025.2**. It is a single-controller increment: no compute host is configured, no VM is created, Ceph is not integrated, and high availability is not claimed.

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

The controller runs MariaDB, RabbitMQ, Memcached, Keystone, Glance, Placement, Nova API/conductor/scheduler, Neutron/OVN, and Horizon. Heat, Cinder, Kolla monitoring, central logging, HAProxy, ProxySQL, and keepalived are disabled. Kolla 2025.2 enables ProxySQL with MariaDB by default, so `enable_proxysql: "no"` is explicit; otherwise its load-balancer role also starts HAProxy and conflicts with MariaDB on port 3306.

OpenStack management traffic uses `enp2s0.10`. The physical `enp2s0` trunk is never attached to OVS because it carries management VLAN 10. Neutron instead uses the unnumbered dummy `kolla-external` interface. This satisfies the controller's external-bridge requirement without changing physical networking, but it provides no tenant or external connectivity.

`cmp-01` appears only as the future compute member required by Kolla's Nova inventory prechecks. Kolla host actions are limited to `mgmt-01`; prechecks can perform a read-only delegated fact lookup for the declared compute member, but no compute configuration or enrollment is intended. Live checks require no `nova-compute` service or compute containers. `enable_nova_libvirt_container: "no"` also disables Kolla's delegated libvirt image probes during this controller-only stage; the later compute design must explicitly re-enable and validate the appropriate hypervisor services.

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

The directory and secret files use restrictive permissions. Do not print or commit passwords or cloud credentials, and do not place them in `.env`. The optional `docker_registry_password` remains blank because public images are used.

The Kolla virtual environment uses Python 3.12 and its own compatible `ansible-core` (`>=2.18,<2.20`). It is isolated from both the repository's newer system Ansible and macOS Python 3.15.

## Operations

For normal deployment or convergence, run the focused workflow from `ansible/`:

```bash
./h0me-openstack apply mgmt-01
```

The equivalent direct Ansible command is:

```bash
ansible-playbook playbooks/openstack.yml --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin
```

`openstack.yml` targets only `management:&current` and uses `serial: 1`. Its `openstack_prerequisites` role validates reviewed host addressing and capacity, then `openstack_controller` runs setup, Kolla bootstrap, prechecks, deployment, protected credential generation, OVN listener hardening, and container/API validation. Kolla output is suppressed inside this role because upstream task output can contain generated secrets; use the raw stages below for detailed recovery diagnostics.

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

Validated on 2026-12-20:

- The successful controller deployment completed with `ok=294`, `failed=0`. The complete `apply mgmt-01` convergence then completed with `ok=23`, `changed=3`, `failed=0`; the three changes were Kolla convergence and the two expected OVN listener corrections. Password and CLI-credential hashes were unchanged.
- The standalone check completed with `ok=39`, `changed=0`, `failed=0` and passed Keystone token/catalog, enabled/up Nova control services without compute enrollment, live Neutron OVN agents, management-only OVN listeners, Glance, authenticated Placement, and Horizon HTTP.
- All 29 Kolla containers were running. No container was exited, dead, or unhealthy; HAProxy, ProxySQL, keepalived, and `nova-compute` were absent. OVN ports `6641`/`6642` listened only on `192.168.10.11`, OVS port `6640` on loopback, and the management/Wi-Fi routes remained unchanged.
- Post-deployment audits passed on `mgmt-01` (`ok=164`, `changed=0`, `failed=0`) and `cmp-01` (`ok=31`, `changed=0`, `failed=0`). Docker and compute enrollment remained absent from `cmp-01`.
- Repository validation passed 61 Ruby tests with 407 assertions, all 15 role test directories, every listed playbook syntax check, production lint across 74 files, release validation, and documentation validation across 58 Markdown files and 206 links.

## Current limitations

- One controller is a single point of failure; there is no floating VIP, HAProxy, ProxySQL, keepalived, or tested failover.
- Initial API/Horizon traffic uses the trusted management VLAN without Kolla TLS. Browser access is through SSH forwarding. This is an explicit lab limitation, not production security guidance.
- The dummy external interface provides no working provider/tenant/external network.
- No compute service, VM, live migration, image upload, or workload acceptance has been performed.
- Glance and Nova are not integrated with Ceph. RBD client integration remains #96 and requires separate least-privilege CephX identities.
- Existing Ceph clusters, pools, RGWs, and object credentials are untouched.
- Existing monitoring backups do not cover Kolla/OpenStack databases and configuration; controller backup and recovery testing remain separate work.
- Later controller expansion needs a quorum and failure-test design; adding `mgmt-02` alone would not establish safe HA.
