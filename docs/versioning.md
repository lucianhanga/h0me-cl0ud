# Versioning and component lifecycle

## Executive summary

Each component keeps its own upstream or semantic version. A CalVer cloud release records an immutable, tested combination of those components in `releases/manifest.yml`. Hosts run one declared cloud release, while APIs and workload images may intentionally support several versions during migration. Component upgrades use canary, rolling, blue/green, or replacement strategies according to their state and redundancy. Deprecation starts migration; end of life ends support; retirement removes the component only after consumers and data are safely migrated.

## Principles

1. Do not use one version number to imply that every part of a distributed cloud changes atomically.
2. Never modify an already-published release. Publish a new version instead.
3. Separate supported coexistence from temporary compatibility during upgrades.
4. Record exact versions and image digests, not mutable labels such as `latest`.
5. Hostnames, regions, and availability zones are identifiers, not versions. A new deployment number such as `de-muc-2` does not mean a software upgrade.

## Version models

| Component | Version model | Coexistence rule | Preferred release strategy |
| --- | --- | --- | --- |
| Repository, Ansible roles, operational contracts | SemVer | One declared version per host | Canary, then rolling |
| Integrated cloud release | CalVer plus immutable manifest | Older manifests remain available for reference and recovery | Staged release by host or region |
| Ubuntu, kernel, firmware | Upstream version and support window | No arbitrary permanent mixture | Staged replacement or re-provisioning |
| OpenStack services | Upstream release and documented upgrade path | Only documented compatibility | Rolling or blue/green with expand/contract migrations |
| OpenStack APIs | Microversions, not SemVer | Older supported microversions coexist for clients | Additive expansion, deprecation, contract later |
| Ceph | Upstream major and patch version | Mixed versions only during supported upgrades | Ordered, health-gated cephadm rolling upgrade |
| Kubernetes | SemVer terminology plus version-skew policy | Only within supported skew and upgrade window | Control plane first, then drained workers |
| VM images and container workloads | Immutable tag and content digest | Multiple versions may remain for consumers | Canary, blue/green, or replacement |
| Network configuration | Declared schema version and content hash | Candidate and current configuration may coexist briefly | Validate, apply, verify, roll back if needed |
| Documentation and diagrams | Repository release | Follow the documented component release | Review with the associated change |

## Version increments

[Semantic Versioning](https://semver.org/) uses `MAJOR.MINOR.PATCH`:

- Increment patch for backward-compatible fixes.
- Increment minor for backward-compatible features and deprecations.
- Increment major for incompatible public contracts.

The repository remains in `0.y.z` during initial development. A stable operational contract is required before `1.0.0`.

[Calendar Versioning](https://calver.org/) communicates release age rather than compatibility. Cloud releases use `cloud-YYYY.0M.MICRO`, such as `cloud-2026.12.0`. Compatibility and migration requirements remain explicit in release notes.

## Coexistence and replacement

Supported coexistence is appropriate for API microversions, VM images, and workloads whose consumers migrate at different speeds. [OpenStack microversion discovery](https://docs.openstack.org/api-guide/compute/microversions.html) lets clients select a supported API behavior explicitly; `latest` is not a safe production pin.

Upgrade compatibility is temporary. [Kubernetes version-skew rules](https://kubernetes.io/releases/version-skew-policy/) define which components may lag during an upgrade. [Cephadm orders daemon upgrades and checks cluster availability](https://docs.ceph.com/en/latest/cephadm/upgrade/). Neither is permission to operate unsupported versions indefinitely.

Ceph major downgrades are unsupported. Returning to an earlier major release requires a replacement cluster and data migration or restore. Treat stateful rollback as a data-recovery exercise, not a package downgrade.

## Lifecycle states

![Component lifecycle from planned through supported, deprecated, and end of life to retired, with a security or safety emergency exception that may skip deprecation when the reason and recovery plan are recorded.](images/component-lifecycle.svg)

- **Planned:** selected for future work, but not deployed.
- **Supported:** deployed and receives fixes and security updates.
- **Deprecated:** still supported, but consumers must migrate to a named replacement.
- **End of life:** no fixes or security updates; operation should be exceptional and time-limited.
- **Retired:** removed from service after migration, backup, restore validation, and approval.

A component may skip deprecation only for an emergency removal required by a security or safety incident. Record the reason and recovery plan.

### Lifecycle metadata

The manifest records the release, component version, status, deployment hosts, release date, and applicable support/deprecation/EOL/retirement dates. Dates use exact `YYYY-MM-DD` calendar dates and must follow lifecycle order, including missing intermediate states; support cannot end before release or after EOL. The cloud release date must not predate an included component's release date. Badge URLs and accessible alt text must both reflect the manifest versions. Planned components use exactly `version: planned`, have no deployment hosts, and have no release date. Supported components have deployment hosts. Retired components have no deployment hosts and require a retirement date. `version: unverified` means an installed component could not be queried; it is not a substitute for future inventory collection.

### Retirement checklist

Before removing a component:

- Identify all consumers and confirm no remaining usage.
- Deploy and verify the replacement.
- Migrate workloads and configuration.
- Back up data and test restoration where applicable.
- Update monitoring, documentation, badges, and the release manifest.
- Record the retirement decision and date.

## Release strategies

- **Canary:** apply to one host, observe health and behavior, then expand. For the common baseline, `cmp-01` is the initial canary.
- **Rolling:** update one redundant service or host at a time with health gates. Follow Ceph's daemon order and Kubernetes' upgrade order.
- **Blue/green:** maintain two environments and switch traffic after validation. Shared databases require compatible expand/contract migrations.
- **Replacement:** deploy new immutable hosts or images and retire the old ones after migration.
- **Parallel versions:** use only with explicit consumer need, support windows, usage monitoring, and a retirement condition.

See the blue/green and canary descriptions by Martin Fowler for the shared-state and migration constraints: [BlueGreenDeployment](https://martinfowler.com/bliki/BlueGreenDeployment.html) and [CanaryRelease](https://martinfowler.com/bliki/CanaryRelease.html).

## Manifest and badges

`releases/manifest.yml` is the source for the repository's declared release. `script/validate-release.rb` checks its schema, lifecycle values, dates, current-host release assignments, and README badges.

README badges represent the declared manifest, not live host state. They are updated in the same change as the manifest and must not be interpreted as proof that every host is currently online or converged. Live verification uses `h0me-health`, `verify-host.rb`, service checks, and Prometheus health.

## Release checklist

1. Update component versions, digests, lifecycle metadata, and release notes.
2. Update badges and affected documentation in the same commit.
3. Run `ruby script/validate-release.rb` and the normal repository validation.
4. Apply the canary and verify health, connectivity, metrics, and rollback readiness.
5. Expand gradually within documented compatibility limits.
6. Tag the immutable release only after validation and review.
