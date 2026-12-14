# Persistent private development environment design

## Intent

Issue #106 makes a fresh clone easy to configure while keeping persistent private material outside every Git checkout and disposable worktree. It unifies deployment paths, migrates existing local material safely, supports both autoinstall dongles, and documents backup and fresh-machine recovery.

## Decisions

- `ansible/.env` contains only `H0ME_CLOUD_PRIVATE_ROOT` and `H0ME_CLOUD_SSH_PRIVATE_KEY`; defaults are `~/private/h0me-cl0ud` and `~/.ssh/h0me_cloud_admin`.
- The private root contains `autoinstall/hosts`, `autoinstall/images`, `autoinstall/installer`, `autoinstall/logs`, `switch-backups`, `known-hosts`, `certificates`, `recovery`, `hardware-mappings`, and `monitoring-backup`.
- `script/local_environment.rb` safely parses `KEY=value` without shell evaluation, expands `~`, and derives stable paths for Ruby integrations.
- `script/with-local-env.rb` executes a command with those values and a repository-local `ANSIBLE_CONFIG`; it never evaluates `.env` as shell code.
- `script/bootstrap-local.rb` creates the root, `.env`, directories, and `autoinstall/dongles.yml` from committed examples without overwriting. `--host HOSTNAME` copies host templates only when absent. `--migrate` moves explicitly selected legacy material without overwriting conflicts.
- The Git-ignored `autoinstall/hosts` compatibility symlink preserves existing provisioning commands after migration. Existing real directories are migrated before replacement; nonempty directories are never silently removed.
- The private root must not be inside the current repository. Setup is idempotent; timestamped backups intentionally produce new artifacts.
- No setup command writes/formats dongles, erases host disks, generates credentials, deletes branches/worktrees, or contacts hosts.

## Dongles and host provisioning

`autoinstall/dongles.example.yml` documents the seed label/mountpoint/current host, private `user-data`/`meta-data` paths, unattended-installer image, and modified GRUB configuration. Kernel disk names are rediscovered and physically confirmed before every write. The seed remains unencrypted and physically protected.

## Integrations

- RouterOS backups use `<private-root>/switch-backups`, `known-hosts/routeros`, and `certificates/ca-v2.crt`; the configured SSH key overrides the default.
- Monitoring setup/recovery derive age identity/recipient under `monitoring-backup` while preserving existing environment overrides.
- Host verification loads `ansible/.env` through the shared parser.
- Autoinstall validation continues through the compatibility symlink; images, logs, and modified installer files live under the private root.

## Backup and startup documentation

Document an encrypted, verified archive of the private root, restrictive permissions, restoration into a fresh root, and an optional separately authorized off-host copy. Local-only storage does not survive loss of the Mac. Include fresh-clone setup, existing-archive restoration, migration, repeated setup, host-template creation, and dongle safety.

## Safety and validation

Use temporary directories and dummy values for tests. Reject overwrites, conflicting SSH trust, unknown hostnames, path traversal, and private roots inside Git. Preserve existing private contents, modes, SSH checking, and current deployment behavior. Run a real switch backup only after migration to verify the new path and remote cleanup; do not contact Ceph or planned hosts.
