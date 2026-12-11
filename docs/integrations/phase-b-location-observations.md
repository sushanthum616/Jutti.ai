# Phase B: offline location observations

Status: **implemented offline only**. This is the location-only increment from the
[revision proposal](phase-b-revision-amendment-proposal.md), not a Square mapper or
full Phase B completion. The order-aggregate design remains deferred.

## Why this exists

The verified Square location schema has no source update timestamp or version.
A location observation records allowlisted returned values without pretending
they are an independently revisioned source fact. It is not PosFact, and it
cannot pass through the existing source-update-window importer.

## API and boundaries

- [LocationObservation](../../backend/app/contracts/pos_snapshots.py) contains only
  scoped location identity, name, timezone and currency.
- parse_location_observation revalidates dictionaries and model instances,
  including unvalidated copies. Unknown, sensitive and revision fields are rejected.
- location_observation_fingerprint computes a canonical content digest including
  every source-scope dimension. A digest is not a source version or source order.
- [LocationObservationQuery and LocationObservationPreview](../../backend/app/integrations/pos/location_observations.py)
  bind one location, source generation, fixed mode and projection profile.

The offline query requires explicit SIMULATED or OFFLINE_FIXTURE evidence.
Simulator scopes require SIMULATED; real-provider scopes require OFFLINE_FIXTURE.
Neither label means real provider verification. Constructing a query confers no
provider capability, tenant authorization or permission to make a request.

The coordinator API is issue(), accept(handle, observation), cancel(handle).
This is one location per read, so no page list, cursor, source window, timestamp
or checkpoint is invented. Callers must serialize all operations through one
trusted same-process owner; this is not a concurrent/distributed coordinator.

## Handle and acceptance rules

Handles are private Python objects. A coordinator accepts only the exact object
it issued. Copied, reconstructed, other-session and cancelled handles fail;
there is no serialized handle or bearer credential.

Only one read can be active. The total issuance limit is 1,000 per coordinator,
including cancelled reads. There is no handle recycling or automatic generation
reset. A process restart creates a new coordinator without old-read authority.

| Input | Result |
| --- | --- |
| Active issued handle, valid matching content | Accept observation and consume active read |
| Latest accepted handle, identical content | Replay with no count or content change |
| Latest accepted handle replay while newer read is active | Replay leaves the newer active read intact |
| Same accepted handle, different content | Conflict; preserve state |
| Older accepted handle after a newer acceptance | Reject; never restore older content |
| New valid read, unchanged content | Advance observation count, with content_changed false |
| New valid read, changed content | Replace latest accepted observation only |
| Invalid content, wrong scope, unknown/cancelled handle | Reject without changing state |

Content and scope checks complete before acceptance changes state. Failure leaves
the prior observation, counters and active read intact so the valid active read
may be retried. Capacity refusal also preserves existing state and exact replay.

Only the current normalized observation plus bounded handle/status evidence is
retained. Prior observation payloads are not archived. Public reads return
revalidated copies rather than sharing accepted model state with callers.

## What the result does not prove

A later accepted read could contain older cached provider values. The result is
the latest accepted observation, not guaranteed latest source state. It does not
prove source freshness, source change time, incremental history or complete
merchant/location coverage.

Missing or failed reads do not delete locations or remove account access.
Observation counts do not count orders, revenue or stock. No domain service,
database, inventory movement, financial update, account grant, provider client
or credential store is introduced. No app startup wiring or Square activation
was added. Existing SourceRevision and independent-line behavior are unchanged.

## Verification

- New contract tests: 119 passed.
- New coordinator/query behavior tests: 47 passed.
- Existing Phase A/B regression tests: 758 passed unchanged.
- Combined: **924 passed**, warnings treated as errors.
- Targeted existing low-stock, waste-schema and Cognito composition tests:
  **215 passed**, with the two existing dependency deprecation warnings.
- Existing module-isolation checks include the new integration module.
- No provider calls, database tests, migration tests or full database suite were
  performed for this pure offline increment.

Retained unknown fields in model copies and nested model subclasses are rejected
before serialization can silently drop them; these cases have regression coverage.

Tests include exact/conflicting replay, replay during a pending read, older replay
after advancement, cancellations, copied/foreign handles, scope/profile/generation
separation, invalid model revalidation, privacy allowlists, capacity, atomic failure,
private serialization refusal, defensive copies and no-network behavior.

Final Astra result: **GO for the offline location-only increment**, with no
unresolved critical/high findings. Astra independently ran 168 tests (166 new
plus two existing isolation checks), all passing with warnings treated as errors.
The primary ran the combined 924 and targeted 215 tests above. This result does
not activate a real provider or approve aggregate implementation.

## Remaining gate

The [Square schema incompatibility](phase-b-square-schema-incompatibility.md)
still blocks operational mapping. Order-aggregate implementation, provider semantic
clarification, exact business projection/privacy review and authenticated operational
response verification are not completed here. No Phase C work is started.


## Repository context at delivery

Remote main advanced to f5885aa through PR #235 (frontend Phase A state contracts
and UI surfaces; 16 frontend files). Those changes were inspected for interface
compatibility: this increment exposes no HTTP endpoint or frontend state and has
no overlapping file changes. Teammate files were not modified. No history rewrite
or automatic merge was performed. Backend checks ran on the feature branch;
no claim of testing the newly merged frontend runtime is made here.
