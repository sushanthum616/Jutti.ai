# RestroPilot enterprise discovery

Audit date November 18, 2026. Product direction approved for discovery and planning.
Application work requires a separately approved milestone.

## Executive assessment

RestroPilot has valuable operational foundations and a coherent React product interface.
Exact stock arithmetic, internal inventory transactions, durable command replay and
audit evidence, Cognito verification, and selected restaurant-authorized reads provide
a base for commercial development. The current application is a local demonstration
with partial integration. Its public deployment boundary, organization model,
onboarding, operating controls and present-day intelligence remain incomplete.

The recommended next engineering milestone is **Authenticated two-restaurant operational read
pilot**. Close the launch/configuration bypass, expose only approved authenticated
reads, and prove isolation through the actual browser. Broad feature expansion would
increase the amount of data exposed through an incomplete authorization boundary.

## Product progression

| Stage | Customer outcome | Release condition |
| --- | --- | --- |
| Current RestroPilot | Local manager sign-in, saved inventory, configured low-stock and history, operational read tools, historical ML and agent prototypes | Demonstrated local workflows with feature-specific limitations |
| Commercial MVP | An invited manager connects an approved data source, checks reliable stock and sales, and gets evidence-linked help for their own restaurant | Authorized deployment surface, governed data, supported workflows, restore proof, monitoring, customer agreement and pilot acceptance |
| Enterprise RestroPilot | Organizations control multiple locations, teams, integrations, reports and plans with auditable support | Proven multi-location permissions, entitlements, scale, recovery and contracted service levels |

Commercial MVP scope and pricing remain product hypotheses. No item is designated
PRODUCTION READY. Competitor pages and repository popularity do not establish
customer demand or production suitability.

## Reading order

1. [Current capabilities, architecture and evidence](current-state-audit.md)
2. [Competitor matrix](competitor-matrix.md)
3. [GitHub research catalog](github-research-catalog.md)
4. [Research papers and standards](research-review.md)
5. [Open-source provenance](open-source-provenance.md) and [skills review](codex-skills-registry.md)
6. [Positioning and commercial gaps](product-positioning.md)
7. [Tenant and permission proposal](tenant-and-permission-design.md)
8. [Database assessment](database-assessment.md)
9. [Security baseline](../security/enterprise-security-baseline.md)
10. [API standards](../architecture/api-standards.md) and [design system](../design/restropilot-design-system.md)
11. [Operations and reliability](operations-readiness.md)
12. [Commercial readiness scorecard](commercial-readiness.md)
13. [Prioritized roadmap](enterprise-roadmap.md)
14. [Open evidence and decisions](research-blockers.md)
15. [Astra review](astra-review.md)

## Scope and reproducibility

Inspected main at `29346fb632e4111b8a049770af0af8ea9abe9262`, its merged work,
open PR #169 and remote unmerged branches. The audit branch is
`docs/enterprise-discovery`. Unmerged Square and assistant handoff changes are
identified separately. No source data, model weights, secrets, database contents,
cloud resources or running provider accounts were inspected for this audit.

Current repository assertions link to source files or recorded evidence. Proposed
architecture, commercial capabilities, metrics and acceptance gates are labeled
as proposals. Existing milestone documents remain historical project plans and
have not been rewritten.

This packet adds documentation only. No new framework, package, skill or external
code was installed or copied into RestroPilot.
