# Home-lab context

## Purpose

h0me-cl0ud is a proposed home laboratory for exploring how the physical and software roles in an OpenStack-based cloud fit together in the context of Sovereign Cloud Stack.

The goal is not to pretend that a small lab offers production-grade availability. It is to let each available physical or virtual component play a role analogous to its role in a genuine cloud, while making differences in scale and resilience explicit.

The mapping below is a **conceptual starting point from the initial notes**, not an approved bill of materials, capacity plan, or deployment design.

## Conceptual role mapping

| Real data center | h0me-cl0ud laboratory concept |
| --- | --- |
| Rack-mounted compute servers | Mini PCs running Linux, KVM, QEMU, and libvirt |
| Dedicated Ceph storage servers | Three mini PCs running Ceph |
| Redundant top-of-rack or leaf-spine fabric | MikroTik switching environment |
| Dedicated controller servers | Smaller hosts or virtual machines providing OpenStack controller services |
| Network gateway appliances or servers | Virtualized or small physical gateways |
| Separate out-of-band management network | SSH and available remote-management alternatives |
| 25/100 GbE high-speed connectivity | Initially 1 GbE with selective 2.5/10 GbE |
| Automated bare-metal provisioning | Ansible-based reusable host provisioning |
| Multiple availability zones | Simulated host groups and failure domains, initially `de-muc-1a` |
| Geographically distributed regions | Current Munich region `de-muc-1` and planned Timișoara region `ro-tsr-1` |

The mapping is implemented and tracked through ten [implementation epics](implementation-epics.md). Epic #2 establishes a shared [host-onboarding baseline](host-onboarding.md) for management, Ceph, and compute hosts. The products and quantities in the right-hand column are candidates to evaluate during implementation planning. They are not mandatory SCS components and are not yet final project decisions.

## Geographic layout

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/cloud-topology-dark.svg">
  <img src="images/cloud-topology-light.svg" alt="Geographic topology of Munich and Timișoara. Current Munich hosts: mgmt-01, cmp-01, ceph-01, ceph-02, and ceph-03. Planned Munich hosts: mgmt-02 and cmp-02.">
</picture>

Munich contains current hosts `mgmt-01`, `cmp-01`, `ceph-01`, `ceph-02`, and `ceph-03` in `de-muc-1` and simulated zone `de-muc-1a`. Planned Munich hosts are `mgmt-02` and `cmp-02`. The smaller Timișoara deployment is planned as `ro-tsr-1` with initial simulated zone `ro-tsr-1a`. These logical groupings support learning about failure domains; they do not by themselves establish independent infrastructure.

## What the lab can demonstrate

Depending on later design decisions, the lab can provide a setting for learning about:

- compute, controller, storage, and network roles;
- virtual-machine and distributed-storage behavior;
- physical underlays and tenant overlays;
- management, control, and data-plane interactions;
- repeatable host configuration and Infrastructure as Code;
- failure domains, degradation, and recovery procedures; and
- the relationship between upstream cloud software and SCS standards.

These are learning possibilities, not claims that every capability will be implemented.

## Limitations and non-goals

The initial documentation deliberately does not claim:

- production capacity, performance, physical resilience, or security;
- automatic high availability for virtual machines or control services;
- independent availability zones or regions merely because logical groups exist;
- out-of-band management equivalent to dedicated BMC infrastructure;
- SCS compatibility, conformance, or certification without applicable standards and tests; or
- a complete implementation of every SCS reference-architecture layer.

Small networks and converged roles can be useful for learning, but they introduce shared failure points and resource contention. Those constraints should be recorded when the implementation is designed.

## Continuing implementation decisions

The current host, operating-system, provisioning, monitoring, wired-network, backup, and recovery choices are recorded in the linked implementation guides rather than left as an undecided list. Remaining decisions are refined through the relevant epics, including:

- final hardware inventory and future role expansion;
- additional network capacity, gateways, and remote-management options;
- future Ceph/OpenStack/Kubernetes deployment and storage-redundancy policies;
- certificate authorities, identity lifecycle, and secret-management improvements;
- later availability, power-protection, and recovery validation; and
- whether and how to evaluate applicable SCS standards.

Iteration 1 has an implemented baseline on the current Munich hosts. Future iterations extend that baseline without treating planned capabilities as deployed.
