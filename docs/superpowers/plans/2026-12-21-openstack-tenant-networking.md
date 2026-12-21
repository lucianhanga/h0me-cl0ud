# OpenStack Tenant Networking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Document physical/virtual IP allocation and tenant networking, and deliver an accessible interactive browser guide.

**Architecture:** Expand the current Markdown guide and add a dependency-free full HTML/CSS/JS page with topic-driven details, tenant examples, and semantic alternatives. Use current `admin` evidence and hypothetical A/B examples only.

**Tech Stack:** Markdown, HTML, CSS, vanilla JavaScript, Ruby/Rexml, Node syntax checking, headless Chrome.

**Spec:** `docs/superpowers/specs/2026-12-21-openstack-tenant-networking-design.md`

## Global Constraints

- Use current addresses and OpenStack Neutron/OVN references; do not invent deployed tenants or network changes.
- Mark all A/B examples hypothetical and all external direct-home routing unconfigured.
- Preserve private RFC1918 meanings, scoped NAT, and no-HA/no-public-Internet claims.
- Use high contrast, semantic controls, keyboard scrolling, and text alternatives.
- Do not commit generated screenshots, credentials, or runtime artifacts.

## Review Focus

- Incorrect project ownership of external ranges or floating IPs.
- Router gateway addresses omitted from shared-pool accounting.
- Confusion between Geneve underlay and tenant subnets.
- Low-contrast or overflow-prone interactive diagrams.
- Hypothetical examples presented as deployed state.

---

### Task 1: Tenant guide and documentation

**Files:**
- Modify: `docs/openstack-networking.md`
- Create: `docs/openstack-tenant-networking.html`
- Create: `docs/assets/openstack-tenant-networking.css`
- Create: `docs/assets/openstack-tenant-networking.js`
- Create: `test/openstack_tenant_networking_test.rb`
- Modify: `README.md`, `AGENTS.md`, `docs/openstack-compute.md`

- [ ] Write failing tests for required ranges, project ownership, quotas, hypothetical labels, accessible controls, and prohibited deployed-A/B claims.
- [ ] Implement the tenant guide, interactive topics, and documentation links.
- [ ] Run Ruby tests, JS syntax, and documentation validation.
- [ ] Render and inspect desktop/mobile and both color schemes; test topic interactions.
- [ ] Commit `docs: explain OpenStack tenant networking and IP allocation`.

### Task 2: Delivery

- [ ] Run repository validation and secret/artifact review.
- [ ] Review the complete diff and live browser evidence.
- [ ] Open a non-merged PR linked to #166.
