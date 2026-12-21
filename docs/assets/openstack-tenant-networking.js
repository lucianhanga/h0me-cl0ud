const flows = {
  overview: {
    badge: 'Overview',
    title: 'Physical underlay and OpenStack objects are different layers',
    text: 'Physical VLANs connect hosts. Neutron adds tenant subnets, logical routers, external subnets, and floating IPs. Geneve carries those virtual networks over the VLAN 20 underlay; it does not create a per-tenant VLAN.',
    active: []
  },
  admin: {
    badge: 'Deployed admin project',
    title: 'admin: one fixed IP and one floating IP',
    text: 'The deployed admin project owns h0me-test-01: fixed 192.168.200.195 on h0me-tenant and floating 192.168.100.13 from h0me-external. The router maps them with DNAT/SNAT.',
    active: ['vm', 'router', 'floating', 'nat']
  },
  tenants: {
    badge: 'Hypothetical tenants',
    title: 'Tenant A and B share the external pool but not a tenant network',
    text: 'These are hypothetical alternatives, not deployed resources. A and B can have different private subnets, quotas, security groups, routers, and project-owned floating IPs while using the same external subnet and gateway path.',
    active: ['tenantA', 'tenantB', 'router', 'floating']
  },
  inbound: {
    badge: 'Current inbound',
    title: 'Current SSH from the development laptop',
    text: 'Laptop → ProxyJump through mgmt-01 Wi-Fi → floating IP → OVN router DNAT → VM fixed IP. The proposed direct home route would remove the ProxyJump requirement, but it is not configured.',
    active: ['laptop', 'wifi', 'floating', 'router', 'vm']
  },
  outbound: {
    badge: 'Current outbound',
    title: 'VM outbound through two different NAT roles',
    text: 'VM fixed → OVN router → floating IP → kolla-nat → mgmt-01 Wi-Fi → FRITZ!Box → Internet. OpenStack maps fixed/floating; the host and FRITZ provide transport.',
    active: ['vm', 'router', 'floating', 'nat', 'wifi', 'fritz', 'internet']
  },
  pools: {
    badge: 'Allocation accounting',
    title: 'Pool addresses are shared, allocated on demand, and also used by routers',
    text: 'The current /28 reserves .0 and .15, host .1, and router .2. The floating pool is .10–.14. A project quota can limit allocations further. Hypothetical gateways .10 and .12 consume pool addresses too, so gateway consumption must be included when planning capacity.',
    active: ['tenantA', 'tenantB', 'router', 'floating', 'nat']
  }
};

const nodeDetails = {
  internet: ['Internet-public address', 'This belongs to the FRITZ!Box WAN side. No Internet-public IP is assigned to the VM.'],
  fritz: ['FRITZ!Box · 192.168.1.1', 'The home router provides DNS and outbound NAT. A future static route could send the OpenStack external /28 through 192.168.1.208.'],
  laptop: ['Development laptop', 'Today SSH uses ProxyJump through mgmt-01. Direct floating-IP access requires the proposed static route and matching forwarding rules.'],
  wifi: ['mgmt-01 Wi-Fi · 192.168.1.208', 'The management host connects the OpenStack external veth to the home LAN without attaching Wi-Fi to OVS.'],
  vlan10: ['VLAN 10 · management', 'Physical management for the switch and bare-metal hosts. It is not the tenant subnet or external floating pool.'],
  vlan20: ['VLAN 20 · Geneve underlay', 'This carries encapsulated tenant traffic between physical hosts. It is not the 192.168.200.0/24 tenant subnet.'],
  storage: ['VLAN 30 / 40 · storage', 'VLAN 30 is the storage-client network; VLAN 40 is Ceph cluster traffic. RBD is not integrated with the VM.'],
  vlan50: ['VLAN 50 · migration', 'Reserved for VM migration traffic. One compute host cannot demonstrate live migration.'],
  tenantA: ['Hypothetical tenant A', 'Illustrative only: tenant A could own 192.168.210.0/24, a router at .10, and floating .11. Quotas and security rules remain project-specific.'],
  tenantB: ['Hypothetical tenant B', 'Illustrative only: tenant B could own 192.168.220.0/24, a router at .12, and floating .14. A and B remain isolated from each other.'],
  vm: ['VM fixed IP · 192.168.200.195', 'The actual address on h0me-test-01’s virtual NIC in the admin project. It comes from the tenant DHCP pool.'],
  router: ['OVN logical router', 'The router provides east/west routing between subnets and north/south NAT to the external network. It is not a RouterOS VLAN interface.'],
  floating: ['Floating IP · 192.168.100.13', 'Allocated to the admin project from .10–.14 and mapped to the admin VM’s fixed address. It is external/public relative to the tenant, not Internet-public.'],
  nat: ['kolla-nat · 192.168.100.1', 'The management host side of the veth pair. Scoped forwarding and host NAT connect the OpenStack external subnet to Wi-Fi.']
};

function selectTopic(name) {
  const flow = flows[name];
  document.querySelector('#detail-badge').textContent = flow.badge;
  document.querySelector('#detail-title').textContent = flow.title;
  document.querySelector('#detail-text').textContent = flow.text;
  document.querySelectorAll('.topic-button').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.topic === name));
  });
  document.querySelectorAll('.node').forEach(node => {
    node.classList.toggle('is-active', flow.active.includes(node.dataset.node));
  });
  document.querySelector('#pool-panel').hidden = name !== 'pools';
}

document.querySelectorAll('.topic-button').forEach(button => {
  button.addEventListener('click', () => selectTopic(button.dataset.topic));
});

document.querySelectorAll('.node').forEach(node => {
  node.addEventListener('click', () => {
    const [title, text] = nodeDetails[node.dataset.node];
    document.querySelector('#detail-badge').textContent = 'Selected node';
    document.querySelector('#detail-title').textContent = title;
    document.querySelector('#detail-text').textContent = text;
  });
});
