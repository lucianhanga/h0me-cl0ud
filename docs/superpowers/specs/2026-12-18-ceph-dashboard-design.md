# Resilient SSH-forwarded Ceph dashboard design

## Intent

Issue #136 adds Ceph's native management dashboard so the operator can inspect and administer the cluster through a web portal. The user explicitly chose the existing Grafana-style access model: an SSH tunnel, not a listener exposed directly to the home Wi-Fi/LAN.

The current single MON and MGR on ceph-01 cannot satisfy the requirement to retain access when one Ceph node is down. This work therefore expands the control plane to three MONs and three MGRs on ceph-01, ceph-02, and ceph-03. This is a small laboratory control-plane expansion, not a claim of production-grade availability.

## Goals

- Manage all control-plane, dashboard, credential, TLS, and monitoring changes through idempotent Ansible tasks.
- Run MONs on ceph-01/02/03 using their reviewed VLAN 30 addresses and MGRs on all three current Ceph hosts.
- Serve the native dashboard with HTTPS on each MGR's management-VLAN address, TCP port 8443.
- Let the operator open the same local URL through any current Ceph host and repeat that action with another host after a failure.
- Continue receiving supported MGR metrics after a manager failover.
- Generate and preserve administrative credentials outside Git and avoid exposing private key material in logs.
- Audit management-changing dashboard API calls without recording their payloads.
- Document the remaining failure boundaries without implying transparent or tested failover.

## Non-goals and anti-goals

- No direct dashboard listener on Wi-Fi/OOB addresses or the internet.
- No Ceph dashboard access through a public load balancer or a new management-gateway/keepalived stack.
- No duplicate cephadm Prometheus/Grafana stack and no embedded Grafana iframe configuration.
- No RBD, pool-policy, disk, OSD-service, firewall, or host-power changes beyond the reviewed MON/MGR/dashboard scope.
- No intentional node, MON, MGR, OSD, disk, or power failure during normal validation.
- No distribution of the Ceph administrator keyring to ceph-02 or ceph-03 merely to operate the tunnel.
- No claim that switching SSH tunnels is transparent application failover.

## Current state and required changes

The cluster has three registered hosts, nine up/in OSDs, one MON, and one active MGR. The MGR Prometheus endpoint and Grafana Ceph health dashboard are deployed, but they currently depend on ceph-01. The native dashboard module is disabled. The existing `h0me-host tunnel` action forwards only Grafana, Prometheus, and Alertmanager through mgmt-01.

The implementation will change the reviewed Ceph role, inventory configuration, `h0me-host`, Prometheus scraping/audits, and operational documentation. The exact task breakdown and test fixtures are left to the implementation plan.

## Approaches considered

### Selected: native three-MON/three-MGR control plane with per-host SSH forwarding

Use Ceph's supported manager active/standby model and native dashboard. A dedicated `h0me-host dashboard HOST` action will SSH directly to the selected current Ceph host's inventory `ansible_host` and forward local TCP 8443 to that host's management-VLAN dashboard endpoint. The default host is ceph-01. The operator opens `https://localhost:8443`.

If the selected host or manager is unavailable, the operator stops the tunnel and runs the same command with another current host, for example `h0me-host dashboard ceph-02`. No route or SSH trust is changed on the laptop. This satisfies alternate-host access without pretending the transition is seamless.

Standby dashboard instances will use `standby_behaviour=error` and HTTP 503 rather than redirecting the browser to a management-VLAN address that the laptop cannot reach directly. Documentation will tell the operator to select another host when the endpoint is unavailable or reports standby status.

### Rejected: direct HTTPS on Wi-Fi/OOB addresses

This would make native standby redirection simpler, but would expose an administrative login interface to the home LAN. That conflicts with the selected Grafana-style tunnel boundary.

### Rejected: management gateway with keepalived

Ceph's management gateway and keepalived could provide a virtual frontend, but add another service layer, address/failover design, and operational complexity without improving the requested SSH-tunnel workflow. Native MGR active/standby behavior is sufficient for this lab.

## Ansible control-plane expansion

The Ceph role will:

1. Require a healthy existing cluster and exact current inventory membership before expansion.
2. Delegate control-plane operations to the existing administrative control host, ceph-01, without copying its private keyring to other hosts.
3. Apply explicit MON and MGR host placements rather than a host-count-only policy that could select unreviewed hosts.
4. Wait for three MONs in quorum and three running MGRs, with one active and two standbys, before configuring the dashboard.
5. Preserve the existing Ceph version, networks, OSD inventory, pool policy, and unmanaged `osd.default` service.
6. Read back the resulting placement and daemon state on every apply and make no changes when converged.

The existing assertions that deliberately require one MON/MGR will be replaced by reviewed three-host assertions. No additional current host will be selected automatically.

## Dashboard configuration, TLS, and credentials

Dashboard configuration applies to every current MGR before initial module enablement wherever possible. The role will discover the actual MGR daemon IDs and write per-daemon `server_addr` values matching their inventory management addresses:

- ceph-01: `192.168.10.13:8443`
- ceph-02: `192.168.10.14:8443`
- ceph-03: `192.168.10.15:8443`

A global ceph-01 address will remain the fail-closed fallback for an unrecognized future MGR rather than allowing an unintended wildcard listener. Port 8443, SSL enablement, standby error behavior, HTTP 503, and audit settings will be shared settings. When an already-enabled module requires reconfiguration, only the dashboard module will be restarted; the whole host or MGR daemon will not be restarted for that purpose.

A self-signed dashboard certificate will be generated through Ceph's supported command only when no certificate exists. Its private key remains in Ceph's protected configuration and is never printed, copied into Git, or returned by audits. Browsers may show a self-signed-certificate warning; this is explicit lab behavior, not a reason to disable TLS. A trusted internal CA can be considered separately.

The full-administration `admin` account is required because the user asked to manage the cluster, not only view it. Ansible will generate a high-entropy initial password into `~/private/h0me-cl0ud/credentials/ceph-dashboard-admin-password` with mode 0600. The persistent archive setup will create that directory with mode 0700. The password will be passed to Ceph through a protected file or stdin with `no_log`, never as a logged command argument. Existing credentials will not be reset on every apply; rotation requires a separate reviewed operation.

Dashboard API auditing will be enabled for non-GET management requests. Payload logging will be disabled to reduce the chance of credentials or other sensitive values entering logs.

## SSH access and failure workflow

`h0me-host dashboard HOST` will:

- accept only current Ceph inventory hosts and reject unknown or planned hosts;
- use the existing configured private key and strict SSH host-key checking;
- forward `127.0.0.1:8443` on the laptop to the selected host's management-VLAN dashboard endpoint;
- print the HTTPS URL and alternate-host instructions; and
- close the forwarding session when the operator presses Ctrl+C.

If ceph-01 is down, the operator can select ceph-02 or ceph-03. If the selected MGR is a standby, its deliberate 503 response tells the operator to select another host. This is manual, operator-visible recovery; no automatic proxy election or hidden retry is claimed.

## Metrics and existing Grafana integration

Prometheus on mgmt-01 will scrape the MGR Prometheus endpoint on all three current MGR hosts at their management addresses on port 9283, following Ceph's guidance that only the active MGR supplies cluster metrics while standbys return empty responses. Caching remains disabled and the stale-cache policy remains `fail`.

The existing node, backup, UPS, and Ceph alert suites remain installed. `CephScrapeFailing` can identify an individual unavailable MGR target. `CephMetricsMissing` must not report a total cluster-data outage merely because one standby has no cluster series; it fires when no active core health series exists. Audits will require all configured targets and at least one fresh core `ceph_health_status` sample. The existing freshness-gated Grafana panels remain in use and will show the active manager's inventory labels.

No Ceph dashboard/Grafana embedding will be enabled, avoiding mixed-content and additional credential configuration.

## Safety and validation

Validation will use focused unit/rendering tests, Ansible syntax and production lint, documentation checks, synthetic Prometheus scenarios, and read-only live checks. Deployment will be limited to current Ceph hosts and mgmt-01.

The live acceptance sequence is:

1. Apply the reviewed Ceph scope and require a healthy cluster with three MONs in quorum and three MGRs.
2. Verify exact management-only dashboard listeners, effective TLS/standby/audit settings, and no Wi-Fi/OOB listener.
3. Discover the currently active MGR through a read-only Ceph status query, open the HTTPS dashboard through `h0me-host dashboard ACTIVE_HOST`, authenticate, and verify read-only cluster inspection without making a management change. Do not force the active MGR back to ceph-01 or trigger a transition for the test.
4. Repeat the apply and require zero changes.
5. Verify each configured MGR endpoint and the supported standby response without stopping any daemon.
6. Verify Prometheus targets, fresh active metrics, existing alerts, and the Grafana dashboard.
7. Update operational documentation with access, credential handling, alternate-host steps, and the fact that deliberate failover has not been tested.

A real node/MON/MGR outage requires separate explicit approval and is not needed for this implementation. Shared host/USB dependencies, pool size 2/min-size 1, and the single monitoring host remain limitations. PR #135 is an independent pending documentation/dashboard-label fix; implementation should rebase after it is merged rather than duplicating its change.

## Builder discretion

The implementation plan may choose exact Ansible task decomposition, command wrappers, test helpers, and documentation section placement, provided it preserves this design's listener, credential, inventory, safety, and failure-behavior requirements. No further user decision is required for those implementation details.
