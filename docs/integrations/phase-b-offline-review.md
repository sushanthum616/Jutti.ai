# Offline Phase B verification and review

Historical review of the initial offline foundation. For the subsequent
location-only increment and 924-test regression result, see
[location observations](phase-b-location-observations.md). Later metadata-only schema checks
and the current mapping stop are recorded in the
[schema incompatibility assessment](phase-b-square-schema-incompatibility.md).

Base main: 916cafca87737666e9eb79edcde9cf95904c25e9.
Branch: feature/pos-phase-b-square-adapter.

## Scope and status

Offline fallback foundation only. Full Phase B is NOT complete: the current Square
schema, exact field-selected query and actual response mapping remain unverified.
No authenticated Sandbox request occurred. No credentials, transport, production
provider, database, migration, runtime route, worker or inventory effect was added.
No Phase A contract was changed. Public official documentation was researched;
that does not equal authenticated current-schema verification.

## Verification

- Phase B: 109 tests passed (41 simulator, 30 replay/checkpoint, 36 Square gate/error,
  2 import/runtime isolation).
- Phase A regression: all 649 tests passed unchanged.
- Combined Phase A/B run: 758 passed, warnings treated as errors.
- Targeted existing low-stock, waste-schema and Cognito composition: 215 passed;
  two existing dependency deprecation warnings remain.
- Syntax/import isolation and local documentation-link checks passed.
- No full PostgreSQL suite or migration tests were run for this offline delivery.

## Astra

Final result: GO for the OFFLINE foundation only; no unresolved critical/high findings.
Astra independently ran all 758 Phase A/B tests with warnings treated as errors.
It checked staged page/event acceptance, whole-order snapshot replacement, removed
line evidence, snapshot/cursor/checkpoint fencing and safe errors/no domain effects.

Checkpoint evidence remains private, same-process and trusted. It is not an
API authorization token, authenticated checkpoint or durable production storage.
Square remains unavailable with no caller flag/manifest/token that enables it.

## Outstanding Phase B gates

Confirm the approved least-privilege Sandbox setup and private credential handling.
Inspect current schema/types/nullability, revision and order/line snapshot semantics.
Document and privacy-review the exact minimal selection before an authenticated
request. Then implement actual source mapping and test real approved Sandbox data.
A proven Phase A incompatibility requires an explicit stop/review, not a silent change.

No Phase C plan is activated. Durable connections, secrets, sync, webhooks and
operational persistence require their own later approval.
