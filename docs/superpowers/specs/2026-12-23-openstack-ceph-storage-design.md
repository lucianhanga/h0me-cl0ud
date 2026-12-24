# OpenStack–Ceph storage integration design

## Intent

Epic #169 connects the working three-host Ceph Tentacle 20.2.5 cluster to the existing Kolla-Ansible OpenStack 2025.2 deployment. New Glance images, Cinder volumes, and Nova ephemeral disks will use dedicated RBD pools while the existing image and VM remain usable. This proves storage integration, not backup, live migration, evacuation, high availability, or production-grade failure tolerance.

## Completed foundation

- #148 deployed the single controller on `mgmt-01`; #157–#160 deployed compute and `h0me-test-01` on `cmp-01`.
- #96 installed the Tentacle client and validated scoped RBD/NBD I/O on `cmp-01`.
- Ceph has three MONs in quorum, three MGRs, nine up/in OSDs, and 105 active+clean PGs.
- `h0me-test-01` uses local ephemeral storage. Glance uses its file backend, and Cinder is disabled.

## Goals

- Create dedicated SSD pools for Glance images, Cinder volumes, and Nova ephemeral disks.
- Use separate least-privilege `aes256k` CephX identities for Glance, Cinder, and Nova.
- Configure all services through Kolla-Ansible and protected custom configuration.
- Preserve the existing Glance file backend and `h0me-test-01`; use Ceph as the default for new resources.
- Validate new image, volume, and VM storage lifecycles through Ansible.

## Non-goals and anti-goals

- No global cipher downgrade, RGW changes, tenant/external-network changes, or OpenStack VM migration.
- No ad-hoc container configuration or direct Ceph/OpenStack mutations outside Ansible.
- No Cinder backup integration, workload backup claim, live migration, evacuation, HA, or production availability claim.
- No deletion or modification of `h0me-test-01`, its local disk, existing networks, or existing image.

## Approaches

1. **Integrated rollout with backward-compatible Glance, selected.** Add three pools and identities, enable all three RBD backends, retain Glance file storage, and deploy through the existing management/compute playbooks. This provides the complete integration while protecting existing resources.
2. **Glance-only, then Cinder/Nova later.** Lower first-step scope, but leaves the main compute-storage use case unfinished and repeats Kolla convergence.
3. **Replace Glance file storage or migrate the existing VM.** Rejected because it risks the running workload and exceeds the requested integration scope.

## Pool and identity design

Use the existing health-gated Ceph pool workflow with eight PGs, host failure domains, SSD CRUSH classes, size 2/min-size 1, autoscaler off, and application `rbd`:

| Purpose | Pool | CephX identity | OSD capabilities |
| --- | --- | --- | --- |
| Glance images | `h0me-openstack-images` | `client.glance` | `profile rbd pool=h0me-openstack-images` |
| Cinder volumes | `h0me-openstack-volumes` | `client.cinder` | `profile rbd pool=h0me-openstack-volumes` |
| Nova ephemeral disks | `h0me-openstack-vms` | `client.nova` | `profile rbd pool=h0me-openstack-vms`, `profile rbd pool=h0me-openstack-volumes` |

Each identity receives `mon 'profile rbd'` and `aes256k`; no RGW, MDS, manager-administration, or wildcard pool access is granted. Nova additionally accesses the Cinder volume pool for persistent-volume attachment. Reuse the existing CRUSH rule creation and final policy validation; do not alter existing pools or RGW resources.

## Management storage network and compatible images

`mgmt-01` requires direct access to Ceph's public network. Add tagged VLAN 30 to switch port `ether2` and configure `enp2s0.30` at `192.168.30.11/24` through the existing `openstack_network_node` role and RouterOS playbook. Preserve VLAN 10, VLAN 20, and Wi-Fi recovery routing.

The stock Glance and Nova images contain Ceph Squid 19.2.3 libraries, which cannot authenticate with the cluster's `aes256k` policy. Do not use legacy `aes` or deploy those incompatible clients. Build only the Ceph-facing images from pinned official base-image digests with exact `20.2.5-1noble` packages and the checksummed Ceph release key:

- `glance-api`, `cinder-api`, `cinder-scheduler`, and `cinder-volume` on `mgmt-01`;
- `nova-compute` and `nova-libvirt` on `cmp-01`.

Preserve each stock image's runtime user: `nova-compute` uses `nova`, while `nova-libvirt` must remain `root` for its startup permission and hypervisor operations.

Use the service-specific tag `2025.2-h0me-ceph-20.2.5` through `glance_tag`, `cinder_tag`, `nova_compute_tag`, and `nova_libvirt_tag`. Other OpenStack images retain their existing tags and are not rebuilt; `nova_tag` remains at the standard release because it also selects unmodified API, scheduler, conductor, console, and SSH images. Docker builds are local, reproducible from versioned Dockerfiles with `--provenance=false` so cached repeat builds retain the same image IDs, and require no registry or unreviewed `openstack_tag` change. Validate the client versions inside the built images before Kolla deployment.

## Kolla configuration

Set in versioned `openstack/globals.yml`:

```yaml
glance_backend_file: "yes"
glance_backend_ceph: "yes"
enable_cinder: "yes"
enable_cinder_backup: "no"
cinder_backend_ceph: "yes"
nova_backend_ceph: "yes"
ceph_glance_pool_name: "h0me-openstack-images"
ceph_cinder_pool_name: "h0me-openstack-volumes"
ceph_nova_pool_name: "h0me-openstack-vms"
ceph_nova_user: "nova"
glance_tag: "2025.2-h0me-ceph-20.2.5"
cinder_tag: "2025.2-h0me-ceph-20.2.5"
nova_compute_tag: "2025.2-h0me-ceph-20.2.5"
nova_libvirt_tag: "2025.2-h0me-ceph-20.2.5"
```

Glance file storage remains enabled for the existing image, while Kolla selects Ceph as the default for new uploads. Cinder backup is explicitly disabled to avoid a separate backup-pool/identity requirement.

Create protected custom configuration under `~/private/h0me-cl0ud/openstack/config/`:

- `glance/ceph.conf` and `glance/ceph.client.glance.keyring`;
- `cinder/ceph.conf` and `cinder/cinder-volume/ceph.client.cinder.keyring`;
- `nova/ceph.conf`, `nova/ceph.client.nova.keyring`, and `nova/ceph.client.cinder.keyring`.

Strip leading tabs from the non-secret Ceph configuration because Kolla's INI parser rejects them. Source keyrings are mode `0600`; secret-bearing Ansible tasks use `no_log`. Existing private globals, passwords, and CLI credentials remain unchanged.

## Deployment sequence

1. Apply `ceph.yml` on `ceph-01` to create and validate the three pools through the existing health-gated role.
2. Include a focused `openstack_ceph` role in the management and compute playbooks to reconcile CephX identities and protected custom configuration before Kolla deployment.
3. Apply management and compute through the existing `h0me-openstack apply` commands. Kolla performs supported rendering, service enablement, and container lifecycle operations.
4. Validate controller/compute containers, Ceph health, exact CephX capabilities, and original VM health before acceptance.

No direct SSH mutation is permitted. All CephX, pool, configuration, deployment, and acceptance changes run through Ansible.

## Acceptance design

Use separate disposable resources only:

- Upload `h0me-cirros-ceph-0.6.3` and verify it is active in `h0me-openstack-images`; retain the existing `h0me-cirros-0.6.3` file-backed image and verify it remains readable.
- Launch `h0me-ceph-test-01` with an RBD root disk in `h0me-openstack-vms`, using the existing tenant network/security group and no floating IP.
- Create a 1 GiB disposable Cinder volume, attach it to the new VM, verify it in `h0me-openstack-volumes`, then detach and delete it.
- Verify the new VM console/network and actual storage placement, then delete only the new VM, volume, and uploaded image.

Normal convergence must not delete acceptance resources. Cleanup is explicit, ordered, and verifies final absence. The original VM and all pre-existing resources are excluded by exact names.

## Rollback and limitations

Before rollback, delete disposable resources. If service convergence fails, preserve the existing Glance file backend and VM, disable the three RBD backends through reviewed Ansible configuration, and reconverge without deleting Ceph data or changing the global cipher policy. **Backend-disabling rollback is forbidden whenever any non-disposable Ceph-backed image, volume, or VM remains unless that resource is first explicitly migrated or deleted.** Rollback does not automatically migrate new Ceph-backed workloads back to local storage.

Ceph size 2/min-size 1, shared USB dependencies, a single controller, and one compute host remain constraints. This integration does not create backup coverage, live migration, evacuation, HA, or tested host-failure tolerance. #98/#99 and controller/workload recovery remain separate work.

## References

- [Kolla-Ansible external Ceph guide](https://docs.openstack.org/kolla-ansible/latest/reference/storage/external-ceph-guide.html)
- [CephX user and key management](https://docs.ceph.com/en/latest/rados/operations/user-management/)
- [CephX cipher compatibility](https://docs.ceph.com/en/latest/rados/configuration/auth-config-ref/)
