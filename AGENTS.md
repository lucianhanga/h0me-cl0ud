# Shared agent guidance

## Project intent

h0me-cl0ud is a documentation-first home laboratory for learning how cloud infrastructure roles fit together. Do not claim production-grade availability, independent regions or zones, or SCS certification from logical labels alone.

## Sources of truth

- `docs/cloud-architecture.md`: architecture concepts and constraints.
- `docs/host-onboarding.md`: host identity, topology naming, access, and onboarding rules.
- `docs/mikrotik-switching.md`: MikroTik discovery, management access, recovery, and switching rules.
- `docs/local-development-environment.md`: persistent private data, local setup, dongles, and archive backup/recovery.
- `docs/ups-power-protection.md`: Eaton USB/NUT discovery evidence, safe management, and measured-capacity limitations.
- `docs/openstack-controller.md`: Kolla-Ansible concepts, single-controller operations, private configuration, and current limitations.
- `docs/openstack-compute.md`: first-VM assessment, local-storage/network design, and #156 implementation boundaries.
- `docs/openstack-networking.md`: visual guide to physical VLANs, Neutron ranges, floating/public IPs, and packet flows.
- `docs/openstack-tenant-networking.html`: interactive guide to tenant ownership, shared floating pools, quotas, and packet flows.
- `docs/versioning.md`: component versions, release strategy, and lifecycle policy.
- `docs/documentation-conventions.md`: documentation evidence, safety, links, and SVG requirements.
- `releases/manifest.yml`: declared cloud release and component versions.
- `ansible/inventory/hosts.yml`: host addresses, roles, regions, zones, and current/planned status.
- `autoinstall/address-ledger.yml`: provisioning identities and assigned addresses.
- GitHub issues and project #20: task scope and current status.

Read the relevant source instead of duplicating volatile values in new context files. Update documentation whenever behavior changes.

## Development workflow

1. Use a ticket-linked topic branch and an isolated worktree for each topic.
2. Create or inspect workspaces with `ruby script/worktree.rb`. External workspaces default to `~/workspaces/h0me-cl0ud/`; use `H0ME_CLOUD_WORKSPACE_ROOT` to override their parent.
3. Set an active ticket to In Progress on project #20.
4. Keep changes focused, validate them, and open a pull request.
5. Resolve reviews and merge only with the user's approval. Delete merged topic branches and remove their clean worktrees.

Never commit directly to `main`, force-push, or delete unreviewed work. Do not merge or push a shared branch unless the user requested it.

## Validation

Run the checks relevant to the change:

```bash
ruby script/validate-release.rb
ruby test/validate_docs_test.rb
ruby test/local_environment_test.rb
ruby test/bootstrap_local_test.rb
ruby test/current_state_docs_test.rb
ruby test/ceph_rbd_client_docs_test.rb
ruby test/mikrotik_connections_docs_test.rb
ruby test/grafana_release_sync_test.rb
ruby script/validate-docs.rb
ruby -c autoinstall/validate.rb
ruby -c autoinstall/verify-host.rb
ruby -c ansible/h0me-host
ruby -c ansible/h0me-ceph
ruby -c ansible/h0me-openstack
ruby test/h0me_openstack_test.rb
ruby test/openstack_ceph_acceptance_test.rb
ruby test/openstack_controller_check_test.rb
ruby test/openstack_compute_check_test.rb
ruby test/openstack_vm_resources_test.rb
ruby test/openstack_first_vm_test.rb
ruby test/opentofu_first_vm_test.rb
ruby -c script/opentofu-first-vm.rb
ruby test/h0me_ceph_test.rb
python3 -m unittest discover -s ansible/roles/grafana/tests -p 'test_*.py'
python3 -m unittest discover -s ansible/roles/ceph_rbd_client/tests -p 'test_*.py'
python3 -m unittest discover -s ansible/roles/openstack_ceph/tests -p 'test_*.py'
python3 -m unittest discover -s ansible/roles/openstack_ceph_acceptance/tests -p 'test_*.py'
python3 -m unittest discover -s test -p 'ceph_s3_acceptance_test.py'
bash -n ansible/roles/common/files/h0me-health
```

From `ansible/` for Ansible changes:

```bash
ansible-inventory --graph
ansible-playbook playbooks/common.yml --syntax-check
ansible-playbook playbooks/site.yml --syntax-check
ansible-playbook playbooks/ups.yml --syntax-check
ansible-playbook playbooks/openstack-prerequisites.yml --syntax-check
ansible-playbook playbooks/openstack.yml --syntax-check
ansible-playbook playbooks/openstack-compute-assessment.yml --syntax-check
ansible-playbook playbooks/openstack-network-node.yml --syntax-check
ansible-playbook playbooks/openstack-compute.yml --syntax-check
ansible-playbook playbooks/openstack-vm-resources.yml --syntax-check
ansible-playbook playbooks/openstack-first-vm.yml --syntax-check
ansible-playbook playbooks/audit.yml --syntax-check
ansible-playbook playbooks/switches.yml --syntax-check
ansible-playbook playbooks/switch-upstream.yml --syntax-check
ansible-playbook playbooks/wired-management.yml --syntax-check
ansible-playbook playbooks/compute-network.yml --syntax-check
ansible-playbook playbooks/storage-network.yml --syntax-check
ansible-playbook playbooks/ceph.yml --syntax-check
ansible-playbook playbooks/ceph-osds.yml --syntax-check
ansible-playbook playbooks/ceph-rbd-client.yml --syntax-check
ansible-playbook playbooks/ceph-rbd-acceptance.yml --syntax-check
ansible-playbook playbooks/openstack-ceph-acceptance.yml --syntax-check
ansible-playbook playbooks/network-audit.yml --syntax-check
ansible-playbook playbooks/switch-backup.yml --syntax-check
ansible-lint playbooks/common.yml playbooks/site.yml playbooks/ups.yml playbooks/openstack-prerequisites.yml playbooks/openstack.yml playbooks/openstack-compute-assessment.yml playbooks/openstack-network-node.yml playbooks/openstack-compute.yml playbooks/openstack-vm-resources.yml playbooks/openstack-first-vm.yml playbooks/audit.yml playbooks/switches.yml playbooks/switch-upstream.yml playbooks/wired-management.yml playbooks/compute-network.yml playbooks/storage-network.yml playbooks/ceph.yml playbooks/ceph-osds.yml playbooks/ceph-rbd-client.yml playbooks/ceph-rbd-acceptance.yml playbooks/openstack-ceph-acceptance.yml playbooks/network-audit.yml playbooks/switch-backup.yml
```

Use existing host validators for provisioning changes and test on one current host before expanding. Never contact planned hosts.

## Safety and secrets

- Persistent private material belongs under `~/private/h0me-cl0ud/` by default, outside every Git checkout and worktree. Use `ruby script/bootstrap-local.rb` for idempotent setup and explicit migration; never force cleanup of private artifacts.
- Private autoinstall files under `autoinstall/hosts/` are local-only and Git-ignored; the path may be a symlink to the persistent archive.
- `.env` files are Git-ignored. Store only non-secret settings or a private-key path; never store private-key contents, passwords, or tokens.
- Do not commit installer logs, credentials, Wi-Fi passphrases, password hashes, host fingerprints, MAC addresses, or other sensitive hardware identifiers.
- Never assign the same IP subnet to a host's Wi-Fi/OOB interface and a wired management VLAN; use distinct subnets to avoid route ambiguity, ARP failures, and OOB loss.
- Do not disable SSH host-key checking or automatically replace host keys. After an intentional reinstall, use `h0me-host verify HOSTNAME --reset-host-key` only after physical confirmation.
- Do not erase disks, reboot hosts, change firewall rules, or apply configuration outside the explicitly authorized host scope.
- Leave unrelated files and existing user changes untouched.
