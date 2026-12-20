# Cloud architecture concepts

This document describes concepts found in production OpenStack-based data centers. It provides a reference point for the home laboratory; it is not a mandatory SCS architecture or a deployment design for h0me-cl0ud.

Hardware quantities, device models, and network speeds mentioned here are illustrative. Actual designs depend on workload, availability objectives, budget, and operational constraints.

## Physical infrastructure roles

Servers are commonly grouped by responsibility:

- **Compute servers** provide CPU and memory for virtual machines, usually through KVM, QEMU, and libvirt.
- **Storage servers** provide distributed storage through Ceph using multiple SSDs, NVMe devices, or HDDs.
- **Network and gateway infrastructure** connects tenants, hosts, storage, external networks, and security or load-balancing services.
- **Management and controller servers** host cloud control services, databases, message brokers, monitoring, provisioning, and automation.

These roles can be separated or combined according to scale. Combining them in a lab does not change their conceptual responsibilities.

## Compute: KVM, QEMU, and libvirt

A Linux compute host normally combines several components:

| Component | Responsibility |
| --- | --- |
| Linux host OS | Process scheduling, memory management, devices, and drivers |
| KVM | Hardware-assisted CPU and memory virtualization in the Linux kernel |
| QEMU | Virtual-machine processes, device emulation, and virtual I/O |
| libvirt | Management API and tooling for virtual machines |
| VirtIO | Efficient virtual devices such as network interfaces and disks |
| Open vSwitch | Virtual network forwarding on the host |
| `nova-compute` | Connection between the compute host and OpenStack Nova |

Each virtual machine generally corresponds to a QEMU process. Virtual CPUs are represented by threads that use KVM acceleration and are scheduled by Linux across physical CPU execution resources.

The relationship is conceptual rather than a literal vertical execution pipeline: libvirt manages QEMU processes, while QEMU works with KVM facilities in the kernel.

Enterprise compute design may also involve:

- **NUMA awareness:** keeping virtual CPUs and memory close to the same physical CPU socket for predictable performance.
- **CPU pinning:** assigning selected workloads to dedicated physical CPU execution resources.
- **Huge pages:** reducing memory-translation overhead for suitable workloads.
- **SR-IOV or PCI passthrough:** providing more direct device access, with trade-offs in flexibility and migration.
- **Live migration:** moving running virtual machines between compatible compute hosts under suitable conditions.

KVM alone executes virtual machines; it does not provide a multi-host cloud control plane. OpenStack adds resource orchestration, APIs, identity, scheduling, and tenant isolation.

## Storage: Ceph

Compute and storage are often separate clusters in production. Compute hosts supply processing capacity and memory, while storage hosts supply persistent distributed storage.

A Ceph cluster uses several daemon and interface types:

| Name | Responsibility |
| --- | --- |
| OSD | Stores data and participates in replication and recovery |
| MON | Maintains cluster maps and quorum |
| MGR | Provides management functions, metrics, and dashboard modules |
| MDS | Supplies metadata services for CephFS; not required for RBD |
| RBD | Provides the block-storage interface commonly used for virtual disks and VM images |
| RGW | Provides S3-compatible object storage through the Ceph Object Gateway; no MDS is required |

A provider may expose different storage classes, for example NVMe-backed storage for latency-sensitive workloads, SSD-backed storage for general use, and HDD-backed storage for capacity-oriented data. These are examples, not prescribed SCS classes.

RBD block storage, VM images, RGW object data, and CephFS files can share the same physical OSD capacity; their logical pool limits are not independent free-space reservations. The current lab maps hot S3 `STANDARD` objects to SSD and cold `STANDARD_IA` objects to HDD, with owner-controlled lifecycle rules and no automatic transition by default. See [Ceph cluster architecture and operations](ceph-cluster.md#s3-compatible-object-storage) for deployed quotas and access boundaries.

### Redundancy and failure domains

Redundancy must be evaluated against failure domains. Ceph's CRUSH algorithm can distribute replicas across hosts, racks, and other defined domains. A suitable topology and policy can preserve access when a host or even a rack fails, but only if enough independent replicas and remaining capacity exist.

Redundancy does not eliminate the need for backups, recovery procedures, monitoring, or capacity planning.

## Physical and virtual networking

A data-center network must provide predictable connectivity, sufficient bandwidth, fault tolerance, and scalability. Leaf-spine fabrics are one common approach:

- leaf switches connect servers, often at the top of a rack;
- spine switches interconnect the leaf switches;
- redundant server links reduce dependence on one network device; and
- routed designs can use BGP and ECMP to provide multiple paths.

Server connectivity such as 25/100 GbE and uplinks such as 100/400 GbE are examples of enterprise deployments, not SCS requirements or assumptions for the home lab.

### Underlay and overlay

The **underlay** is the physical IP network formed by interfaces, switches, routers, and servers. The **overlay** provides tenant-facing virtual networks across that underlay.

In an OpenStack deployment using OVN:

- Neutron exposes the cloud networking API;
- OVN supplies logical network control and programming; and
- Open vSwitch and relevant OVN agents implement the data plane on hosts.

This separation allows multiple tenants to use isolated virtual networks while sharing physical equipment.

### Traffic domains

Production environments commonly separate these logical traffic domains:

- **Out-of-band management:** remote hardware management, power control, and recovery.
- **Management:** host administration and control-service communication.
- **Tenant overlay:** virtual-machine-to-virtual-machine traffic.
- **Storage client:** compute-to-Ceph traffic.
- **Storage cluster:** Ceph replication, recovery, and backfill.
- **External/provider:** internet, public IP, and enterprise connectivity.
- **Migration:** virtual-machine memory and state transfer during live migration.

They need not be seven separate physical networks. VLANs, VRFs, and other isolation mechanisms can share physical links, while high-bandwidth or security-sensitive traffic may justify physical separation.

A VLAN separates Ethernet broadcast domains at layer 2. A VRF separates routing tables and forwarding contexts at layer 3.

Do not configure the same IP subnet on a host's Wi-Fi/OOB interface and a wired management VLAN. VLAN separation alone does not prevent ambiguous connected routes, ARP flux, wrong source-interface selection, or OOB reachability failures. Use distinct layer 3 subnets for independent management paths, and document any routing between them.

## Control, data, and management planes

Separating three kinds of activity clarifies how a cloud works:

- **Control plane — decides what should happen.** OpenStack APIs, Nova scheduling, Placement, Neutron configuration, databases, and message queues belong here. For example, the control plane selects a host for a new virtual machine.
- **Data plane — performs the actual work.** QEMU/KVM executes virtual machines, Open vSwitch forwards packets, and Ceph stores and retrieves data.
- **Management plane — operates the infrastructure.** Provisioning, BMC access, updates, configuration management, observability, and incident recovery belong here. For example, it reinstalls a failed compute server remotely.

These planes are logical responsibilities, not necessarily three dedicated networks.

## Failure handling and availability

Enterprise cloud design assumes that hardware will fail. Expected behavior depends on the architecture and its remaining capacity:

| Failure | Possible behavior in a suitably designed environment |
| --- | --- |
| One physical disk | Ceph continues operating if redundancy and remaining capacity are sufficient |
| One Ceph storage host | Storage remains available in a degraded state while recovery is required |
| One network switch | Traffic uses surviving paths if links and routing are redundant |
| One controller | Surviving controller instances maintain API availability |
| One compute host | Its virtual machines stop; separate recovery mechanisms may restart them elsewhere |
| One rack loses power | Workloads and storage survive only if rack-level fault tolerance was designed and tested |

### Live migration is not high-availability recovery

**Live migration** moves a running virtual machine between healthy, compatible hosts, commonly for planned maintenance. It requires suitable host compatibility, networking, and storage configuration.

**High-availability recovery** restores a service or restarts a virtual machine after a failure. Recovery after a compute-host crash requires additional arrangements; neither Ceph nor KVM automatically guarantees it.

A laboratory can demonstrate either mechanism without thereby providing production-grade availability.

## Server administration and provisioning

A typical bare-metal lifecycle includes:

1. **Rack and connect:** install power and network connections and record hardware identities.
2. **Configure remotely:** use BMC interfaces such as Redfish, vendor APIs, or IPMI for inventory, power control, and firmware settings.
3. **Provision the operating system:** use PXE/iPXE, installation automation, and configuration templates.
4. **Configure the role:** use Ansible or another configuration-management system for virtualization, networking, storage, and related services.
5. **Validate and integrate:** test connectivity, hardware capabilities, security baselines, storage, and monitoring before admitting the host into a cluster.

Technologies often involved include:

- Redfish, BMC interfaces, PXE, and iPXE for hardware and boot management;
- OpenStack Ironic for bare-metal lifecycle provisioning;
- Ansible for operating-system and service configuration;
- Kolla-Ansible and OSISM for OpenStack deployment and operations;
- Cephadm for Ceph orchestration;
- Terraform or OpenTofu for declarative infrastructure provisioning; and
- Prometheus and Grafana for metrics and observability.

Their presence in this list describes the production landscape; it does not select the future h0me-cl0ud toolchain.

For the first persistent controller, the laboratory selected Kolla-Ansible because it combines repeatable Ansible lifecycle operations with versioned OpenStack containers. The [OpenStack controller guide](openstack-controller.md) records the actual single-controller scope and explains why this choice does not itself provide HA.

The broader principle is **Infrastructure as Code**: configuration is represented in version-controlled definitions that can be reviewed, tested, and applied repeatedly.

## Physical reliability

Software redundancy still depends on the physical environment:

- **Power:** redundant feeds, power distribution, UPS capacity, and backup generation.
- **Cooling:** airflow, temperature management, and thermal limits.
- **Security:** secure boot, firmware controls, physical access, and encryption.
- **Monitoring:** hardware sensors, capacity, failure alerts, and performance.
- **Recovery:** replacement drives, spare systems, and tested restoration procedures.
- **Connectivity:** redundant links, routing, WAN links, and internet providers.

A home lab normally has weaker physical guarantees, and its documentation should not hide those limitations.

## Racks, availability zones, and regions

These concepts describe different scopes:

- **Rack failure domain:** physical separation within a data center.
- **Availability zone (AZ):** an OpenStack grouping of resources, often aligned with independent physical infrastructure.
- **Region:** a separate OpenStack deployment or endpoint grouping, commonly associated with a geographic location.

For geographical resilience, providers often operate independent storage clusters at each site and replicate selected data or applications between them. Stretching one Ceph cluster across distant sites introduces latency and quorum constraints and is not the default answer to multi-region resilience.

Simulated host groups can help a laboratory understand failure domains and AZ behavior, but they do not create independent physical infrastructure by themselves.

The h0me-cl0ud topology below places current hosts `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03` in Munich, marks `mgmt-02` and `cmp-02` as planned Munich hosts, and identifies the planned Timișoara expansion. Its zones are simulated, not evidence of independent physical infrastructure.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/cloud-topology-dark.svg">
  <img src="images/cloud-topology-light.svg" alt="h0me-cl0ud region-card diagram. Current Munich hosts: mgmt-01, cmp-01, ceph-01, ceph-02, and ceph-03. Planned Munich hosts: mgmt-02 and cmp-02. Timișoara is planned.">
</picture>
