# Switch backup and recovery validation

Issue #42 provides repeatable private configuration exports, AES-encrypted binary backups, and a non-destructive RouterOS recovery dry-run for `sw-01`.

## Create and validate backups

Prepare the documented private environment and RouterOS known-hosts file, then run from the repository root:

```bash
H0ME_SWITCH_BACKUP_PASSWORD=$(security find-generic-password -a sw-01 -s h0me-cl0ud-sw01-backup -w) ruby script/with-local-env.rb ansible-playbook ansible/playbooks/switch-backup.yml
```

The password is read only from the process environment and sent to RouterOS over SSH standard input, not in command arguments. On the development machine it can be loaded from the macOS Keychain service `h0me-cl0ud-sw01-backup`; do not store it in `.env`, inventory, or shell history. The generated lowercase hexadecimal password form is required to avoid RouterOS command-quoting ambiguity.

The playbook targets only switches with `deployment_status: current`. It uses key-based `h0me-admin` SSH/SCP because creating encrypted backups requires privileges deliberately not granted to the restricted API account.

## Local backup handling

Files are written to the persistent `~/private/h0me-cl0ud/switch-backups/` directory, outside every Git checkout and worktree:

- `<name>.rsc`: text configuration export without `show-sensitive`;
- `<name>.backup`: AES-encrypted binary backup.

The directory is mode `0700` and downloaded files are mode `0600`. Switch-side temporary files are removed after download/validation, and a second command verifies that neither temporary file remains. Cleanup or cleanup-verification failure makes the playbook run fail. Do not print, commit, or share these files: text exports can still contain private topology and hardware information, and encrypted backups remain sensitive recovery material.

Keep at least two verified backup sets while making network changes. Remove older sets only after confirming that newer downloads and dry-runs succeed. No automatic deletion is performed.

## Validated recovery exercise

Two consecutive runs passed on 2026-12-10. Each run:

1. created a fresh text export and encrypted binary backup;
2. downloaded both files with restrictive permissions;
3. uploaded the text export for validation;
4. ran `/import file-name=<name>.rsc verbose=yes dry-run` and required RouterOS to report that no syntax errors were found; and
5. removed switch-side temporary files and verified their absence.

The dry-run checks import parsing without changing configuration. The validation was also run against a deliberately malformed export and correctly rejected it. SSH exit status alone is not treated as success: the playbook requires an empty error stream and RouterOS's explicit `No syntax errors found` result. The dry-run does not prove that a real import, binary restore, or reboot will preserve connectivity.

## Restore procedure

Restores are disruptive and require separate explicit user authorization, a fresh backup, and working `ether1` OOB access. Do not test recovery by resetting the switch or damaging its active configuration.

### Text export

Check first without changing state:

```text
/import file-name=<name>.rsc verbose=yes dry-run
```

A real `/import verbose=yes file-name=<name>.rsc` executes configuration commands and can conflict with the current state. Do not run it as a harmless rollback. A clean restoration may require a reset and rebuild, which must be separately designed and approved.

### Encrypted binary backup

Binary backups are intended for the **same device and RouterOS version**, not portable configuration. After uploading the selected backup and verifying OOB recovery, the RouterOS command is:

```text
/system/backup/load name=<name>.backup
```

RouterOS prompts for the backup password interactively, asks for confirmation, and reboots during restoration. Do not put the password in the command or shell history. This operation was **not executed** during #42. It requires explicit approval because it interrupts switching and can remove current management access.

## Remaining limitations

- No factory reset, Netinstall, binary restore, or reboot was performed.
- Serial recovery remains unvalidated in #81.
- The switch still has no FRITZ!Box/internet upstream; backup and dry-run validation use the independent OOB path.
- Backup freshness and monitoring integration belong to later observability work.
