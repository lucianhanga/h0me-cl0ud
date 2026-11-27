# cmp-01 onboarding design

## Intent

Provision `cmp-01` as the first compute host with the existing unattended Ubuntu process, while introducing topology metadata that supports the current Munich laboratory and the planned smaller Timișoara laboratory.

## Decisions

- Keep hostnames in the stable `<role>-<ordinal>` form, such as `cmp-01`; do not rename installed hosts for topology changes.
- Name regions `<country>-<site>-<deployment-number>` and append a zone letter for availability zones.
- Use `de-muc-1` and `de-muc-1a` for all current Munich hosts.
- Reserve `ro-tsr-1` and `ro-tsr-1a` for the planned Timișoara deployment; do not create nonexistent Timișoara inventory hosts.
- Treat availability zones as simulated until their physical and operational independence is established.
- Store topology in Ansible inventory metadata. Keep the autoinstall address ledger limited to provisioning identity, addresses, and Wi-Fi interfaces.
- Add a Mermaid overview to the main README and update the architecture/onboarding documentation consistently.
- Synchronize the existing private `mgmt-01` and `ceph-01` working files with the current template without changing their host identity or credentials.
- Generate private `cmp-01` autoinstall files with hostname `cmp-01`, address `192.168.1.202`, and instance ID `h0me-cl0ud-cmp-01-001`. Reuse the laboratory's existing secret values without printing or committing them.
- Use `wlp3s0` for `cmp-01`; the user confirmed that it is currently the same hardware model as `mgmt-01` and `ceph-01`.

## Approach

Reuse the existing parameterized template and GitHub Flow branch `feat/cmp-01-onboarding`. A new provisioning system, installer rebuild, or topology embedded in hostnames would add change without improving this installation. VLANs, OpenStack, Ceph configuration, and actual region/AZ behavior remain outside this work; #10 and #11 own those capabilities.

## Completion

The tracked documentation and inventory must pass syntax and consistency checks. Existing host working copies must retain their identities and validate. The `cmp-01` seed is complete only after its real Wi-Fi interface is recorded and `autoinstall/validate.rb autoinstall/hosts/cmp-01` passes. Physical installation and `autoinstall/verify-host.rb cmp-01 --reset-host-key` provide end-to-end verification.
