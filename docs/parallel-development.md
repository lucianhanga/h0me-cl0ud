# Parallel development with isolated sessions

## Model

Use one Git worktree and one ticket-linked topic branch per task. Each developer or Kimi session works in a separate directory, while the repository, documentation, release manifest, issues, and project board provide shared context.

Git worktrees share repository objects and refs but keep each checkout's `HEAD`, index, and working files separate. This is safer than multiple agents editing one checkout. See the official [git-worktree documentation](https://git-scm.com/docs/git-worktree).

Follow the existing GitHub Flow: focused branches, reviewed pull requests, and branch deletion after merge. See [GitHub Flow](https://docs.github.com/en/get-started/using-github/github-flow).

## Shared understanding

`AGENTS.md` is the common agent entry point. It links to the current sources of truth rather than copying their values:

- `docs/versioning.md` and `releases/manifest.yml` for releases and lifecycle;
- `ansible/inventory/hosts.yml` for host roles and deployment status;
- `autoinstall/address-ledger.yml` for provisioning identity and addresses;
- architecture and onboarding documents for constraints and intended behavior;
- GitHub issues and project #20 for task scope and status.

When a change alters behavior, update the corresponding document in the same branch. Do not create parallel context files with copied inventory or credentials.

## Storage boundaries

### Versioned and shared through Git

Keep non-sensitive project knowledge in the repository: `AGENTS.md`, architecture and operations documentation, release manifests, scripts, tests, inventory metadata, and the changelog. Every worktree receives the same committed version of these files. GitHub issues and project #20 hold task scope, discussion, and status.

### Local and outside Git

- Workspaces default to `~/workspaces/h0me-cl0ud/`, outside the repository. Set `H0ME_CLOUD_WORKSPACE_ROOT` to use another parent directory.
- Kimi sessions live under `~/.kimi-code/sessions/`, grouped by working directory. They are local conversation state, not project documentation and never Git content.
- Private keys, `.env` files, Wi-Fi credentials, password hashes, private autoinstall seeds, and logs remain local and Git-ignored. The helper does not copy them between workspaces.
- Host fingerprints, MAC addresses, and other sensitive hardware identifiers must not become shared documentation.

There is deliberately no shared mutable Kimi context file. Shared understanding comes from reviewed Git content and the project board; conversation history remains local to each session.

## Create a workspace

From the repository root:

```bash
ruby script/worktree.rb new docs/example-topic --issue 123
```

This creates `~/workspaces/h0me-cl0ud/docs-example-topic` and branch `docs/example-topic` from `origin/main`. If the branch already exists, the helper opens that branch instead of resetting it. `--issue` is optional; when supplied, it adds the issue to project #20 if needed, marks it In Progress, and records the topic in an issue comment.

Start a separate session in that directory:

```bash
cd ~/workspaces/h0me-cl0ud/docs-example-topic
kimi
```

Repeat with a different topic for another terminal. For example:

```bash
ruby script/worktree.rb new fix/network-policy --issue 124
ruby script/worktree.rb new docs/operations --issue 125
```

The helper refuses to open a branch already checked out elsewhere. Do not use Git's force options to bypass that protection.

## During parallel work

- Keep one issue and one focused topic per branch.
- Commit and push your branch regularly.
- Review and update the project board when work starts, waits, or completes.
- Fetch `origin/main` regularly and merge it within your own worktree when integration is needed. Rebase only unpublished work or after explicit approval; never force-push a shared branch to make integration easier.
- Run validation in every worktree before opening or updating a PR.
- Coordinate shared files through issues and early PRs; do not edit another session's checkout.
- Keep `.env`, credentials, private seeds, and logs local. Each worktree may have its own Git-ignored `.env`; no credentials are copied automatically.

## Kimi sessions

Kimi Code stores sessions per working directory. Starting `kimi` in each worktree creates independent session history. Use `kimi --continue` or `/sessions` to resume within that worktree.

Do not edit files under `~/.kimi-code/sessions/` or treat them as shared writable state. `/fork` can explore an alternate direction within the same environment, but it does not replace a separate worktree for concurrent edits. Session exports can contain sensitive code, command output, and paths; review before sharing.

See the official [Kimi session and context documentation](https://www.kimi.com/code/docs/en/kimi-code-cli/guides/sessions.html).

## Review and cleanup

List active workspaces:

```bash
ruby script/worktree.rb list
```

After the PR merges, switch to `main` in the main checkout, pull the merged result, remove the clean worktree, and delete the merged topic branch:

```bash
git switch main
git pull --ff-only origin main
ruby script/worktree.rb remove docs/example-topic
git branch -d docs/example-topic
```

The helper never force-removes a worktree. It also refuses removal when ignored files are present, because Git can otherwise delete ignored `.env`, private provisioning files, or logs without reporting them as ordinary changes. Preserve or explicitly remove those files before cleanup. If issue integration fails after creation, fix the GitHub problem and rerun the same `new TOPIC --issue NUMBER` command; an existing workspace retries only that integration. Do not delete another session's worktree or branch while it is active.

A squash or rebase merge replaces the topic commits, so `git branch -d` can refuse even after the PR merges. If that happens, verify the PR is `MERGED` with `gh pr view TOPIC --json state`, remove the clean worktree, and use `git branch -D TOPIC` only for that intentionally merged topic. Never force-delete an active or unmerged branch.
