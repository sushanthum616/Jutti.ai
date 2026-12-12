# Phase B offline delivery and outstanding Square gate

Base: main 916cafca87737666e9eb79edcde9cf95904c25e9.
Branch: feature/pos-phase-b-square-adapter.

**Status: offline adapter foundation implemented; full Phase B is NOT complete.**
Metadata-only authenticated Square schema inspection is now complete for the
selected 32 types and reveals [revision mapping blockers](phase-b-square-schema-incompatibility.md).
A runnable minimal operational projection and actual response-to-contract mapping
remain outstanding. No Phase C work is started.
No Phase A contract, runtime application, database, migration or cloud resource is
changed. This is the user's explicitly allowed offline fallback, not an invented
production integration or verification of operational Sandbox data or integration.

## Packet

- [Location-only observation increment and latest tests](phase-b-location-observations.md)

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
| Selected Square schema fields/types | Metadata inspected; revision mapping blocked; source behavior NOT VERIFIED |
| Runnable minimal Square query | NOT AUTHORED; revision-contract decision and privacy review required |
| Actual Square response mapper | NOT IMPLEMENTED; revision semantics and actual response evidence required |
| Authenticated Sandbox request | Two owner-run metadata-only diagnostics; NO business-data request |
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

STOP at the documented revision-contract incompatibility. Review and explicitly
approve a bounded resolution before changing Phase A or authoring the operational
query. The owner-run metadata checks do not establish merchant binding, populated
source values or revision guarantees. After that decision, verify required source
semantics and privacy-review the exact minimal selection and private credential
handling before any authenticated business-data request.

A successful fixture test does not prove Square support. The blocked adapter cannot
be enabled by a caller-provided manifest, boolean, token or environment variable.
The next step is the remaining Square portion of Phase B, not Phase C.
