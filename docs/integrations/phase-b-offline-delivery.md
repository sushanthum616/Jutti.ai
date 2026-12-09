# Phase B offline delivery and outstanding Square gate

Base: main 916cafca87737666e9eb79edcde9cf95904c25e9.
Branch: feature/pos-phase-b-square-adapter.

**Status: offline adapter foundation implemented; full Phase B is NOT complete.**
Square's current authenticated field-level schema, runnable minimal projection and
actual response-to-contract mapping remain outstanding. No Phase C work is started.
No Phase A contract, runtime application, database, migration or cloud resource is
changed. This is the user's explicitly allowed offline fallback, not an invented
production integration or a claim of real Sandbox verification.

## Packet

- [Adapter architecture and evidence levels](phase-b-adapter-architecture.md)
- [Labelled simulator](phase-b-simulator.md)
- [Atomic replay and checkpoint verification](phase-b-replay-verification.md)
- [Square projection evidence / incompatibility register](phase-b-square-projection.md)
- [Where to check Sandbox setup and schema prerequisites](phase-b-square-prerequisites.md)

- [Verification and Astra result](phase-b-offline-review.md)

## Implemented versus pending

| Deliverable | Status |
| --- | --- |
| Provider-neutral read interface and strict normalized pages | Implemented offline |
| Labelled simulator fixtures and failure/revision scenarios | Implemented offline |
| Atomic in-memory replay/checkpoint verification | Implemented offline; not durable synchronization |
| Square capability/error boundary | Implemented as unavailable/unverified; no live transport |
| GraphQL envelope failure classification | Pure validation only; no raw data or field approval returned |
| Actual Square schema/types/nullability/revision rules | NOT VERIFIED |
| Runnable minimal Square query | NOT AUTHORED until exact schema evidence exists |
| Actual Square response mapper | NOT IMPLEMENTED until the source schema is verified |
| Authenticated Sandbox request | NOT PERFORMED |
| Production access, persistence, synchronization or webhooks | Outside this delivery |

## Tests and commands

From backend using the existing approved Python environment:

```bash
python -B -m pytest -p no:cacheprovider tests/test_phase_b_square_boundary.py \
  tests/test_phase_b_isolation.py tests/test_phase_b_simulator.py \
  tests/test_phase_b_verification.py tests/test_phase_a_pos.py \
  tests/test_phase_a_units.py tests/test_phase_a_operations.py \
  tests/test_phase_a_consistency.py -q -W error
```

Relevant existing low-stock, waste-schema and Cognito composition tests are also
checked. No database migration/test setup or external provider is required.
The verifier counts normalized preview facts, not created orders/revenue/stock.

## Continue Phase B safely

An owner must establish the approved Sandbox account, least-privilege OAuth token
and private handling, then inspect current schema metadata. Verify source facts
needed by Phase A before writing a query. Review the exact field selection and
credential handling before any authenticated request. If schema evidence establishes
a real Phase A incompatibility, stop and document it rather than weakening a model.

A successful fixture test does not prove Square support. The blocked adapter cannot
be enabled by a caller-provided manifest, boolean, token or environment variable.
The next step is the remaining Square portion of Phase B, not Phase C.
