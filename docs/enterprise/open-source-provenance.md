# Open-source and external-asset provenance

This is a discovery inventory and license screen. No external implementation,
template, skill or new dependency was adopted during the audit. Existing installed
packages and source assets still require release-specific review. Licensing
interpretation and customer terms need qualified review where obligations are
uncertain.

## Evidence levels

- Direct Python requirements provide exact intended versions; installed backend
  distribution metadata provides another observed version/license signal.
- The frontend lockfile records 352 package entries with versions, resolved source,
  integrity and license metadata. These are declarations to verify against
  distributed artifacts, rather than a legal clearance.
- The [GitHub catalog](github-research-catalog.md) records 40 candidate repository
  revisions and license/maintenance observations. Upstream HEAD was read during
  the session; candidate SHA links identify a revalidation point before reuse.
- [Dependency inventory](dependency-provenance.md) records the exact locked frontend
  entries and Python direct declarations plus a partial installed backend dependency
  inventory. Packages absent from that environment are explicitly unresolved.

No full transitive inventory for separate ML/agent environments, model weights,
dataset rights, third-party image assets or hosted-service agreements is
established by the package inventory.

## Existing license concerns requiring decisions

| Item | Observed state | Required disposition |
| --- | --- | --- |
| psycopg 3.3.5 and binary distribution | Installed backend metadata reports LGPL-3.0-only | Existing dependency needs distribution/linking and bundled-library obligation review; do not label the stack uniformly permissive |
| Frontend font packages | Exact license fields captured in lockfile inventory | Preserve package/font notices and review font-specific licensing |
| Core backend libraries | FastAPI/SQLAlchemy/Alembic/PyJWT metadata MIT, HTTPX BSD-3-Clause | Verify all transitive and binary notices in the release SBOM |
| ML/agent packages and model weights | Direct pins present, full separate environments not inventoried | Record exact artifact origin, hashes, weight terms and dependency closure |
| Dataset and derived artifacts | Source permissions and redistribution unresolved | Permission/purpose/retention approval before transfer, training or customer deployment |
| Team code/assets | Four-person collaborative repository | Confirm contribution ownership and any course/institution/company assignment obligations |

[Backend pins](../../backend/requirements.txt) ·
[Frontend lock](../../frontend/package-lock.json) ·
[Agent pins](../../agents/requirements.txt) ·
[ML pins](../../ml/requirements.txt)

## Candidate exclusions and cautions

Unleash metadata reports AGPL-3.0 and Dramatiq LGPL-3.0. They require explicit
license review before any adoption. Langfuse divides MIT portions and enterprise
directories under other terms. React-admin and Refine core licenses do not
automatically grant commercial enterprise add-ons. OpenAI and Anthropic skill
catalogs contain per-item licenses. Public source access is insufficient evidence
of a right to copy.
[Unleash](https://github.com/Unleash/unleash) ·
[Dramatiq](https://github.com/Bogdanp/dramatiq) ·
[Langfuse license](https://github.com/langfuse/langfuse/blob/main/LICENSE)

AWS Copilot CLI is archived and past its stated end of support. The old
openai/skills catalog is deprecated. Reject them for new adoption and inspect the
current supported alternatives before planning any change.
[Copilot](https://github.com/aws/copilot-cli) ·
[Skills catalog notice](https://github.com/openai/skills)

## Proposed adoption record

Before any new external code, asset or package is shipped, record component,
upstream URL, version/full SHA, download/build digest, package/subcomponent
license, copyright/notices, dependency closure, security advisory scan/date,
maintenance/release evidence, product purpose, owner and decision.

Verify source and image provenance, model-weight license, dataset permissions,
documentation attribution and hosted API terms separately. Preserve notices.
A permissive root license cannot override another component's terms.

Resolve optional extras and all binary/system dependencies when generating an
SBOM for each actual distributed frontend/API/model artifact and
review the image OS packages too. Rebuild dependencies reproducibly and scan
the pinned artifact versions. No vulnerability scanner was installed or run
during this audit, so absence of known CVEs is not claimed.
[OSV scanner documentation](https://google.github.io/osv-scanner/) ·
[GitHub dependency security](https://docs.github.com/en/code-security/supply-chain-security)
