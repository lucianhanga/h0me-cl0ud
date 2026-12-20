# Single-controller OpenStack design

## Intent

Deploy the first persistent OpenStack control plane on `mgmt-01` using Kolla-Ansible. This increment covers prerequisite assessment, controller deployment, and health validation only. It does not configure `cmp-01`, integrate Ceph, or claim high availability.

## What Kolla-Ansible is

Kolla-Ansible is the official OpenStack deployment tool that combines Ansible playbooks with Kolla's versioned OpenStack container images. It installs host dependencies, renders service configuration, starts containers, and provides repeatable deployment, reconfiguration, upgrade, and recovery commands. It does not replace the existing host Ansible baseline, and it does not itself make one controller highly available.

## Current evidence

- `mgmt-01` has four CPU threads, 11 GiB RAM, approximately 10 GiB available memory, 4 GiB unused swap, and 210 GiB free disk.
- Ubuntu 24.04.5 LTS is supported by Kolla-Ansible 2025.2.
- Time is synchronized. Docker and Podman are absent.
- Wi-Fi retains the default route; `enp2s0.10` provides management at `192.168.10.11/24`.
- Existing Prometheus, Alertmanager, Grafana, node exporter, backups, and NUT listeners must remain outside Kolla.

## Selected versions and boundaries

- Pin `kolla-ansible==21.3.0` and `openstack_release: "2025.2"`; do not track master.
- Use Ubuntu container images on the Ubuntu host.
- Use Kolla's isolated Python 3.12 virtual environment because its supported `ansible-core` is `>=2.18,<2.20`, unlike the repository's newer system Ansible.
- Deploy MariaDB, RabbitMQ, Memcached, Keystone, Glance, Placement, Nova API/conductor/scheduler, Neutron/OVN, and Horizon.
- Disable Heat, Cinder, Kolla monitoring, central logging, HAProxy, ProxySQL, and keepalived in this increment.
- Use the controller's own management address as the endpoint because no floating VIP or HA proxy exists.
- Declare `cmp-01` only as the future compute inventory member required by Kolla Nova prechecks, and limit every Kolla host action to `mgmt-01`; allow read-only delegated fact lookup but do not configure compute.
- Disable the Nova libvirt container and its delegated image probes until the separate compute implementation; re-enable them only with the reviewed hypervisor design.

## Networking

Use `enp2s0.10` for OpenStack management traffic. Do not attach the physical `enp2s0` trunk to OVS because it carries management VLAN 10. Create an unnumbered dummy interface named `kolla-external` for Neutron's required external bridge during the controller-only stage. It provides no tenant or external connectivity claim and will be replaced by a separately reviewed provider-network design before compute/network acceptance.

The initial service APIs and Horizon use the trusted management VLAN without public/Wi-Fi exposure. Operators use SSH forwarding for browser access. Management-plane HTTP without Kolla TLS is an explicitly accepted initial lab limitation, not a production security claim.

## Configuration and secrets

Version non-secret globals and inventory in `openstack/`. Keep the Kolla virtual environment and installed collections Git-ignored. Generate and retain private configuration under `~/private/h0me-cl0ud/openstack/`:

- `passwords.yml`, generated once and never rotated by convergence;
- `globals.yml`, synchronized from reviewed repository configuration on every Kolla action;
- `clouds.yaml` and four `*-openrc*.sh` files, generated once by post-deploy for administrative CLI checks.

The directory is mode 0700 and sensitive files mode 0600. Do not print or commit passwords, cloud credentials, or generated configuration containing secrets. Existing host monitoring and NUT credentials are untouched.

## Approaches considered

- **Selected: Kolla-Ansible containers on mgmt-01.** Repeatable lifecycle, supported host OS, and lower overhead than a controller VM.
- **Rejected: DevStack.** Intended for development/test environments rather than persistent service lifecycle.
- **Rejected: OSISM for the first increment.** Broader operational framework than needed to establish one controller.
- **Deferred: HA controllers and Ceph-backed services.** Require separate quorum, capacity, RBD-client, CephX, migration, and failure-test designs.

## Repeatable management-node onboarding

The operator workflow must resemble Ceph: after reviewing the host and inventory changes, one focused playbook performs preparation, Kolla bootstrap/prechecks/deployment, protected credential generation, listener hardening, and validation. Add `ansible/playbooks/openstack.yml` and an `openstack_controller` role, with `h0me-openstack apply HOST` as the guarded equivalent. The role delegates Kolla's supported lifecycle commands to the deployment workstation and uses `serial: 1` to avoid concurrent controller deployments. Raw wrapper stages remain available for recovery.

The alternatives are to retain several manual Kolla commands, which does not meet the onboarding requirement, or to reimplement OpenStack service installation directly in repository Ansible roles, which would duplicate Kolla and lose its supported lifecycle. The selected playbook orchestrates Kolla rather than replacing it.

Current management hosts come from `management:&current`; planned hosts are never contacted. A host must exist in the normal current-management inventory and have reviewed Kolla controller, network, storage, and monitoring role mappings. Adding a host to an inventory does not establish HA: shared endpoints, database/message-queue quorum, failover, capacity, and recovery still require a separately reviewed multi-controller design. No `mgmt-02` contact or HA claim belongs to this increment.

Kolla 2025.2 resets OVN NB/SB listeners to wildcard addresses during deployment. The focused role reapplies management-only OVN NB/SB listeners after every Kolla deployment, requires the OVS manager to remain unset, then verifies them. Those restoration changes are expected and must be distinguished from configuration drift.

## Implementation and acceptance

1. Add a guarded `h0me-openstack` wrapper for setup, host preparation, bootstrap, prechecks, deploy, post-deploy, health checks, and Horizon forwarding.
2. Prepare only the dummy interface and assert capacity/OS/network prerequisites through Ansible.
3. Run Kolla bootstrap, prechecks, deploy, and post-deploy in order. Do not weaken failed checks.
4. Verify containers, Keystone authentication, service catalog, Nova services, Neutron agents, Glance, Placement, and Horizon HTTP through the existing host.
5. Repeat convergence and require no unplanned credential/configuration changes.
6. Document capacity evidence, exact versions, commands, current limitations, and the fact that no compute VM or Ceph integration exists yet.
