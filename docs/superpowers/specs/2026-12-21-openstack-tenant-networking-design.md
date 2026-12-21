# OpenStack tenant networking guide design

## Intent

Ticket #166 expands the existing IP-range guide into a tenant-focused explanation and interactive browser experience. Readers should be able to distinguish physical host/VLAN ranges, per-project Neutron networks, external allocation pools, and public meanings without assuming every tenant receives a dedicated floating range.

## Content decisions

- Use official Neutron self-service/provider and OVN routing references.
- Explain per-project private networks, DHCP, metadata, logical routers, Geneve underlay, security groups, quotas, and project-owned floating IPs.
- Explain that external subnets are shared provider resources. Projects do not automatically receive dedicated CIDRs; they receive allocations on demand, bounded by pool availability and project quotas.
- Use the deployed `admin` project and `h0me-test-01` for current evidence. Tenant A/B examples are explicitly hypothetical and never described as deployed.
- Show that external router gateways can consume allocation-pool addresses in addition to VM floating IPs. Current `192.168.100.2` is reserved separately; hypothetical gateways use pool addresses.

## Interactive approach

Use one full HTML document with responsive, high-contrast cards and orthogonal conceptual relationships. Topic buttons update the explanation and highlight relevant nodes without dimming text. Native disclosures provide deeper details, while semantic tables provide equivalent non-interactive content.

Views:

1. Physical underlay and Geneve transport.
2. Current `admin` fixed/floating mapping.
3. Hypothetical tenant A/B shared-pool allocation and quotas.
4. Inbound/outbound packet flow.
5. Current versus proposed direct home-LAN access.

Keep the existing ProxyJump/current NAT behavior and proposed FRITZ route clearly distinct. Do not imply deployed tenant A/B networks, provider redundancy, Internet-public addresses, or HA.

## Documentation approach

Expand `docs/openstack-networking.md` with tenant ownership, quotas, pool allocation, examples, and OpenStack references. Link the committed `docs/openstack-tenant-networking.html` guide and existing SVG from the main README and agent sources.

## Verification

Use Ruby documentation/content tests and JavaScript syntax checks. Validate documentation links and SVG assets, then render desktop/mobile and both color schemes. Inspect contrast, overflow, topic interaction, and factual state labels before opening a non-merged PR.
