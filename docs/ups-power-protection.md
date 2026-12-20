# UPS power protection

Epic #72 covers the Eaton 5E Gen2 **5E700UD** connected by USB to `mgmt-01`. Ticket #73 is in progress: USB/NUT compatibility and local read-only queries are verified, but representative wattage and battery runtime are not yet measured. No automatic host shutdown or power interruption is enabled by this discovery increment.

## Verified discovery state

Verified on 2026-12-16 on `mgmt-01`:

| Item | Verified value |
| --- | --- |
| Catalog model | Eaton 5E700UD |
| NUT-reported model | Eaton 5E 700 G2 |
| USB identity | `0463:ffff` |
| Linux binding | `usbhid` |
| NUT driver | `usbhid-ups` 2.8.1 |
| Ubuntu packages | `nut-client` and `nut-server` `2.8.1-3.1ubuntu2` |
| NUT data server | `127.0.0.1:3493` only |
| Driver / data server / monitor | Active / active / inactive |

The live match establishes compatibility for this unit; it does not depend on assuming that every Eaton 5E variant exposes identical data. See NUT's [USBHID-UPS driver documentation](https://networkupstools.org/docs/man/usbhid-ups.html) and [hardware compatibility list](https://networkupstools.org/stable-hcl.html?manufacturer=Eaton).

Current line-power telemetry is:

| Variable | Reading |
| --- | --- |
| `ups.status` | `OL` |
| `battery.charge` | `100` percent |
| `battery.runtime` | `10822` seconds, unvalidated estimate |
| `ups.load` | `0` percent, not representative of the intended load |
| `ups.power.nominal` | `700` VA |
| `input.voltage` | `230.0` V |
| `output.voltage` | `233.0` V |
| `output.frequency` | `49.7` Hz |
| `outlet.switchable` | `no` |

The hardware rating is 700 VA / 360 W. The current zero-percent load provides no usable wattage measurement, and the runtime estimate must not be used to size shutdown margins. Attach the intended powered load and obtain real wattage measurements before a separately approved runtime test. No discharge, forced-shutdown, or outlet command was performed.

The Ubuntu NUT build prints `Init SSL without certificate database` during some local client invocations and then returns the requested data. This message is not treated as UPS health evidence.

## Ansible management

The `nut` role installs the packages and manages:

- `/etc/nut/ups.conf` with the exact USB identity and `usbhid-ups` driver;
- `/etc/nut/upsd.conf` with a loopback-only listener;
- `/etc/nut/nut.conf` in `standalone` mode so the driver/server can run; and
- `/etc/udev/rules.d/99-h0me-nut-eaton.rules`, granting the `nut` group access to only the detected USB vendor/product pair.

`nut-monitor` remains explicitly stopped and disabled, so this increment cannot initiate an automated shutdown. The `ups.yml` playbook targets only `management:&current`; the same role is also included in `site.yml` for future management-host onboarding. Planned hosts are never contacted.

From `ansible/`:

```bash
ansible-playbook playbooks/ups.yml --limit mgmt-01 \
  --private-key ~/.ssh/h0me_cloud_admin
```

For a newly admitted management host, the normal complete onboarding remains:

```bash
./h0me-host site HOSTNAME
```

The read-only UPS audit is included in `audit.yml`:

```bash
./h0me-host audit mgmt-01
```

It reads telemetry with `upsc` and lists writable settings and commands with `upsrw -l` and `upscmd -l`. It does not set values or execute UPS commands.

## Prometheus metrics and Grafana dashboard

Ticket #77 adds a Python collector at `/usr/local/sbin/h0me-ups-metrics`. A hardened oneshot service runs after installation and every 15 seconds through `h0me-ups-metrics.timer`. It invokes `upsc` with a ten-second timeout, parses only a fixed allowlist, and atomically replaces `/var/lib/h0me-cl0ud/metrics/ups.prom`. Node exporter exposes that file through its existing textfile collector; no new listener or exporter service is exposed.

Exported measurements include:

- `h0me_ups_battery_charge_percent` and `h0me_ups_battery_runtime_seconds`;
- `h0me_ups_load_percent`, `h0me_ups_power_watts` and `h0me_ups_output_power_watts` when supported, and `h0me_ups_power_nominal_volt_amperes`;
- `h0me_ups_input_voltage_volts`, `h0me_ups_output_voltage_volts`, and `h0me_ups_output_frequency_hertz`;
- boolean `h0me_ups_line_power`, `on_battery`, `low_battery`, `charging`, `discharging`, `replace_battery`, `overload`, `off`, and `bypass` states; and
- `h0me_ups_collection_success` plus `h0me_ups_last_success_timestamp_seconds` for scrape and staleness checks.

Unsupported values are omitted. Missing status or malformed/non-finite numbers reject the collection, and the previous valid file remains in place. The last-success timestamp therefore becomes stale instead of presenting an invented healthy result. Credentials, serial numbers, and unrelated identifiers are never exported. Live verification confirmed the textfile, node exporter, Prometheus, Grafana data source, and provisioned dashboard path.

Start the existing tunnels from `ansible/`:

```bash
./h0me-host tunnel
```

Open **http://localhost:3000/d/h0me-ups-health/ups-power-health**. The **UPS power health** dashboard contains utility/battery/low-battery text tiles, charge, estimated runtime, load, real power, collection age, voltage/frequency history, and power-state history. Host, region, and availability-zone selectors follow the inventory labels. Runtime remains explicitly labelled as an estimate.

<a href="images/grafana-ups-health-screenshot.png">
  <img src="images/grafana-ups-health-screenshot.png" alt="UPS power health dashboard showing online utility power, battery state and charge, estimated runtime, load, collection age, real power, and voltage, frequency, and power-state history." width="560">
</a>

NUT logs remain available through `journalctl`; Prometheus does not store those log messages. Centralized Loki/Alloy log collection remains a separate logging topic.

## Power alerts

Ticket #78 adds seven Prometheus rules. Every alert links to the UPS dashboard, and every rule has a synthetic promtool scenario for timing, firing, and recovery or missing data. No real power event is required for validation.

| Alert | Condition | Duration | Severity | Response |
| --- | --- | --- | --- | --- |
| `UPSOnBattery` | `h0me_ups_on_battery == 1` | 1 minute | Warning | Verify utility power and prepare an orderly response. |
| `UPSLowBattery` | `h0me_ups_low_battery == 1` | 30 seconds | Critical | Prepare the approved ordered-shutdown procedure once it exists. |
| `UPSLowRuntime` | Estimated runtime is at least zero and below 900 seconds | 2 minutes | Warning | Check the dashboard and actual load; the estimate is not a measured guarantee. |
| `UPSCommunicationStale` | Last successful collection is older than 90 seconds | 2 minutes | Critical | Check USB, the NUT driver/server, the collector service, and its journal. |
| `UPSOverload` | `h0me_ups_overload == 1` | 30 seconds | Critical | Reduce nonessential load and investigate the power budget. |
| `UPSBatteryReplacement` | `h0me_ups_replace_battery == 1` | 15 minutes | Warning | Schedule battery inspection or replacement. |
| `UPSMetricsMissing` | No UPS collection timestamp exists for `mgmt-01` | 5 minutes | Critical | Check the collector timer, NUT driver, node exporter, and Prometheus target. |

The low-runtime threshold is an initial warning boundary, not a validated shutdown margin. Ticket #73 must still measure representative load/runtime, and later tickets must select final shutdown thresholds. The existing Alertmanager `null` receiver remains unchanged: no external notification is sent.

View rules through **http://localhost:9090/classic/alerts**, **http://localhost:9093**, or **http://localhost:3000/alerting** after starting `./h0me-host tunnel`. To run only the synthetic UPS suite on the management host:

```bash
ssh -i ~/.ssh/h0me_cloud_admin cloudadmin@192.168.1.208 \
  'sudo promtool test rules /etc/prometheus/tests/ups-alerts.test.yml'
```

Expected result: `SUCCESS`.

## Writable settings observed

The following list was read without changing values:

| Setting | Current value |
| --- | --- |
| `battery.charge.low` | `20` percent |
| `battery.protection` | `yes` |
| `driver.debug` | `0` |
| `driver.flag.allow_killpower` | `0` |
| `outlet.desc` | `Main Outlet` |
| `output.voltage.nominal` | `230` V |
| `ups.delay.shutdown` | `20` seconds |
| `ups.delay.start` | `30` seconds |
| `ups.start.battery` | `yes` |

These are discovered defaults, not yet an approved shutdown policy. Threshold and delay changes belong to the later secured-primary and ordered-shutdown tickets.

## Commands observed

`upscmd -l` reported `beeper.disable`, `beeper.enable`, `beeper.mute`, `beeper.off`, `beeper.on`, `driver.killpower`, `driver.reload`, `driver.reload-or-error`, `driver.reload-or-exit`, `load.off`, `load.off.delay`, `load.on`, `load.on.delay`, `shutdown.return`, `shutdown.stayoff`, and `shutdown.stop`.

Listing these commands only discovers capability. In particular, `load.off`, shutdown commands, battery tests, and `driver.killpower` must not be executed during discovery. `driver.flag.allow_killpower=0` remains unchanged.

## Remaining work

- Record the powered devices, network-power dependencies, and actual normal/startup wattage.
- Verify that the UPS load readings are meaningful with the intended equipment attached.
- Measure runtime at representative load only with physical access and explicit approval.
- Select safe thresholds and shutdown margins from measured evidence.
- Complete the secured primary/secondary, ordered shutdown, telemetry, alert, supervised recovery, and release tickets #74–#80.
