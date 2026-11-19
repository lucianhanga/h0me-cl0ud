# Sovereign Cloud Stack overview

## Digital sovereignty

A sovereign cloud is an environment in which an organization retains meaningful control over its infrastructure, data, technology, and operations. Running workloads in a European data center alone does not establish sovereignty.

Important dimensions include:

- **Data sovereignty:** controlling where data is stored, processed, replicated, backed up, and accessed, including control over encryption keys.
- **Legal and jurisdictional sovereignty:** understanding which laws apply, who can legally demand access, and which jurisdictions can influence operators and providers.
- **Technological sovereignty:** using open standards, inspectable software, and replaceable components so that one vendor cannot dictate the environment's technical future.
- **Operational sovereignty:** controlling identities, administration, updates, security policy, provisioning, and disaster recovery.
- **Portability and interoperability:** moving applications and data between providers without unacceptable cost or architectural rewrites.

These dimensions are goals to evaluate, not properties conferred merely by choosing a particular product.

## What SCS provides

[Sovereign Cloud Stack (SCS)](https://docs.scs.community/) is a European open-source initiative for standardized, interoperable, vendor-neutral cloud infrastructure. Its work can be understood through three connected areas:

1. **Standards:** common requirements for cloud interfaces, behavior, interoperability, and quality.
2. **Software:** modular open-source components and a reference implementation for building cloud infrastructure.
3. **Operations:** shared deployment practices, automation, testing, certification, and operational knowledge.

The [SCS mission statement](https://docs.scs.community/community/mission-statement/) places particular emphasis on open operations: operational knowledge should be shared and developed collectively, just as open-source software is.

SCS is not simply another cloud product or a replacement for its upstream technologies. It defines a standardized and testable way for those technologies to work together.

## SCS and upstream cloud technologies

The projects have different responsibilities:

| Project or framework | Responsibility |
| --- | --- |
| OpenStack | Infrastructure-as-a-Service control plane for compute, storage, networking, identity, and related services |
| Kubernetes | Orchestration of containerized workloads |
| Ceph | Distributed block, object, and file storage |
| SCS | Standards, reference implementation, operational knowledge, and compatibility testing across cloud layers |

A cloud does not become SCS-compatible merely because it installs OpenStack, Kubernetes, Ceph, or the SCS reference implementation. According to the [official SCS FAQ](https://docs.scs.community/docs/faq/), compatibility depends on meeting the applicable standards and passing the relevant tests. Operators can implement the standards differently and can adopt only the layers they need.

## Reference implementation concepts

The SCS reference implementation is a concrete blueprint, not the only permitted implementation.

For OpenStack-based infrastructure, SCS uses [OSISM](https://osism.tech/) as a deployment and lifecycle-management framework. OSISM brings together technologies such as OpenStack, Ceph, and Kolla-Ansible with operational tooling and automation.

At the Kubernetes layer, SCS work includes Cluster Stacks and [Cluster API](https://cluster-api.sigs.k8s.io/). Cluster API uses declarative Kubernetes-style APIs to manage cluster lifecycles; Cluster Stacks package the provider-specific pieces needed to create and operate SCS-oriented clusters.

These technologies are part of the reference architecture. They should not be confused with the definition of sovereignty or with a universal requirement for every SCS-compatible cloud.

## European ecosystem

SCS sits within a broader European effort to build interoperable cloud and data infrastructure while reducing strategic dependencies.

### Gaia-X

[Gaia-X](https://gaia-x.eu/) is an initiative for federated, trusted data and infrastructure ecosystems. It is not a cloud provider and does not itself supply compute, storage, or applications. Its work concerns common rules, service descriptions, identity, credentials, policy, compliance, and trust mechanisms.

The central idea is data sovereignty without isolation: participants can exchange and use data across organizational boundaries under agreed rules.

### IPCEI-CIS and 8ra

The **Important Project of Common European Interest on Next Generation Cloud Infrastructure and Services (IPCEI-CIS)** supports an interoperable, multi-provider cloud-to-edge ecosystem. The [8ra initiative](https://www.8ra.com/) provides an umbrella intended to align the resulting projects and carry their technologies and collaboration forward.

The European Commission provides the authoritative overview of the [approved IPCEI-CIS](https://competition-policy.ec.europa.eu/state-aid/ipcei/approved-ipceis/cloud_en).

### European policy and open source

European cloud policy also includes work associated with the [Cloud and AI Development Act (CADA)](https://digital-strategy.ec.europa.eu/en/policies/cloud-and-ai-development-act) and the European Commission's [open-source software strategy](https://commission.europa.eu/about/departments-and-executive-agencies/digital-services/open-source-software-strategy_en). These efforts concern infrastructure capacity, cloud and AI sovereignty, open-source ecosystems, and reduced strategic dependency. They are policy initiatives, not components of the SCS software stack; their official publications should be consulted for their current status.

## Organizations and communities

- [Open Source Business Alliance (OSBA)](https://osb-alliance.de/ueber-uns/was-ist-die-osba) hosts the Forum SCS-Standards and supports standardization and certification.
- [OpenInfra Foundation](https://openinfra.org/) stewards OpenStack and other open infrastructure projects within the Linux Foundation.
- [Cloud Native Computing Foundation (CNCF)](https://www.cncf.io/about/who-we-are/) hosts Kubernetes, Prometheus, and other cloud-native projects within the Linux Foundation.
- [ALASCA](https://alasca.cloud/en/), the Association for Operational, Open Cloud Infrastructures, develops operational open-source technologies for cloud infrastructure.
- [Linux Foundation](https://www.linuxfoundation.org/about) provides a neutral home for open-source technologies and collaborative development across software, hardware, standards, and data ecosystems.

## Implications for h0me-cl0ud

The laboratory can use SCS concepts as a learning framework without claiming to be an SCS-compatible or certified cloud. In particular, it can explore:

- how open infrastructure components complement one another;
- which behaviors standards and tests specify;
- how automation and operational knowledge affect sovereignty; and
- where a small laboratory necessarily diverges from production architecture.

The concrete implementation and any later conformance testing remain separate decisions.

## References

- [SCS documentation](https://docs.scs.community/)
- [SCS frequently asked questions](https://docs.scs.community/docs/faq/)
- [SCS mission statement](https://docs.scs.community/community/mission-statement/)
- [SCS standards](https://docs.scs.community/standards/)
- [OSISM](https://osism.tech/)
- [OpenStack](https://www.openstack.org/)
- [Kubernetes](https://kubernetes.io/)
- [Ceph](https://ceph.io/)
- [Gaia-X](https://gaia-x.eu/)
- [IPCEI-CIS](https://competition-policy.ec.europa.eu/state-aid/ipcei/approved-ipceis/cloud_en)
- [8ra](https://www.8ra.com/)
- [Cloud and AI Development Act](https://digital-strategy.ec.europa.eu/en/policies/cloud-and-ai-development-act)
- [European Commission open-source software strategy](https://commission.europa.eu/about/departments-and-executive-agencies/digital-services/open-source-software-strategy_en)
