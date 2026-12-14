# Persistent Private Development Environment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Provide a tested, idempotent local environment with persistent private data outside Git, safe migration, dongle configuration, and complete startup/backup documentation.

**Architecture:** A shared Ruby parser resolves `ansible/.env` paths. Bootstrap and migration commands manage only explicitly selected local material; Ansible/Ruby integrations derive stable private paths without copying secrets into Git.

**Tech Stack:** Ruby standard library, Python unittest, Ansible, YAML, existing macOS Keychain/SSH workflows.

**Spec:** `docs/superpowers/specs/2026-12-14-private-development-environment-design.md`

## Global Constraints

- Defaults: private root `~/private/h0me-cl0ud`, SSH key `~/.ssh/h0me_cloud_admin`.
- Never commit secrets, private host files, logs, backups, serials, UUIDs, or host fingerprints.
- Setup never overwrites existing material, evaluates `.env` as shell, contacts hosts, or writes dongles/disks.
- Migration is explicit and conflict-failing; SSH trust is never reset or merged blindly.
- Test private behavior only in temporary directories with dummy content.

## Review Focus

- Existing customized `.env`, host files, identities, and backups must survive repeated setup/migration.
- A conflicting known-hosts entry or destination file must stop migration without data loss.
- A private root inside Git must be rejected before directory creation.
- `with-local-env.rb` must preserve arguments and avoid shell evaluation.
- Autoinstall compatibility must not replace a nonempty real directory or write a dongle.

---

### Task 1: Tested environment bootstrap and migration

**Files:**
- Create: `script/local_environment.rb`, `script/with-local-env.rb`, `script/bootstrap-local.rb`
- Create: `autoinstall/dongles.example.yml`, `test/local_environment_test.rb`, `test/bootstrap_local_test.rb`

**Interfaces:**
- Produces: safe `LocalEnvironment` path resolution, idempotent bootstrap, `--host HOSTNAME`, explicit `--migrate`, and safe command execution.

- [ ] Write failing tests for fresh/repeated setup, `.env` preservation, mode checks, host template creation, unknown hosts, private-root rejection, no-overwrite migration, conflicting trust, compatibility-link safety, and wrapper argument preservation.
- [ ] Run `ruby test/local_environment_test.rb` and `ruby test/bootstrap_local_test.rb`; verify failure because the scripts are absent.
- [ ] Implement the shared parser, wrapper, bootstrap, and explicit migration using Ruby standard libraries only.
- [ ] Verify both test files green and all existing Ruby documentation tests unaffected.
- [ ] Commit the tested local environment.

### Task 2: Deployment and dongle integration

**Files:**
- Modify: `ansible/roles/routeros_backup/defaults/main.yml`, `ansible/roles/routeros_backup/tests/test_backup.py`
- Modify: `ansible/inventory/group_vars/switches.yml`
- Modify: `script/monitoring-offsite-setup.rb`, `script/monitoring-recovery.rb`, `autoinstall/verify-host.rb`

**Interfaces:**
- Consumes: Task 1 private root and environment parser.
- Produces: stable backup/trust/certificate/monitoring paths and host-verification `.env` loading.

- [ ] Update failing tests to require the persistent backup path, environment-selected SSH key, and stable trust/certificate paths.
- [ ] Implement Ansible defaults and Ruby monitoring/verification integration without removing explicit environment overrides.
- [ ] Run role tests, Ruby syntax checks, playbook syntax checks, and production lint.
- [ ] Commit the deployment integration.

### Task 3: Real migration and backup verification

**Files:**
- Modify only if validation reveals a defect: Task 1/2 files and their tests.

**Interfaces:**
- Uses the reviewed scripts with the real private archive; no credentials enter command arguments or output.

- [ ] Run fresh and repeated bootstrap against the selected real private root; verify idempotence and permissions.
- [ ] Run explicit migration for the current backup worktree and other reviewed legacy sources. Verify file counts, sizes, and permissions before removing no-longer-needed source copies.
- [ ] Run `with-local-env.rb` with a harmless dummy command to verify environment loading.
- [ ] Run one switch backup through the wrapper; verify new files in the persistent root and switch-side cleanup.
- [ ] Commit only any tested code fixes; never commit private output.

### Task 4: Documentation, review, merge, and cleanup

**Files:**
- Create: `docs/local-development-environment.md`
- Modify: `README.md`, `AGENTS.md`, `ansible/README.md`, `autoinstall/README.md`, `docs/mikrotik-switching.md`, `docs/switch-backup-recovery.md`

**Interfaces:**
- Documents Task 1–3 commands and verified behavior, including private-data backup and fresh startup.

- [ ] Document the archive layout, fresh-clone startup, archive restoration, idempotent setup, migration, dongle configuration, deployment commands, backup encryption/verification, and cleanup.
- [ ] Run all role/Ruby/documentation/release tests, all playbook syntax checks, production lint, sensitive-identifier checks, and `git diff --check`.
- [ ] Obtain a fresh whole-branch review and fix blocking findings with regression tests.
- [ ] Commit, push, open and merge a PR closing #106, remove its worktree/branch, and clean other merged worktrees only after their private material is preserved.
- [ ] Leave ceph-02 as the next task; do not contact it during this work.
