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
