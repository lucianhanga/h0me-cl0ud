# Local development and deployment environment

Issue #106 defines a persistent private-data archive outside Git and disposable worktrees. It supports fresh development machines, reviewed migration, host provisioning, and repeatable deployment without storing secrets in the repository.

## Persistent layout

The default root is `~/private/h0me-cl0ud`:

```text
~/private/h0me-cl0ud/
├── autoinstall/
│   ├── hosts/          # Private host user-data/meta-data
│   ├── images/         # Unattended installer and source images
│   ├── installer/      # Modified GRUB configuration and build files
│   ├── logs/           # Sensitive installer log archives
│   └── dongles.yml     # Local NoCloud/installer assignments
├── switch-backups/     # RouterOS text exports and encrypted binary backups
├── known-hosts/        # Dedicated RouterOS SSH trust store
├── certificates/       # Public CA certificates required by automation
├── recovery/           # Private recovery exports and notes
├── credentials/        # Ceph dashboard password, RGW TLS keypair, and S3 owner keys
├── hardware-mappings/  # Private disk/device authorization mappings
└── monitoring-backup/  # Age identity and public recipient
```

Directories are mode `0700`. Sensitive files are mode `0600`; public certificates, recipients, and known-hosts files may be `0644`. The root is outside Git, so worktree cleanup does not touch it.

The non-secret `ansible/.env` contains only:

```bash
H0ME_CLOUD_PRIVATE_ROOT=~/private/h0me-cl0ud
H0ME_CLOUD_SSH_PRIVATE_KEY=~/.ssh/h0me_cloud_admin
```

Other persistent paths derive from the root. Do not put passwords, tokens, key contents, password hashes, or Wi-Fi credentials in `.env`.

## Start a fresh development/deployment environment

Install Git, Ruby, Python 3, and Ansible using the platform's supported tools. Then:

```bash
git clone https://github.com/lucianhanga/h0me-cl0ud.git
cd h0me-cl0ud
ruby script/bootstrap-local.rb
```

The setup command:

1. Creates `ansible/.env` from `ansible/.env.example` without replacing an existing configuration.
2. Creates the private directory layout and `autoinstall/dongles.yml` from the committed example.
3. Creates the pinned Python virtual environment and installs `librouteros` when missing.
4. Installs the pinned RouterOS Ansible collection when missing.
5. Creates the Git-ignored `autoinstall/hosts` compatibility symlink.
6. Leaves existing configuration and private files untouched.

Repeat the same command to verify or repair missing directories/dependencies. Setup is idempotent: it does not reset credentials, replace host files, or contact hosts. Backup runs still create intentionally new timestamped files.

The environment wrapper loads `.env` without evaluating it as shell code and sets the repository's Ansible configuration. Run commands from the repository root, for example:

```bash
ruby script/with-local-env.rb ansible-inventory --graph
ruby script/with-local-env.rb ansible-playbook ansible/playbooks/switches.yml --check
```

`H0ME_CLOUD_ENV_FILE` can select a different non-secret environment file for an isolated test. Explicit environment variables override the `.env` defaults.

## Verified migration and backup

On 2026-12-14, the real archive contained 14 switch-backup files (seven sets) with mode `0600`. A fresh backup through `script/with-local-env.rb` created and validated another set in `~/private/h0me-cl0ud/switch-backups/`, and RouterOS confirmed that both temporary switch-side files were absent afterward. Both cloned repositories were configured to use the same archive and autoinstall compatibility link without overwriting private material.

## Restore an existing private archive

A Git clone does not contain private material. Before deployment, restore the encrypted archive described below into `~/private/h0me-cl0ud/`, then run bootstrap. If no previous archive exists, follow the normal host, SSH, Keychain, and RouterOS onboarding procedures to establish credentials manually.

## Migrate a previous worktree-based environment

Migration is explicit and never scans or deletes arbitrary worktrees. Select each reviewed legacy source:

```bash
ruby script/bootstrap-local.rb --migrate \
  --legacy-root ~/workspaces/h0me-cl0ud/feat-switch-backup-recovery
```

Repeat `--legacy-root` for another reviewed worktree. The current repository is included automatically when migrating so its old `autoinstall/hosts` directory can become the compatibility link.

Migration moves selected backups, trust/certificates, recovery exports, autoinstall host files, images, logs, and monitoring identity material without overwriting existing destinations. A content conflict stops that file. In particular, conflicting RouterOS host keys are not merged or replaced. Remove worktrees only after verifying the migrated files and merging the corresponding work.

## Configure host provisioning and dongles

Create private host templates once from the checked-in templates:

```bash
ruby script/bootstrap-local.rb --host ceph-02
```

The hostname must exist in `autoinstall/address-ledger.yml`; unknown names and path traversal are rejected. Existing customized files are preserved. Edit the private files, not the checked-in templates:

```text
~/private/h0me-cl0ud/autoinstall/hosts/ceph-02/user-data
~/private/h0me-cl0ud/autoinstall/hosts/ceph-02/meta-data
```

Validate through the compatibility link:

```bash
autoinstall/validate.rb autoinstall/hosts/ceph-02
```

For ceph-03, run `ruby script/bootstrap-local.rb --host ceph-03` and validate `autoinstall/hosts/ceph-03`. The private files are at `~/private/h0me-cl0ud/autoinstall/hosts/ceph-03/`. They were created and validated on 2026-12-16; existing customized files are preserved during later setup.

The private `autoinstall/dongles.yml` records:

- the current hostname assigned to the NoCloud seed;
- the required `CIDATA` label and expected mount point;
- paths to the host's `user-data` and `meta-data`; and
- the unattended-installer image and modified GRUB configuration paths.

Do not trust a saved `/dev/diskN` across connections. Rediscover and physically confirm every device before writing. Setup never formats, mounts, erases, or writes a dongle. The `CIDATA` seed is unencrypted and contains sensitive host configuration; keep it under physical control.

See [Headless Ubuntu autoinstall](../autoinstall/README.md) for the reviewed two-dongle installation flow.

## Back up the private archive

The private root includes decryption identities, host credentials, recovery material, and backup payloads. A local copy alone does not survive loss of the development machine.

Create an encrypted archive using `age -p` so the passphrase is prompted interactively rather than placed in command arguments or history. Use the installed pinned age tool:

```bash
set -euo pipefail
umask 077
PRIVATE_ROOT="$HOME/private/h0me-cl0ud"
AGE="$HOME/.local/share/h0me-cl0ud/age-v1.4.0/age"
BACKUP="$HOME/private/h0me-cl0ud-$(date +%Y%m%d-%H%M%S).tar.age"
tar -C "$HOME/private" -cf - h0me-cl0ud | "$AGE" -p > "$BACKUP"
chmod 600 "$BACKUP"
```

Keep the passphrase in a separate protected recovery location. Verify the archive by decrypting it to a listing without writing private contents:

```bash
set -euo pipefail
"$AGE" -d "$BACKUP" | tar -tf - >/dev/null
```

An encrypted copy may be stored off-site only through a separately reviewed destination and credential process. Do not reuse monitoring-backup credentials automatically for unrelated uploads.

This archive does **not** contain macOS Keychain entries, SSH private keys under `~/.ssh/`, or the Ceph administrator keyring on ceph-01. Plan their recovery separately; do not print or export them through this documentation. The archive does include the Ceph dashboard password, RGW TLS private key/certificate, and S3 owner credentials under `credentials/`; protect them with the same encrypted backup and restore checks. Ceph backup/recovery remains #98.

## Restore the private archive

Refuse to overwrite an existing private root. Create the parent, decrypt the selected archive, and then run the idempotent setup:

```bash
set -euo pipefail
umask 077
PRIVATE_ROOT="$HOME/private/h0me-cl0ud"
AGE="$HOME/.local/share/h0me-cl0ud/age-v1.4.0/age"
test ! -e "$PRIVATE_ROOT"
test ! -L "$PRIVATE_ROOT"
mkdir -p "$HOME/private"
chmod 700 "$HOME/private"
"$AGE" -d /path/to/h0me-cl0ud-YYYYMMDD-HHMMSS.tar.age | tar -xf - -C "$HOME/private"
chmod -R go-rwx "$PRIVATE_ROOT"
ruby script/bootstrap-local.rb
```

After restoration, verify file counts, required credentials, SSH trust, and read-only connectivity before deployment. Do not replace SSH host keys automatically; investigate any mismatch physically.

## Worktree cleanup

Once the private material is outside a topic worktree and its PR is merged, remove the clean worktree and local branch. The helper deliberately refuses to remove ignored files, so inspect them rather than forcing deletion. See [Parallel development](parallel-development.md) for the isolated-workspace workflow.
