# Ceph storage discovery

> **Historical #91 assessment:** this document records an earlier, rejected two-disk set. The current three-disk cluster uses different media and is documented in [Ceph cluster architecture and operations](ceph-cluster.md).

Issue #91 performed the read-only hardware and safety discovery required before Ceph design or installation. Discovery completed on 2026-12-11 with a **negative hardware-admission result**: the current disks and USB path must not be used for Ceph. No packages, cluster configuration, partitions, filesystems, LVM objects, or disk contents were changed. Linux automatically exposed the existing RAID members as inactive arrays when the enclosure was attached; no array was started, stopped, mounted, repaired, or written by the discovery commands.

## Verified host inventory

The following facts were collected from `ceph-01` on 2026-12-10 using key-based SSH with strict host-key checking and read-only commands:

| Item | Observed state | Design implication |
| --- | --- | --- |
| Operating system | Ubuntu 24.04.5 LTS, kernel `6.8.0-151-generic` | Matches the declared host baseline. |
| CPU | Intel Pentium Silver N5030, 4 threads | Suitable only for a modest laboratory workload; OSD requirements must be evaluated by actual media type. |
| Memory | Approximately 12 GB total, 11 GiB reported by `free`, 4 GiB swap | Below current guidance for two OSDs plus a MON; explicit memory limits and lab-only acceptance are required. |
| OS disk | `/dev/sda`, 256 GB mSATA SSD, mounted as `/` and `/boot/efi` | Must be excluded from every future OSD operation. |
| OS-disk health | SMART overall assessment `PASSED`; no logged SMART errors | This does not assess either USB disk or predict future failures. |
| Root capacity | Approximately 233 GiB filesystem, 214 GiB available | Sufficient initial package/container space; no Ceph daemon data has been created. |
| Existing storage state | No mounted external filesystem or LVM PV/VG/LV; two external disks with existing partitions later detected | Existing external data and RAID signatures must be preserved until separately addressed. |
| USB controller | xHCI with USB 3 SuperSpeed support | Controller capability does not establish enclosure, cable, UASP, or disk compatibility. |
| Time synchronization | Chrony active; system reports NTP synchronization | Meets this cephadm prerequisite. |
| Python/systemd | Python 3.12.3; systemd 255 | Meets the documented Python/systemd prerequisite. |
| LVM/SMART tools | LVM2 and smartmontools installed | Already available for later inventory and OSD preparation. |
| Ceph/container runtime | No cephadm, Ceph, Podman, or Docker command/package detected | Installation belongs to #93 after the #92 design decision. |

On 2026-12-10, the OS disk was the only entry in `/proc/partitions`, `lsblk`, and `/dev/disk/by-path`. A different Toshiba USB disk subsequently proved that a mini-PC's direct SuperSpeed USB-storage path can work. On 2026-12-11, both enclosure disks became visible to ceph-01 through the hub workaround described below. The initial absence was therefore not a generic Linux USB-storage failure.

Hardware serial numbers, filesystem UUIDs, and other unique identifiers are intentionally omitted. If stable `/dev/disk/by-id` mappings are needed to authorize OSD creation, record them only in Git-ignored private recovery material and require physical reconfirmation immediately before any write.

## Verified network and recovery state

- Wi-Fi `wlp3s0` retains `192.168.1.204/24` and the default route through `192.168.1.1`.
- Wired management VLAN 10 is up at `192.168.10.13/24`.
- Storage-client VLAN 30 is up at `192.168.30.212/24`.
- Storage-cluster VLAN 40 is up at `192.168.40.212/24`.
- SSH is active and the host remains reachable through its independent Wi-Fi recovery path.

No network or firewall setting was changed. The switch still has no internet upstream; later package and container downloads must use the host's Wi-Fi default route.

## USB enclosure and disk findings

The powered enclosure contains two ASMedia `ASM235CM` USB-to-SATA bridges. Direct connection initially produced no USB event on either mini-PC, although a keyboard, USB network adapter, and later a Toshiba USB disk could enumerate. On the Mac, both bridge devices appeared behind an ASMedia `AS2107` hub in an iVANKY USB-C dock. Reproducing the hub path on ceph-01 allowed both bridges and disks to enumerate.

The working Linux path is only **USB 2 high-speed, 480 Mb/s**, shared by both bridges. It is not a 5 Gb/s SuperSpeed connection. This confirms a SuperSpeed direct-path or negotiation problem, but does not establish whether the cable, bridge firmware, signal integrity, or host/enclosure combination is the root cause. UAS is active after enumeration; no UAS or kernel quirk was changed.

### Current local mapping

The following mapping is valid only for the currently connected hub topology. Kernel letters can change after reconnection or reboot. The bridge-specific `/dev/disk/by-id` paths contain hardware identifiers and must remain only in Git-ignored private recovery material; physically reconfirm every mapping before any future destructive operation.

| Current device | Disk and existing state | Health/admission result |
| --- | --- | --- |
| `/dev/sda` | 256 GB mSATA OS disk with `/` and `/boot/efi` | Permanently excluded from OSD operations. |
| `/dev/sdb`, hub path `usb-0:1.3` | 2 TB disk with one existing partition; no mounted filesystem | Model and SMART health could not be retrieved. SMART queries timed out and triggered UAS aborts plus a USB device reset. Reject pending hardware replacement or a clean revalidation. |
| `/dev/sdc`, hub path `usb-0:1.4` | Seagate Barracuda `ST2000DM001-1CH164`, 2 TB, with existing partitions and four Linux RAID members | Reject because of severe recorded media errors detailed below. |

The disks have distinct bridge paths, but their shared reported WWN is not a safe unique authorization key. Capacity alone is also insufficient because both are 2 TB devices.

### Failing Seagate disk

| Item | Observed state | Decision |
| --- | --- | --- |
| Model/capacity | Seagate Barracuda `ST2000DM001-1CH164`, 2 TB, 7200 rpm | Model and capacity identified; unique identifiers remain excluded from Git. |
| Existing layout | Six Linux-visible partitions, including four RAID members and approximately 8.4 GB free space | Not an empty/available Ceph device; preserve existing data and require separate destructive approval. |
| RAID state | Four pre-existing arrays automatically appeared as **inactive**; none is mounted | No recovery or repair was attempted. |
| SMART summary | Reports `PASSED` with vendor-specific marginal attributes | The summary must not override the failing attributes below. |
| Reallocated sectors | 3,440 | Evidence of substantial media failure. |
| Pending sectors | 16,824 | Unresolved unreadable sectors. |
| Offline uncorrectable | 16,824 | Further evidence of unreadable media. |
| Reported uncorrectable / ATA errors | 2,382 / 2,382 logged errors | Repeated read failures are recorded. |
| Command timeouts | Nonzero raw count | Additional reliability concern. |

**Reject this disk for Ceph.** The nominal SMART pass is not sufficient evidence of health. If its contents matter, prioritize read-only data recovery/backup; do not run Ceph, a filesystem repair, a destructive test, or a wipe as a first action.

### Second disk and transport reliability

The second disk eventually exposed its full 2 TB capacity and one partition after a slow spin-up, but repeated bounded SMART identity/health queries returned no identity data. The kernel logged UAS command aborts and reset its ASM235CM bridge. Its model, media condition, and reliable operation therefore remain unverified. The discovery did not retry with permissive SMART commands, disable UAS, or write test data.

A separate **500 GB Toshiba External USB 3.0** disk connected directly to mgmt-01 on 2026-12-11 enumerated immediately at SuperSpeed and appeared as `/dev/sdb`. It was disconnected approximately eight seconds later and could not be assessed for partitions or SMART health. This confirms that the mini-PC's USB 3 port, xHCI driver, and USB-storage stack can support an external disk; it does not validate either enclosure disk.

## Admission decision and next hardware requirements

Do not use the current two disks or this USB 2 transport for Ceph. The enclosure may remain useful for recovery or noncritical temporary storage through the working hub, but it has not demonstrated a reliable SuperSpeed path to the mini-PCs.

Before #93 or any OSD operation, obtain two healthy candidate disks and repeat #91's read-only checks with these minimum results:

1. Each disk has a unique, physically confirmed private mapping and no data that must be preserved.
2. SMART identity and health complete promptly without UAS aborts, USB resets, or concerning media attributes.
3. The negotiated transport and shared-enclosure failure domain are explicitly accepted for disposable learning data. Prefer native SATA or a stable SuperSpeed connection; do not interpret USB 2 enumeration as production suitability.
4. Existing partitions and RAID signatures are addressed only under a later, separately approved destructive plan.
5. No Ceph packages, OSD service specifications, or automatic device-consumption rules are installed before the hardware is admitted.

## Release research for #92

The [official Ceph release index](https://docs.ceph.com/en/latest/releases/) lists these stable branches on 2026-12-10:

| Release | Latest stable patch | Estimated end of life | Initial assessment |
| --- | --- | --- | --- |
| Umbrella | `21.2.0` | 2028-06-01 | Longest support window, but currently the first stable patch; verify image/cephadm compatibility before selection. |
| Tentacle | `20.2.5` | 2027-06-01 | More patch history and single-host/OSD behavior documented; shorter remaining support window. |
| Squid | `19.2.7` | 2026-12-02 | Estimated EOL has passed; do not select for a new deployment. |

This is not yet a version pin. #92 must choose one supported release, verify its cephadm/container compatibility, and record exact versions and image digests before #93 installs anything.

The [cephadm installation requirements](https://docs.ceph.com/en/latest/cephadm/install/) require Python, systemd, Podman or Docker, time synchronization, and LVM2. The documentation also provides `--single-host-defaults`, which selects an OSD CRUSH failure domain and default pool size of two for a single host. Ceph explicitly describes such clusters as generally unsuitable for production.

## Resource and OSD safety constraints

The [current minimum hardware guidance](https://docs.ceph.com/en/latest/start/minimum-hardware/) lists at least 4 GiB RAM per OSD and 5 GB per MON. Two OSDs plus one MON therefore total approximately 12.7 GiB before the MGR, operating system, and other services. ceph-01's approximately 12 GB cannot meet that combined guidance. Any two-OSD deployment must be an explicitly accepted, memory-constrained learning experiment with measured usage and no production-performance or availability claim.

The [cephadm OSD documentation](https://docs.ceph.com/en/latest/cephadm/services/osd/) states that available OSD devices must have no partitions, LVM state, mounts, filesystems, or existing BlueStore OSD. It also warns that a managed OSD specification can automatically consume newly attached matching devices. The future design must therefore:

- never use `--all-available-devices` for this laboratory;
- use an explicit, host-scoped device allowlist with a dry-run immediately before apply;
- exclude the OS disk and reject mounted, partitioned, signed, or otherwise ambiguous devices;
- require separate physical confirmation and explicit destructive-operation approval in #95; and
- prevent later attachment of a disk from silently triggering OSD creation.

USB attachment is an additional transport and power dependency. The observed USB 2 fallback and SMART-triggered reset demonstrate why enumeration alone is insufficient for admission. Any later candidate must be evaluated for bridge behavior, SMART visibility, stable enumeration, flush/cache behavior, disconnect/reset history, and the consequences of losing both OSDs through one USB controller or enclosure.

## Current recommendation

#91 is complete: the current hardware is rejected with evidence rather than left unidentified. #92 may proceed only to select replacement hardware and define the constrained laboratory design. Do not start #93 until two healthy disks have passed the admission checks above. Do not perform any OSD command against the current devices. One host, one MON, one switch, and one shared USB enclosure provide no host-level redundancy; Ceph replication will not replace independent backups.
