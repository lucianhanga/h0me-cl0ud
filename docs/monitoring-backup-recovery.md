# Monitoring backup and recovery policy

This document records the recovery policy designed in [ticket #57](https://github.com/lucianhanga/h0me-cl0ud/issues/57) for [epic #56](https://github.com/lucianhanga/h0me-cl0ud/issues/56).

> **Implementation status:** #58 provides verified local Grafana and Alertmanager recovery points on current management hosts. #59 finalizes configuration-only Prometheus recovery with fresh history and explicit 15-day retention. Off-host encryption and transfer, managed retention, private-state restoration testing, and backup-health alerts remain incomplete in #60–#62.

## Objectives and scope

Recover monitoring services and their important state after configuration failure, database corruption, or loss of a management host. Git and Ansible recreate services; private backups preserve selected state.

The initial policy uses:

- Daily backups and an RPO of up to 24 hours for private state;
- An RTO target of 60 minutes for recovery onto an available, working host;
- Seven daily and four weekly retained recovery points;
- Encryption before any off-host transfer; and
- An encrypted off-host copy on `ceph-01`.

Replacement hardware procurement and physical access are outside the RTO. These are laboratory targets, not production-grade disaster-recovery claims.

## Current and target topology

### Current state

Only `mgmt-01` is a current management host. Its loss interrupts Prometheus collection, Alertmanager inspection, Grafana dashboards, and access to locally stored history. Backups are therefore required even for recovery of basic service state.

### Target state

When `mgmt-02` becomes current, run independent monitoring instances on both management hosts:

- Each Prometheus scrapes every current host and stores its own independent TSDB.
- Both instances use the same Git-managed scrape configuration, alert rules, and retention settings.
- Each Grafana receives the same provisioned dashboards and data sources but retains an independent SQLite database initially.
- Alertmanager instances remain independent while notification delivery is internal-only. Clustering, silence synchronization, and notification deduplication require a separate network design.

A single management-host failure should leave metric collection and dashboards available through the surviving host. Operators switch to the other host's SSH tunnel manually; there is no VIP, load balancer, or automatic failover. This is redundancy for selected failures, not an always-consistent replicated database.

Both hosts can still lose data through shared configuration mistakes, software defects, corruption, retention errors, or simultaneous site failure. Replication does not replace off-host backups.

## Backup locations

### Local staging

Each management host stages its own backups in:

```text
/var/lib/h0me-cl0ud/backups
```

The directory and generated files must be readable only by the backup identity and root. Local staging provides fast recovery from operational mistakes but does not protect against host loss.

### Initial off-host destination

The initial encrypted off-host destination is the current storage-oriented host `ceph-01`, under a dedicated directory:

```text
/var/lib/h0me-cl0ud-backups/mgmt-01
```

When `mgmt-02` is deployed, its independent recovery points use a separate `mgmt-02` directory. The implementation must use a dedicated restricted backup identity rather than expose broad host administration access.

Backups are encrypted on the management host before transfer. The decryption private key remains with the operator in a secure location outside the repository and outside the monitored hosts. Public-key configuration may be managed as non-secret configuration; private keys and passphrases must never enter Git, logs, issues, or metric labels.

`ceph-01` is currently just another physical lab host. This design does not claim that Ceph, replication, erasure coding, or an independent storage cluster protects these files.

### Future offsite copy

The initial destination is in the same room and failure domain. It does not protect against theft, fire, site power loss, or loss of all Munich hosts. A later copy to encrypted operator-controlled laptop/NAS storage or the planned Timișoara site is required for site-loss recovery.

## Component policy

| Component | Recreate from Git/Ansible | Private state policy |
| --- | --- | --- |
| Grafana package, service, and listeners | Yes | No backup needed for installation |
| Dashboards and provisioned data sources | Yes | Git remains authoritative; no UI-created state is authoritative |
| Grafana SQLite database | No | Back up consistently; includes users, preferences, sessions, and other UI state |
| Grafana admin password and encryption key | No | Include only in the encrypted private recovery set; never commit |
| Prometheus scrape configuration and alert rules | Yes | No separate configuration backup required |
| Prometheus TSDB history | No | Final #59 strategy is fresh history after disaster recovery; no TSDB backup |
| Alertmanager configuration | Yes | Git remains authoritative |
| Alertmanager silences and runtime state | No | Back up with a consistency method proven during restoration |
| Node exporter | Yes | No persistent state worth backing up |
| Host health collector | Yes | The next successful collection recreates its metric file |

### Prometheus history decision

#59 finalizes the decision **not to back up the TSDB**. Recovery recreates the Prometheus package, scrape configuration, labels, rules, and Alertmanager integration from Git/Ansible, then starts collecting fresh history. A disaster requiring host recovery loses all metrics from before the rebuild; availability graphs and other historical queries cover only data collected after recovery.

This choice fits the laboratory objectives because:

- Configuration and provisioned dashboards remain recoverable without a TSDB backup.
- A future second independent management host provides another current metrics view for a single-host failure, but not a consistent historical replica.
- TSDB snapshots would add storage, consistency, service-impact, and restoration complexity.
- Retention is explicitly managed as `--storage.tsdb.retention.time=15d`; it is bounded local runtime storage, not a long-term archive.
- The admin and lifecycle APIs remain disabled. No snapshot endpoint or new listener is exposed for recovery.

At the initial #59 validation on 2026-12-04, the live TSDB occupied approximately **203 MB** and held fewer than 15 days of samples. This is observed local runtime size, not a capacity forecast: block compaction, WAL state, series churn, and scrape volume change growth. **Zero TSDB bytes are included in monitoring backups or transferred by #60.** Normal operation creates no TSDB recovery-point downtime. Applying the explicit retention flag required one normal Prometheus restart and preserved existing samples; a real host loss still interrupts collection and dashboards until rebuild, with the overall 60-minute RTO target.

The nonintrusive audit checks configured and runtime retention, successful configuration reload, zero reported storage corruption, disabled admin/lifecycle APIs, loopback-only listening, healthy current targets, loaded rules, and synthetic alert behavior. It does not delete data or simulate host loss.

#### Rebuild sequence after management-host loss

1. Keep the failed host offline and reinstall replacement hardware with the `mgmt-01` autoinstall dongle, preserving its assigned hostname, address, and administrative SSH public key.
2. After physically confirming the intentional reinstall, verify access and replace only the stale cached host key:

   ```bash
   cd ansible
   ./h0me-host verify mgmt-01 --reset-host-key
   ```

3. Recreate the complete management monitoring stack:

   ```bash
   ./h0me-host site mgmt-01
   ```

   This installs the common baseline, node exporter, Prometheus, Alertmanager, Grafana, provisioned resources, and backup timer. Prometheus starts fresh history automatically; no TSDB files are copied back.

4. Restore Grafana and Alertmanager private state from the encrypted off-host recovery point. This step remains incomplete until #60 provides the off-host copy and #61 implements and proves restoration. Local #58 archives cannot recover private state if the whole management host is lost.
5. Verify the complete result:

   ```bash
   ./h0me-host audit all
   ```

   Confirm Grafana authentication and dashboards, every current Prometheus target, alert rules, Alertmanager health, and a new backup. Record actual downtime, recovery time, and the start of the new metrics history during the later #61 controlled drill.

If preserving historical metrics across total management-host or site loss becomes a requirement, supersede this decision with a separately reviewed and restore-tested TSDB strategy before including TSDB data in #60.

## Recovery objectives by scenario

| Scenario | Expected recovery |
| --- | --- |
| Bad monitoring configuration | Reapply reviewed Git/Ansible state; no private restore normally needed |
| Grafana database corruption | Restore the latest valid encrypted private recovery point and verify integrity |
| Single current `mgmt-01` loss | Rebuild an available host from Ansible and restore private state; target RTO 60 minutes |
| Single management-host loss after `mgmt-02` is current | Use the surviving host immediately; repair the failed host without stopping collection on the survivor |
| Both management hosts lost | Rebuild from Git/Ansible and restore encrypted off-host state; fresh Prometheus history under the final #59 strategy |
| Munich site loss | Not covered by `ceph-01` alone; requires the future offsite copy and available recovery hardware |

RPO for Git-managed configuration is the last merged and applied revision, not a 24-hour backup interval. The 24-hour RPO applies to private runtime state. Prometheus history is lost entirely in a both-host disaster under the final no-TSDB-backup strategy.

## Local backup operation

The `monitoring_backup` Ansible role installs `/usr/local/sbin/h0me-monitoring-backup`, a hardened oneshot systemd service, and a persistent timer on every current management host. The timer runs daily at **02:17 local time** and catches up a missed run after downtime. Installation runs an initial backup immediately. A pre-upgrade backup can be requested manually without stopping Grafana or Alertmanager:

```bash
cd ansible
./h0me-host site mgmt-01
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'sudo systemctl start h0me-monitoring-backup.service'
```

Each successful run creates a mode-`0600` archive in `/var/lib/h0me-cl0ud/backups`, atomically updates the `latest.tar.gz` symlink, and writes non-secret `last-success.json` metadata. The staging directory is root-owned mode `0700`. Archives contain:

- `grafana/grafana.db` and the private `grafana/grafana.ini`, including Grafana's admin password and encryption key;
- `alertmanager/silences` and `alertmanager/nflog`; and
- `manifest.json` with format version, UTC creation time, sizes, and SHA-256 hashes.

Grafana's database is captured through Python's SQLite online backup API. Both source and captured databases must pass `PRAGMA integrity_check`. Alertmanager 0.26.0 writes each snapshot through a synced temporary file and atomic rename in its [silence](https://github.com/prometheus/alertmanager/blob/v0.26.0/silence/silence.go) and [notification-log](https://github.com/prometheus/alertmanager/blob/v0.26.0/nflog/nflog.go) implementations. The backup accepts only stable regular files, rejects symlinks, and retries files replaced during capture. This provides complete per-file snapshots without an Alertmanager outage; it is not a cross-file database transaction. Restoration of both files is still subject to #61.

The command builds in a temporary directory on the destination filesystem, verifies member names, safe paths, sizes, hashes, and SQLite integrity, and only then publishes the archive. A failed source read, SQLite check, or archive verification removes temporary objects and preserves previous valid archives and the latest pointer. Diagnostics deliberately omit backup contents and secret values.

Run nonintrusive verification with:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'sudo /usr/local/sbin/h0me-monitoring-backup --verify-latest'
cd ansible
./h0me-host audit mgmt-01
```

The audit also checks the timer, last service result, archive permissions, nonzero size, and a freshness window of 25 hours. To inspect the next scheduled run without changing state:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'systemctl list-timers h0me-monitoring-backup.timer --no-pager'
```

Local archives are **not encrypted** and contain credentials; the root-only directory is their current security boundary. They remain on the same host and do not protect against host loss. Encryption and off-host transfer belong to #60. Managed pruning is not active yet, so archives accumulate until #60 implements the seven-daily/four-weekly policy. No restore has yet been proven by #61.

## Consistency, retention, and failure behavior

Implementation tickets must ensure:

- Grafana uses SQLite's safe online backup mechanism rather than blind copying of an active database.
- Alertmanager state is captured with a restore-tested consistency method.
- Failed collection or transfer preserves the previous valid recovery point.
- Temporary files are removed and no partial file becomes a valid recovery point.
- Retention deletes only managed backup objects and never unrelated data.
- The last known-good off-host copy is not deleted merely because a newer transfer fails.
- Backup age, duration, size, and last successful result are observable without leaking contents.

## Verification requirements

The later implementation must provide three levels of evidence:

1. **Nonintrusive:** file inventory, permissions, integrity, checksums, freshness, retention, and service health.
2. **Isolated restoration:** restore into a temporary/disposable environment and prove database integrity, Grafana authentication, dashboards, Prometheus configuration/rules, and Alertmanager state without changing live services.
3. **Controlled recovery:** after explicit approval, recover a service or host, measure RPO/RTO, and verify all current monitoring targets, alerts, and audits. Record actual interruption and data loss.

Backup success alone is not recovery evidence. The restore must be usable.

## Security and non-goals

- No backup contents, passwords, private keys, passphrases, or sensitive hardware identifiers belong in Git.
- Backup transport and storage must not expose new unauthenticated management services.
- Backup metrics may expose status and size only, not paths containing sensitive names or payload contents.
- This epic does not back up full host images, Ceph/tenant/application data, or VMs and does not implement HA failover.

## Decisions handed to implementation

- #58 implements Grafana and Alertmanager backup consistency and the local staging service/timer.
- #59 confirms fresh Prometheus history, explicit 15-day local retention, and nonintrusive runtime recovery checks; no TSDB is backed up.
- #60 implements encryption, the `ceph-01` destination, retention, and off-host verification without broad administrative exposure.
- #61 proves isolated and controlled recovery against the documented scenarios.
- #62 adds backup-health monitoring, expanded audits, and operational runbooks.
