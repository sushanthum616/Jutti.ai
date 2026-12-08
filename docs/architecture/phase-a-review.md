# Phase A verification and Astra review

Date: December 8, 2026. Branch: codex/pos-phase-a-contracts. Base: main 53af5a5.
Scope: architecture and executable contracts only. Phase B is not started.

## Verification

- Four new pure contract suites: 649 passed, with warnings treated as errors.
- Targeted existing low-stock calculations, waste schemas and Cognito application
  composition suites: 215 passed. Two existing FastAPI/Starlette/AnyIO dependency
  deprecation warnings remain; no dependency changes made.
- Contract module import audit: no database, HTTP client, application server or
  cloud-client imports. Syntax and documentation local-link checks passed.
- No database tests or migrations, live provider calls, cloud provisioning or
  application/agent/frontend runtime edits performed. Full historical backend
  PostgreSQL CI results are not represented as newly rerun.

Commands from backend, using the already installed approved Python environment:

```bash
python -B -m pytest -p no:cacheprovider tests/test_phase_a_pos.py \
  tests/test_phase_a_units.py tests/test_phase_a_operations.py \
  tests/test_phase_a_consistency.py -q -W error
python -B -m pytest -p no:cacheprovider tests/test_inventory_low_stock_calculations.py \
  tests/test_inventory_waste_schemas.py tests/test_cognito_app_composition.py -q
```

## Astra final result

GO for Phase A. No unresolved critical/high findings in the final reviewed contracts.
Astra independently ran all four new suites: 649 passed with warnings as errors.
This is approval for the contract foundation, not a commercial/live release.

Corrections implemented and regression-tested:

1. Reject silent changes between source ordering modes.
2. Include modifier and bundle money in currency consistency checks.
3. Check complete cross-order payment allocations against an authoritative budget.
4. Fence stale sync completion using connection state_version as well as generation.
5. Permit unchanged newer VOIDED evidence without reopening financial facts.
6. Freeze contract registries and canonicalize explicitly unordered collections.
7. Return safe errors for UTC normalization overflow.
8. Define modifier quantities/amounts and persistent evaluation-watermark requirements.
9. Explicitly refuse inventory ingestion without its own approved normalized contract.

## Remaining implementation gates

Future phases must prove current grant checks inside real transactions, database
uniqueness/tenant constraints, complete locked allocation snapshots, outbox crash
recovery, source coverage and ordering, secret storage/rotation, webhook signatures,
and actual frontend/mobile handling. Pure trusted snapshots do not prove a lock,
provider truth, authenticated actor, encryption or successful persistence.

Real provider access and upstream data exclusion remain conditional. Square Sandbox
GraphQL is a candidate pending schema/query verification; Toast orders remain blocked
under the strict no-card-field retrieval boundary. Privacy/retention/deletion drafts
require concrete operating choices and legal review before commercial launch.
