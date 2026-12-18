# Monitoring backup and recovery policy

This document records the recovery policy designed in [ticket #57](https://github.com/lucianhanga/h0me-cl0ud/issues/57) for [epic #56](https://github.com/lucianhanga/h0me-cl0ud/issues/56).

> **Implementation status:** #58 provides verified local Grafana and Alertmanager recovery points. #59 finalizes configuration-only Prometheus recovery with fresh history. #60 encrypts recovery points to Azure Blob Storage with verified transfer and retention. #61 proves isolated restoration and controlled Grafana/Alertmanager service recovery. #62 exports backup health, evaluates low-noise failure/staleness alerts, provides a Grafana dashboard, and consolidates operational runbooks.

## Objectives and scope

Recover monitoring services and their important state after configuration failure, database corruption, or loss of a management host. Git and Ansible recreate services; private backups preserve selected state.

The initial policy uses:

- Daily backups and an RPO of up to 24 hours for private state;
- An RTO target of 60 minutes for recovery onto an available, working host;
- Seven daily and four weekly retained recovery points;
- Encryption before any off-host transfer; and
- An encrypted off-host copy in Azure Blob Storage.

Replacement hardware procurement and physical access are outside the RTO. These are laboratory targets, not production-grade disaster-recovery claims.

## Backup and recovery flow

![Monitoring backup flow from consistent Grafana and Alertmanager capture through a root-only archive, post-quantum age encryption, verified Azure readback, and retention to offline decryption and recovery; Prometheus starts fresh history and excludes TSDB backups.](images/monitoring-backup-flow.svg)

The diagram separates the implemented private-state recovery path from Prometheus's intentional fresh-history policy. A successful backup is not recovery evidence: isolated restoration and explicitly approved controlled recovery provide that evidence.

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

### Azure off-host destination

#60 replaces the proposed same-room `ceph-01` destination with a private Azure Blob Storage container:

```text
https://h0mecl0ud.blob.core.windows.net/h0me-cl0ud-backups
```

Each management host has an independent prefix. `mgmt-01` objects use:

```text
de-muc-1/mgmt-01/monitoring/YYYY/MM/monitoring-TIMESTAMP.tar.gz.age
de-muc-1/mgmt-01/monitoring/YYYY/MM/monitoring-TIMESTAMP.tar.gz.age.sha256
```

The `.age` file contains the complete local archive encrypted on the management host with age v1.4.0's post-quantum recipient type. The companion checksum authenticates ciphertext readback before the object becomes the latest known-good remote recovery point. Azure Storage encryption at rest and HTTPS transport are additional layers; neither replaces client-side encryption. No plaintext archive, SAS, decryption identity, or Prometheus TSDB is uploaded.

The SAS is entered through `h0me-host offsite-setup`, is not stored on the laptop, and is written only to root-owned mode-`0600` `/etc/h0me-cl0ud/monitoring-backup/azure-backup.sas` on the management host. It never enters `.env`, Git, process arguments, logs, issues, or metrics. Rerun the setup command with a replacement SAS to rotate it, then revoke the old SAS in Azure.

The post-quantum private age identity remains only on the operator laptop, by default at `~/private/h0me-cl0ud/monitoring-backup/identity`, outside the repository and monitored hosts. The public recipient is stored at `/etc/h0me-cl0ud/monitoring-backup/backup-recipient`. Losing the private identity makes remote backups undecryptable; losing the SAS interrupts transfer but does not prevent decryption of existing ciphertext. Back up and restore the private identity with the process in [Local development environment](local-development-environment.md).

### Additional copies and failure domains

Azure is external to the Munich laboratory and removes the same-room dependency of the earlier `ceph-01` proposal. Storage-account redundancy, geographic failover, and an independently recoverable Azure account have not been verified and are not claimed. Internet access, the Azure service, the container credential, and the offline age identity are required for remote recovery. A future second copy to operator-controlled storage or another site can reduce shared control-plane and credential risks.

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

4. Configure access to the existing Azure recovery points **without uploading the newly initialized empty state**, then restore:

   ```bash
   ./h0me-host offsite-setup mgmt-01 --configure-only
   ./h0me-host recover mgmt-01 --approve --disaster-recovery
   ```

   `--configure-only` disables the offsite timer so the replacement host cannot publish a new empty latest backup. Disaster recovery deliberately skips the normal preflight backup of current state; the existing remote recovery point remains authoritative, while controlled restoration still creates local rollback copies before replacing files.

5. Re-enable normal backup operation and create a post-restore remote recovery point:

   ```bash
   ./h0me-host site mgmt-01
   ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
     'sudo systemctl start h0me-monitoring-offsite.service'
   ```

6. Verify the complete result:

   ```bash
   ./h0me-host audit all
   ```

   Confirm Grafana authentication and dashboards, every current Prometheus target, alert rules, Alertmanager health, and a new backup. Record actual downtime, recovery time, and the start of the new metrics history. The commands support host replacement, but #61 measured only controlled service recovery; full hardware-replacement RTO remains unmeasured.

If preserving historical metrics across total management-host or site loss becomes a requirement, supersede this decision with a separately reviewed and restore-tested TSDB strategy before including TSDB data in #60.

## Recovery objectives by scenario

| Scenario | Expected recovery |
| --- | --- |
| Bad monitoring configuration | Reapply reviewed Git/Ansible state; no private restore normally needed |
| Grafana database corruption | Restore the latest valid encrypted private recovery point and verify integrity |
| Single current `mgmt-01` loss | Rebuild an available host from Ansible and restore private state; target RTO 60 minutes |
| Single management-host loss after `mgmt-02` is current | Use the surviving host immediately; repair the failed host without stopping collection on the survivor |
| Both management hosts lost | Rebuild from Git/Ansible and restore encrypted off-host state; fresh Prometheus history under the final #59 strategy |
| Munich site loss | Azure removes the same-room storage dependency; recovery still requires available hardware, Azure access, valid credentials, and the offline age identity |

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

Grafana's database is captured through Python's SQLite online backup API. Both source and captured databases must pass `PRAGMA integrity_check`. Alertmanager 0.26.0 writes each snapshot through a synced temporary file and atomic rename in its [silence](https://github.com/prometheus/alertmanager/blob/v0.26.0/silence/silence.go) and [notification-log](https://github.com/prometheus/alertmanager/blob/v0.26.0/nflog/nflog.go) implementations. The backup accepts only stable regular files, rejects symlinks, and retries files replaced during capture. This provides complete per-file snapshots without an Alertmanager outage; it is not a cross-file database transaction. #61 validates both restored files through isolated and controlled service recovery.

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

Local archives are **not encrypted** and contain credentials; the root-only directory is their security boundary. #60 applies the same managed daily/weekly selection to local files after their remote counterparts are verified, while always preserving the latest local archive.

## Azure offsite operation

The offsite oneshot service runs daily at **02:37 local time**, after the local backup, through `h0me-monitoring-offsite.timer`. It verifies each local archive, encrypts new recovery points with `AGE_PQC_REQUIRED=YES`, uploads with no-overwrite semantics, downloads and checks ciphertext, and only then updates non-secret `last-offsite-success.json` metadata. Existing remote objects are never overwritten.

Remote and local retention keeps the latest seven UTC daily recovery points, the latest four ISO-weekly points, and the current latest. Only exact filenames under the management host's fixed prefix are eligible for pruning. Invalid or unrelated objects are ignored. A complete paginated listing is required before deletion. Collection, encryption, upload, listing, readback, or pruning errors abort with a detectable service failure and preserve known-good state; the latest remote object is always retained.

Initial setup and manual verification use:

```bash
cd ansible
./h0me-host site mgmt-01
./h0me-host offsite-setup mgmt-01
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'sudo systemctl start h0me-monitoring-offsite.service'
./h0me-host audit mgmt-01
```

The setup command downloads and verifies the pinned age toolchain, creates a post-quantum identity only if needed, prompts for the SAS without echo, and starts the first transfer. It prints only the local identity/recipient paths. `offsite-setup` also handles later SAS rotation. The audit checks protected credential modes, timer/service results, metadata freshness within 25 hours, pinned age v1.4.0, and remote ciphertext readback without displaying the SAS or object contents.

## Recovery validation

Run the nonintrusive isolated test with:

```bash
./h0me-host recovery-test mgmt-01
```

The wrapper downloads only encrypted ciphertext through the management host, decrypts it with the offline identity on the laptop, and transfers the verified archive over SSH into a private temporary directory. On `mgmt-01`, temporary Grafana, Alertmanager, and Prometheus instances listen on distinct loopback ports and use temporary data directories. The test verifies:

- Grafana SQLite integrity, restored admin authentication, the Cloud health dashboard, and Prometheus/Alertmanager data sources;
- Alertmanager startup and readable restored silences/runtime state; and
- Prometheus configuration, synthetic rules, and a healthy new scrape in a fresh temporary TSDB.

It terminates all temporary processes and removes temporary files without changing live service configuration or data.

Controlled service recovery requires the separate explicit approval flag:

```bash
./h0me-host recover mgmt-01 --approve
```

Before changing live state, the command creates and verifies a fresh local and Azure recovery point. It captures rollback state through SQLite online backup and stable file reads, stops only Grafana and Alertmanager, atomically installs restored files with their original ownership and modes, restarts the services, and checks Grafana authentication plus Alertmanager/Prometheus health. Any failure triggers restoration of the rollback state. Prometheus and its TSDB are never stopped or restored.

On 2026-12-04, real Azure ciphertext readback and the isolated test passed. Controlled Grafana/Alertmanager recovery completed in **9.79 seconds**, within the 60-minute service-recovery target. Prometheus's start timestamp was identical before and after. The test restored zero silences because none existed, created a fresh backup immediately beforehand, and produced no intentional private-state delta. This is service-level recovery evidence, **not a measured full hardware replacement or 60-minute host-rebuild RTO**. Normal scheduled private-state RPO remains up to 24 hours. #62 now provides backup-health metrics, alerts, dashboard visibility, and operational response runbooks.

## Operational monitoring and viewing guide

#62 adds event-driven health export through `/usr/local/sbin/h0me-monitoring-backup-metrics`. Both oneshot backup services invoke it after completion with `ExecStopPost`; collector failure is ignored by systemd so it cannot turn a successful backup into a failed one. Missing samples are detected separately. The collector atomically replaces `/var/lib/h0me-cl0ud/metrics/monitoring-backup.prom` in node exporter's existing textfile directory. Both units retain `ProtectSystem=strict` and explicitly allow writes to the backup and metrics directories with `ReadWritePaths`; removing the metrics-directory permission would leave stale timestamps even when backups succeed.

The only metric label is `scope="local"` or `scope="offsite"`; Prometheus adds the normal host/target labels. Samples contain no credential, object name, object path, checksum, or backup content.

| Metric suffix | Meaning |
| --- | --- |
| `h0me_monitoring_backup_last_success_timestamp_seconds` | Newest successful local archive or verified Azure recovery point |
| `h0me_monitoring_backup_last_attempt_timestamp_seconds` | Start of the last local/offsite service attempt |
| `h0me_monitoring_backup_last_attempt_success` | `1` for success, `0` for failure |
| `h0me_monitoring_backup_last_duration_seconds` | Last service duration |
| `h0me_monitoring_backup_size_bytes` | Local archive or encrypted Azure object size |

Prometheus loads these low-noise alerts:

| Alert | Condition | Delay |
| --- | --- | --- |
| `MonitoringBackupFailed` | Last local/offsite attempt is unsuccessful | 15 minutes |
| `MonitoringBackupStale` | Last success is older than 90000 seconds (25 hours) | 30 minutes |
| `MonitoringBackupMetricsMissing` | A reachable management target has no backup-attempt samples | 30 minutes |

Synthetic promtool tests cover pending, firing, recovery, the exact RPO threshold, and per-host missing samples. External notifications remain disabled: firing alerts appear in Prometheus, Alertmanager, and Grafana but do not send email or chat messages.

### How to see backup health

Start the existing encrypted tunnels from `ansible/` and leave the command running:

```bash
./h0me-host tunnel
```

Then open:

- **Grafana Backup health dashboard:** http://localhost:3000/d/h0me-backup-health/backup-health
- **Prometheus backup alerts:** http://localhost:9090/classic/alerts
- **Alertmanager:** http://localhost:9093
- **Grafana Cloud health overview:** http://localhost:3000/d/h0me-cloud-health/cloud-health

The dashboard shows local/Azure backup age, last attempt result, recovery-point size, duration, firing-alert count, and age/result history. Green age is within 24 hours, amber starts at 24 hours, and red starts at 25 hours. Select the time range in Grafana's upper-right time picker; the default is the last 24 hours.

For terminal verification:

```bash
./h0me-host audit mgmt-01
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'systemctl status h0me-monitoring-backup.service h0me-monitoring-offsite.service --no-pager'
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'curl -fsS http://127.0.0.1:9100/metrics | grep h0me_monitoring_backup'
```

### Scheduled and pre-upgrade operation

Local backup runs at 02:17 and Azure synchronization at 02:37. Before an upgrade, create and verify both recovery points explicitly:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'sudo systemctl start h0me-monitoring-backup.service && sudo systemctl start h0me-monitoring-offsite.service'
./h0me-host audit mgmt-01
```

### Alert response runbooks

- **`MonitoringBackupFailed` for local:** inspect `systemctl status h0me-monitoring-backup.service` and its journal, confirm Grafana/Alertmanager source health and free space, rerun the local service, and verify `latest.tar.gz`. Previous valid archives remain intact after collection failure.
- **`MonitoringBackupFailed` for offsite:** inspect the offsite service, management-host Internet connectivity, SAS expiry, and Azure availability. Rotate the SAS with `./h0me-host offsite-setup mgmt-01` if needed, then rerun the offsite service. Never print the SAS into logs or issues.
- **`MonitoringBackupStale`:** check both timers with `systemctl list-timers`, host time synchronization, the last service result, and the most recent successful metadata. A service that never succeeds eventually produces both failure and stale alerts; fix the underlying failure rather than silencing only staleness.
- **`MonitoringBackupMetricsMissing`:** run `sudo /usr/local/sbin/h0me-monitoring-backup-metrics`, verify `/var/lib/h0me-cl0ud/metrics/monitoring-backup.prom`, node exporter on port 9100, and the Prometheus target. Missing metrics do not prove that a backup failed; they mean its health cannot be observed.
- **Azure outage:** local backups continue. The offsite service exits nonzero and preserves the last known-good remote/latest metadata. Retry after Azure or networking recovers; do not delete older remote objects to clear the alert.

### Credential, retention, and recovery operations

Rerun `offsite-setup` with a replacement SAS for routine rotation. Losing the SAS interrupts uploads but does not affect decryption of existing ciphertext. Losing the offline age private identity makes existing remote backups undecryptable: preserve a secure offline backup of that identity. If it is lost, generate a new identity through setup and create fresh recovery points; old ciphertext cannot be recovered.

Retention deletes only exact managed local filenames and remote objects under the host's fixed prefix. Do not run broad container deletion or remove unrelated objects to resolve capacity issues. The latest remote object and current latest local archive are always retained; failures stop further pruning.

For usable-state verification and recovery, use the existing `./h0me-host recovery-test mgmt-01`, `./h0me-host recover mgmt-01 --approve`, and replacement-host `--configure-only` / `--disaster-recovery` runbooks above. Backup-health visibility is not evidence that a new restore succeeded; record recovery tests separately.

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

The implementation provides three levels of evidence:

1. **Nonintrusive:** file inventory, permissions, integrity, checksums, freshness, retention, and service health.
2. **Isolated restoration:** restore into a temporary/disposable environment and prove database integrity, Grafana authentication, dashboards, Prometheus configuration/rules, and Alertmanager state without changing live services.
3. **Controlled recovery:** after explicit approval, recover a service or host, measure RPO/RTO, and verify all current monitoring targets, alerts, and audits. Record actual interruption and data loss.

Backup success alone is not recovery evidence. The restore must be usable.

## Security and non-goals

- No backup contents, passwords, private keys, passphrases, or sensitive hardware identifiers belong in Git.
- Backup transport and storage must not expose new unauthenticated management services.
- Backup metrics may expose status and size only, not paths containing sensitive names or payload contents.
- This epic does not back up full host images, Ceph/tenant/application data, or VMs and does not implement HA failover.

## Implementation record

- #58 implements Grafana and Alertmanager backup consistency and the local staging service/timer.
- #59 confirms fresh Prometheus history, explicit 15-day local retention, and nonintrusive runtime recovery checks; no TSDB is backed up.
- #60 implements age encryption, the Azure Blob destination, seven-daily/four-weekly retention, and off-host verification without broad administrative exposure.
- #61 proves isolated restoration and controlled Grafana/Alertmanager service recovery, records actual interruption, and leaves full hardware-replacement timing as a separately reported limitation.
- #62 adds backup-health monitoring, expanded audits, and operational runbooks.
