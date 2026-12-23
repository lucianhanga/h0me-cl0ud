# Ceph RBD client for cmp-01 design

## Intent

Issue #96 connects `cmp-01` to the existing three-host Ceph cluster for block storage. It proves least-privilege CephX access and real RBD image I/O over VLAN 30 without changing OpenStack storage configuration. This is the prerequisite for a separately reviewed Glance/Cinder/Nova integration, not that integration itself.

## Current state and constraints

- Ceph Tentacle 20.2.5 is healthy on `ceph-01`, `ceph-02`, and `ceph-03`, with three MONs in quorum and nine OSDs.
- `h0me-ssd` and `h0me-hdd` already exist with host failure domains, size 2/min-size 1, eight PGs, and RBD application labels.
- `cmp-01` already uses `192.168.30.211/24` on VLAN 30 and keeps Wi-Fi recovery through `192.168.1.1`.
- `h0me-test-01` uses local ephemeral storage and must remain unchanged.
- The cluster permits only `aes256k`; do not weaken that policy or create a legacy `aes` credential. The client uses the official Ceph Tentacle 20.2.5 Noble repository and `rbd-nbd`, so no kernel upgrade or reboot is required.
- No CephFS/MDS deployment is needed for RBD. Ceph replication is not a backup, and host-failure tolerance remains unproven until #99 finishes.

## Approaches

1. **Separate client role and playbooks, selected.** Delegate CephX administration to `ceph-01`, configure `cmp-01` through a focused role, and use a separate explicit acceptance playbook for disposable image mutation. This preserves the existing cluster role and matches the Ceph-style apply/check workflow.
2. **Extend the existing Ceph cluster role.** Rejected because routine Ceph host reconciliation would unexpectedly modify compute clients and mix cluster and client lifecycles.
3. **Direct SSH commands.** Rejected by the operator. Every mutation, including image creation, raw-device I/O, unmapping, and deletion, must run through Ansible. Direct access is limited to read-only diagnostics.

## Design

### Client identity and configuration

Create or reconcile `client.cmp-01` with an `aes256k` key and:

- `mon 'profile rbd'`;
- one comma-separated OSD capability containing `profile rbd pool=h0me-ssd` and `profile rbd pool=h0me-hdd`.

No MDS, RGW, manager-administration, or wildcard pool capability is granted. Read the current identity and key type first; preserve its key when only capabilities change. Validate the final JSON without logging key material.

Install `ceph-common` and `rbd-nbd` 20.2.5 from Ceph's signed `debian-20.2.5` Noble repository, copy the non-secret cluster configuration from `ceph-01`, and write `/etc/ceph/ceph.client.cmp-01.keyring` as root-only mode `0600` with a trailing newline. Ceph's official client guidance recommends `ceph-common`, cluster configuration, and a protected keyring. The official capability reference defines `profile rbd` as the minimal RBD client profile with pool restriction.

### Read-only validation

The client setup verifies `HEALTH_OK`, the exact VLAN 30 address, the Wi-Fi default route, permitted RBD listing in both pools, and denied listing in `h0me-rgw-buckets-hot`. No pool, OSD, RGW, OpenStack, firewall, RouterOS, or VM configuration is changed.

### Disposable acceptance

A separate `ceph-rbd-acceptance.yml` playbook creates one unique 16 MiB image named `h0me-rbd-acceptance-cmp-01-<uuid>` in `h0me-ssd`. The image uses format 2 with only the `layering` feature for kernel-client compatibility.

The playbook maps the image through `rbd device map -t nbd`, resolves the actual device from `rbd device list -t nbd --format json`, and refuses ambiguity or an image/device mismatch. It writes 1 MiB of random disposable data, reads it back, and compares checksums. It never assumes `/dev/nbd0` and never touches a filesystem or existing block device. NBD uses the Tentacle user-space client and does not require kernel-RBD `aes256k` support.

An `always` block discovers any mapping for the unique image, unmaps it, verifies no mapping remains, deletes only that exact image, and verifies image absence. If unmapping cannot be verified, deletion is refused and the playbook fails safely. Normal client setup never runs this acceptance workflow.

### Operator interface

From `ansible/`:

```bash
./h0me-ceph apply-rbd-client
./h0me-ceph check-rbd
./h0me-ceph accept-rbd
```

All three target only `cmp-01` through reviewed playbooks and the existing SSH key handling. The acceptance command is explicit because it creates and deletes a test image and writes raw blocks.

## Validation and limitations

Use Python unit tests for CephX and mapped-device validators, Ruby wrapper tests, YAML assertions, Ansible syntax and lint, documentation/release validators, and live apply/idempotence checks. Run the acceptance workflow only after setup and read-only checks pass.

The result demonstrates client authentication, authorization, networking, mapping, I/O, and cleanup. It does not enable Ceph-backed OpenStack disks, snapshots, backup, live migration, evacuation, or production availability.

## References

- [Ceph client and CephX user management](https://docs.ceph.com/en/latest/rados/operations/user-management/)
- [RBD command and mapping reference](https://docs.ceph.com/en/latest/man/8/rbd/)
- [CephX cipher compatibility and older-client guidance](https://docs.ceph.com/en/latest/rados/configuration/auth-config-ref/)
- [Official Ceph package installation](https://docs.ceph.com/en/latest/install/get-packages/)
- [RBD-NBD user-space mapping](https://docs.ceph.com/en/latest/man/8/rbd-nbd/)
