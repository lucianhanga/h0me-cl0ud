# OpenTofu first-VM provisioning

This example demonstrates the cloud responsibility split: **OpenTofu provisions the VM and floating-IP association; Ansible can later configure the operating system over SSH.** It does not replace the existing Ansible deployment of hosts, OpenStack services, networks, or `h0me-test-01`.

**No `h0me-tofu-01` VM exists until an explicitly approved apply.** Local setup, initialization, validation, and planning create no OpenStack resources.

## Ownership and boundaries

| Area | Owner |
| --- | --- |
| Bare-metal hosts, OpenStack services, tenant/external networking, image, flavor, security group, and key pair | Ansible |
| `h0me-test-01` | Ansible |
| `h0me-tofu-01` and its floating-IP association | OpenTofu |
| Optional later operating-system configuration | Ansible over SSH |

The HCL stack in `opentofu/first-vm/` reads the existing `h0me-cirros-0.6.3` image, `h0me-small` flavor, `h0me-tenant` and `h0me-external` networks, `h0me-vm-access` security group, and `h0me-admin` key pair. It owns only the new instance, one Neutron floating IP, and the association with the instance's port. Do not import `h0me-test-01` or change those shared resources.

The same laboratory limitations remain: local ephemeral storage, one compute host, one NAT path, and no Ceph integration, live migration, HA, or production-readiness claim.

## Private configuration and state

The wrapper uses the protected `~/private/h0me-cl0ud/openstack/clouds.yaml` through `OS_CLIENT_CONFIG_FILE` and `OS_CLOUD`. Do not copy credentials into HCL, `.env`, Git, or command arguments.

Local state is plain-text JSON at:

```text
~/private/h0me-cl0ud/opentofu/first-vm/terraform.tfstate
```

Provider working data is under `~/private/h0me-cl0ud/opentofu/first-vm/.terraform/`. Both are outside every Git checkout. OpenTofu explicitly recommends treating state as sensitive because it contains resource attributes; see [Sensitive Data in State](https://opentofu.org/docs/language/state/sensitive-data/). State backups and this file's recovery remain separate operational work.

The provider is pinned to `~> 3.6.0` in `main.tf` and `.terraform.lock.hcl`. The wrapper requires OpenTofu `>= 1.8.0, < 2.0.0`; validation used OpenTofu 1.11.5.

## Setup, plan, and validation

Run from the repository root:

```bash
ruby script/opentofu-first-vm.rb setup
ruby script/opentofu-first-vm.rb init
ruby script/opentofu-first-vm.rb plan
ruby test/opentofu_first_vm_test.rb
```

`setup` installs OpenTofu through Homebrew only if it is missing and creates the private directories with restrictive permissions. `init` installs the provider and configures the private local backend. `plan` is read-only and may show proposed changes; it does not create them. `plan` is also the default wrapper action.

Validate HCL with the same private provider directory used by the wrapper:

```bash
TF_DATA_DIR="$HOME/private/h0me-cl0ud/opentofu/first-vm/.terraform" tofu -chdir=opentofu/first-vm fmt -check
TF_DATA_DIR="$HOME/private/h0me-cl0ud/opentofu/first-vm/.terraform" tofu -chdir=opentofu/first-vm validate
```

## Apply and inspect

Real provisioning requires the exact approval value:

```bash
H0ME_TOFU_APPLY_APPROVED=h0me-tofu-01-approved ruby script/opentofu-first-vm.rb apply
ruby script/opentofu-first-vm.rb output
```

When the development machine cannot route to the management VLAN, also set `H0ME_TOFU_SSH_TUNNEL=1` for plan, apply, or destroy. The wrapper opens scoped SSH forwards for Keystone `5000`, Nova `8774`, Glance `9292`, and Neutron `9696`, writes a protected tunnel-specific `clouds.yaml` with localhost endpoints, and closes the tunnel afterward. Before starting, it requires the local ports to be free, and before invoking OpenTofu it verifies that the SSH process is alive and every forward accepts connections. This prevents credentials from reaching an unrelated process on an occupied or failed local port. Nova uses `/v2.1` and Neutron uses `/v2.0` in those overrides. This changes no host networking and does not disable SSH host-key checking.

Outputs include the VM name, tenant `fixed_ip_v4`, and externally reachable `floating_ip`. Run `plan` again to confirm there are no changes. The wrapper rejects apply without the approval value.

Use the output to build a read-only address variable for later checks:

```bash
FLOATING_IP=$(ruby script/opentofu-first-vm.rb output | jq -r '.floating_ip.value')
printf '%s\n' "$FLOATING_IP"
```

## Verified live acceptance

On 2026-12-24, an explicitly approved apply through the scoped SSH tunnel created `h0me-tofu-01` on `cmp-01` with:

| Property | Verified value |
| --- | --- |
| VM name | `h0me-tofu-01` |
| State | ACTIVE |
| Tenant fixed IPv4 | `192.168.200.127/24` |
| Floating IPv4 | `192.168.100.14` |
| Default route | `192.168.200.1` via DHCP |
| DNS server | `192.168.1.1` |

A subsequent `plan` reported **No changes**. SSH with the protected VM key reached `h0me-tofu-01`, DHCP assigned the expected address/default route, `nslookup example.com` returned addresses, and an explicit CA bundle at `/etc/ssl/certs/ca-certificates.crt` produced an HTTPS `HTTP/1.1 200 OK` response. The Ansible-managed `h0me-test-01` still passed its independent ACTIVE, console, DHCP, metadata, SSH, DNS, and HTTPS checks, so the two ownership models coexist without modifying the original VM.

The new VM remains available for inspection. No reboot or destroy was performed, and all existing storage, migration, HA, and production-readiness limitations remain.

## Optional Ansible configuration over SSH

After a successful apply, Ansible can configure the VM through the reviewed management-host ProxyJump. This is a separate configuration phase, not part of provisioning:

```bash
ssh -o "ProxyCommand=ssh -i ~/.ssh/h0me_cloud_admin -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -W %h:%p cloudadmin@192.168.1.208" \
  -i ~/private/h0me-cl0ud/credentials/h0me-openstack-vm \
  -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile=~/private/h0me-cl0ud/known-hosts/openstack-vms \
  cirros@"$FLOATING_IP"
```

Reuse the dedicated VM known-host file and do not automatically replace existing keys. Do not put passwords or private-key contents in `.env`.

## Destroy only with explicit approval

Destroy is never part of setup, tests, or routine convergence. It requires a separate exact approval and deletes the OpenTofu-owned instance and floating-IP association:

```bash
H0ME_TOFU_DESTROY_APPROVED=h0me-tofu-01-approved ruby script/opentofu-first-vm.rb destroy
```

Do not run destroy merely to prove idempotence. The normal example leaves the VM available for inspection.
