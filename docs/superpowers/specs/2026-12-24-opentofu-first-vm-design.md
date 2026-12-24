# OpenTofu first-VM provisioning design

## Intent

Demonstrate the standard cloud separation of responsibilities: use OpenTofu to provision an OpenStack VM and its floating-IP association, then optionally use Ansible over SSH for later operating-system configuration. The example complements, rather than replaces, the existing Ansible host and OpenStack deployment.

Issue: [#172](https://github.com/lucianhanga/h0me-cl0ud/issues/172).

## Goals and boundaries

- Add an `opentofu/first-vm/` example using the OpenStack provider and existing lab resources.
- Create only a new `h0me-tofu-01` VM and its floating-IP association. Do not import or modify `h0me-test-01` or shared image/network/security resources.
- Reuse `h0me-cirros-0.6.3`, `h0me-small`, `h0me-tenant`, `h0me-external`, `h0me-vm-access`, and `h0me-admin` through data sources or names.
- Keep the VM on the current single compute host with local ephemeral storage and one laboratory NAT path. Make no HA, migration, persistent-storage, or production claim.
- Provide safe `setup`, `init`, `plan`, `apply`, `output`, and explicitly approved `destroy` workflows. Default actions must not create, change, or delete resources.
- Document the OpenTofu/Ansible ownership boundary and an optional later configuration step over SSH.

## Constraints and safety

- Authenticate through the existing protected `~/private/h0me-cl0ud/openstack/clouds.yaml` using `OS_CLIENT_CONFIG_FILE` and `OS_CLOUD`; do not place credentials in HCL, `.env`, Git, or command arguments.
- Store local state under `~/private/h0me-cl0ud/opentofu/first-vm/terraform.tfstate` and the provider working directory outside every Git checkout. OpenTofu treats state as sensitive because it contains resource attributes; local state is plain-text JSON.
- Keep provider working directories, plans, state backups, and `.env` files ignored. Commit only non-secret HCL, provider lock data, wrapper code, tests, and documentation.
- Require explicit approval variables for real apply and destroy actions. Never apply automatically as part of tests or setup.
- Preserve existing host keys, credentials, OpenStack resources, and the Ansible-managed VM. Do not contact planned hosts.

## Approaches

1. **New OpenTofu-owned VM with existing shared resources (selected).** Minimal drift and clear ownership. It provides a useful provisioning example while retaining Ansible for controller/host configuration.
2. Import `h0me-test-01`. This would mix Ansible and OpenTofu lifecycle ownership and risk drift or deletion. Rejected.
3. Move image/network/security management into OpenTofu. This duplicates the existing Ansible resource ownership and expands the change beyond the requested example. Rejected.

## Implementation decisions

- Pin the OpenStack provider to `~> 3.6.0`, require OpenTofu `>= 1.8, < 2.0`, and commit the provider lock file. The reviewed local setup installs OpenTofu only when missing through the supported package-manager path and records the tested version.
- Use `openstack_compute_instance_v2`, `openstack_networking_floatingip_v2`, and `openstack_compute_floatingip_associate_v2` for OpenTofu-owned resources.
- Read image, flavor, tenant/external networks, and security group through data sources. Pass the existing key pair by its non-secret name.
- Expose the VM name, fixed IPv4 address, and floating IPv4 address as outputs. Do not place credentials or private keys in outputs.
- Add a Ruby wrapper with `setup`, `init`, `plan`, `apply`, `output`, and `destroy`. It selects the private state/backend paths, preserves restrictive files, invokes the real `tofu` binary only after explicit action, and guards apply/destroy with approval variables.
- Add static HCL checks and Ruby unit tests with a stubbed executable. Validate that plan/init are read-only, apply/destroy require approval, secrets are absent, and resource ownership is exact.
- Document local setup, plan/apply/output/destroy commands, state sensitivity, and optional Ansible-over-SSH configuration. Link the new guide from README and relevant OpenStack docs.

## Verification

- Run Ruby unit tests, `tofu fmt -check`, `tofu validate`, repository tests, documentation checks, and relevant Ansible syntax/lint checks.
- Do not create a VM for local validation. After review, request separate explicit authorization before the first real apply and SSH/network acceptance.
- Confirm the VM appears in OpenStack, floating-IP association works, repeated plans are idempotent, and protected state stays outside Git before considering the example accepted.

Issue: [#172](https://github.com/lucianhanga/h0me-cl0ud/issues/172).
