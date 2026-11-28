# Ansible host monitoring

This Ansible configuration supports epic #2's initial monitoring increment:

- installs Ubuntu's `prometheus-node-exporter` package on every current inventory host;
- enables the exporter on TCP port `9100`; and
- installs Prometheus on current hosts in the `management` group and configures it to scrape every current inventory host.

The inventory distinguishes current and planned hosts with `deployment_status`. Current hosts are `mgmt-01`, `cmp-01`, and `ceph-01`. Planned Munich hosts are `mgmt-02`, `cmp-02`, `ceph-02`, and `ceph-03`. Playbooks and Prometheus scraping target only the `current` group; planned hosts retain their addresses and topology without requiring them to be online. Grafana, alerting, wired VLAN configuration, Ceph, and OpenStack are outside this increment.

## Prerequisites

- Ubuntu Server 24.04 LTS hosts installed with the autoinstall template.
- Static host IPv4 addresses matching `inventory/hosts.yml`.
- SSH access as `cloudadmin` using the corresponding private key or SSH agent.
- Ansible Core on the administration machine.
- Internet access on the hosts for Ubuntu packages.

No private key, Wi-Fi passphrase, sudo password, or other secret is stored in this directory.

## Validate and apply

Run commands from this `ansible/` directory:

```bash
ansible-inventory --graph
ansible current -m ping --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/site.yml --check --diff --private-key ~/.ssh/h0me_cloud_admin
ansible-playbook playbooks/site.yml --private-key ~/.ssh/h0me_cloud_admin
```

Omit `--private-key` when the key is already loaded in SSH agent. Check mode reports planned changes but does not replace applying the playbook and verifying the services.

To target only the first host during initial validation:

```bash
ansible-playbook playbooks/site.yml --limit mgmt-01 --private-key ~/.ssh/h0me_cloud_admin
```

## Verify collection

Check one exporter from each host type, then confirm the Prometheus server:

```bash
curl http://192.168.1.201:9100/metrics
curl http://192.168.1.202:9100/metrics
curl http://192.168.1.204:9100/metrics
curl http://192.168.1.201:9090/-/ready
```

Open `http://192.168.1.201:9090/targets` and verify that all three current `node` targets are `UP`. Planned hosts must not appear as scrape targets until their status changes to `current`. A successful Ansible run alone does not prove that all scrape targets are reachable.

Both node exporter and this initial Prometheus configuration listen without authentication. Use them only on the trusted laboratory network and restrict their exposure when the management VLAN and firewall design is implemented.
