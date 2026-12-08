# Phase A: architecture and executable data contracts

Base: main 53af5a5. Scope: approved Phase A only. No runtime routes, schema/models,
migrations, provider calls, cloud resources, credentials or frontend code changed.
This is a new commercial workstream; existing project milestones remain intact.

## Read this packet

- [POS architecture and schema proposal](../integrations/pos-architecture.md)
- [Official provider evidence](../integrations/provider-capability-matrix.md)
- [Operational data boundary](../integrations/pos-data-boundary.md)
- [Exact normalized contracts](../integrations/normalized-pos-contracts.md)
- [Sync and idempotency](../integrations/sync-idempotency-contract.md)
- [Operational state machines](operational-state-contracts.md)
- [Frontend state contracts](frontend-state-contracts.md)
- [Units and precision](../inventory/unit-conversion-contract.md)
- [Categories and waste](../inventory/category-waste-contract.md)
- [Collection draft](../privacy/data-collection-policy.md)
- [Access draft](../privacy/pos-data-access-policy.md)
- [Retention draft](../privacy/data-retention-policy.md)
- [Deletion draft](../privacy/data-deletion-policy.md)
- [Privacy policy draft](../privacy/privacy-policy-draft.md)

- [Verification and Astra review](phase-a-review.md)

## Executable scope

`backend/app/contracts/` contains strict shared primitives, normalized POS facts and
capability admission, units/category/waste contracts, operational states and a
cross-order payment allocation budget guard. Every module is pure: no database,
network, server or cloud client. Sanitized simulator fixtures contain no copied
provider bodies or real restaurant/person credentials.

Pure test command, from backend using the existing approved Python environment:

```bash
python -B -m pytest -p no:cacheprovider tests/test_phase_a_pos.py \
  tests/test_phase_a_units.py tests/test_phase_a_operations.py \
  tests/test_phase_a_consistency.py -q -W error
```

Targeted existing checks cover low-stock calculations, waste schema behavior and
Cognito application composition. No PostgreSQL migrations or database tests are run
for this phase. Full existing CI/migration coverage is not claimed as locally rerun.

## Decisions and gates

Preserve current one-restaurant identity authority and inventory ledger. All new
write commands must recheck current link/User facts within their future transaction.
Retain four-decimal stock with explicit HALF_UP conversion evidence. Separate
financial facts from inventory readiness and personal alert state from conditions.
Freeze source ordering mode; use connection generation plus state_version, and
preserve an evaluation watermark even when no low-stock incident exists.

Real providers remain unverified. Square Sandbox field-selected GraphQL is a
candidate for the next adapter exercise; Toast order responses remain blocked by
unresolved upstream exclusions. No provider is enabled by these documents or enums.
A privacy-review object must be a trusted immutable server-side approval, never a
client grant. Retention periods, credential storage/rotation, source projection,
webhook verification and durable job/outbox behavior need later implementation
and explicit acceptance. Product privacy documents are drafts requiring review.

STOP after Phase A verification and review. Do not begin Phase B without the user's
separate approval. A recommended next step is one Square Sandbox query/projection
and simulator adapter under the existing contracts, without production ingestion.
