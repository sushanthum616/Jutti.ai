# Inventory threshold update — persistence foundation verification

Verified: October 9, 2026. Milestone **#2A — Inventory Intelligence**, stage **Week 5**.
Branch: `feature/inventory-threshold-update-models`; base: main `041c842`.

## Approved scope and implementation boundary

The backend owner explicitly approved the four policies in the
[update design](inventory-threshold-update-design.md) and the
**schema/model/migration foundation only**, including isolated PostgreSQL testing.
The design's earlier proposed-status header is historical; this approval does
not authorize update execution, public endpoints or development commands.

Implemented:

- Strict update request/result representations and a pure canonical fingerprint
  binding scope, actor, ingredient, expected policy ID/revision, exact desired
  quantity and unit. No executor or internal review-lookup function is added.
- A positive policy revision with baseline/default `1`, preserving policy IDs,
  quantities and units.
- Update-only expected policy ID/revision fields in the existing shared command
  registry; initial commands keep them null. Missing-target intent can be recorded;
  no foreign key makes the expected policy ID a required existing target.
- Versioned successful audit evidence and checked previous/new revision snapshots.
  Existing events gain legacy `evidence_version=1` through additive DDL, without
  rewriting original fields, timestamps or fingerprints. New rows default to
  version `2`; new legacy-looking INSERTs are rejected.
- Existing initial-service compatibility: original request/result shape and
  fingerprint preserved; legacy/new initial evidence replays before current
  policy checks. New creations record `NULL → 1`; same-value initial success
  snapshots current revision on both sides without incrementing. Valid update-kind
  keys conflict safely; malformed evidence remains an integrity error.

No threshold-update service, comparison-and-swap execution, update retry executor,
stock mutation, public writer, Cognito/AWS setup, frontend/ML/agent change or
milestone completion is claimed.

## Additive migration and storage guarantees

New revision:
`54e79c2ab610_add_threshold_update_foundation.py`
Parent: `9eaf31c8d742`.

Application table count remains **17**; `alembic_version` is additional metadata.
No new table, seed, actual policy update or old migration edit is introduced by
this migration.

Version 2 evidence requires:

| Outcome | Required snapshot |
| --- | --- |
| Initial `created` | No previous quantity/unit/revision; new revision `1` |
| `unchanged` | Equal quantities, exact same unit, positive equal revisions |
| Update `updated` | Changed quantity, exact same unit, positive previous revision and one increment |

Legacy version 1 retains the original initial-event shapes and null revisions.
Checks explicitly guard nullable values. Increment comparison uses wider integer
arithmetic so an exhausted revision fails a controlled constraint rather than
overflowing that comparison. SQL Numeric storage is not an input validator;
future writers must continue using the strict exact quantity parser.

The new INSERT guard verifies scoped parents and command kind/outcome, requested
quantity/unit, and update expected policy/revision bindings. Missing scoped
parents raise sanitized named `23503` errors immediately. It does not assume a
later FK check has validated the same evidence snapshot. New fabricated legacy
evidence raises named `23514`; existing scope FKs and one-event/key uniqueness
remain. Existing UPDATE/DELETE immutability triggers remain enabled.

These guards protect stored evidence shape and binding. They do not implement
future actor authorization, stale-review rejection, policy mutation or atomic
update/audit behavior. Privileged SQL/TRUNCATE bypasses are not a supported
operational writer or a guarantee added by this work.

## Safe downgrade boundary

Before any removal, downgrade takes exclusive locks on commands, events and
policies. It refuses with sanitized `55000` if any of:

- an update command exists, even without successful evidence;
- a version 2 event exists, including a new initial-service event;
- a policy revision differs from baseline `1`.

This intentionally prevents losing new intent, audit snapshots or current
revision state. Only empty/legacy baseline removal is allowed. Existing rows and
their original fields remain intact; no history deletion is used to force a
downgrade. Owned scratch tests cover permitted legacy round trips and refusal
with exact state preservation, including concurrent admitted intent.

## Verification and review

| Run | Result |
| --- | --- |
| Database-free foundation and historical compatibility selection | **222 passed**, no failures/skips; 1.70 s |
| Corrected targeted persistence/threshold/low-stock/parity selection | **449 passed**, zero failures/errors/skips; 31.47 s |
| Full backend suite after final source corrections | **4,560 passed**, zero failures/errors/skips; 174.50 s |

The targeted and full runs reported two existing Starlette/httpx and AnyIO
deprecation warnings. No dependencies were changed.

The first targeted run found a test-data builder error before its intended guard
assertion. It was corrected without weakening the assertion. Astra then found
an INSERT-guard integrity issue: early returns relied on later FK visibility.
Both branches now reject unvalidated parents. Tests independently reject an
otherwise valid fresh legacy shape and verify rejection before an uncommitted
parent is committed. Those tests do not reproduce the separate lookup-to-FK
visibility change; source review and the fail-closed structure address it.

Astra reviewed the substantial plan and source, required the fail-closed guard
and independent legacy-INSERT coverage, then confirmed no remaining source
blockers. Final source/documentation review found no blockers after scope wording
clarifications; execution and preservation evidence was supplied by the primary
agent. Astra did not independently run tests or inspect database state.

Historical migration tests retain frozen original DDL checks; current-head and
metadata parity assertions now include the additive revision. Existing 4,424-test
evidence belongs to the preceding checkpoint and is not added to these totals.

## Isolation and development preservation

Owned database: `restropilot_seed_test_7c2de88ab948427c`.

The private runner recorded development table counts, exact row hashes, schema,
revision and sequence states read-only before setup. It verified the intended
local PostgreSQL server identity; only the owned scratch database was created
and migrated. Opt-in fixtures verify loopback peer, no routing overrides, exact
head, table parity and empty application tables before synthetic writes.

Populated legacy tests apply the foundation to real old-schema fixture records
and verify unchanged original values, sequences and replay. Future-update records
and policy states in tests are explicitly synthetic SQL fixtures, not an update
execution capability. The corrected unpublished guard was reapplied only after
verifying the same owned scratch database was empty; no second database was created.

After the full run, the owned temporary database was successfully deleted.
Development remains at **`9eaf31c8d742`**, with **24 application records**.
All per-table counts and exact row hashes, schema fingerprint, migration revision
and public-sequence states match the baseline. No development seed, threshold
command, migration, downgrade or stock change was performed.

Reports and sanitized state fingerprints remain private outside Git. No database
URL, credentials, raw development-row dump or backup is committed. PostgreSQL
integration tests were executed, not counted from unset-variable skips.

## Remaining work and next task

The initial configuration service now requires the compatible schema in its
runtime; **this task did not upgrade development**, which remains at its recorded
previous head. Any local upgrade needs its own authorized migration safety plan.
Read contracts and public rollout gates remain unchanged.

The future internal update executor under the approved policies still needs
scoped review lookup,
current actor/activity/unit checks, expected-revision comparison under locks,
atomic policy/event execution, original-result retries after later changes,
stale-command recovery, rollback and competing-command tests. Schema acceptance
alone does not prove those future behaviors.

**Single next task:** review this persistence-foundation PR and its PostgreSQL CI
before seeking approval for the internal update-execution slice.
Deferred consumer work remains deferred; Milestone #2A remains open.

## Source references

- [Additive revision](../backend/alembic/versions/54e79c2ab610_add_threshold_update_foundation.py).
- [Update representations](../backend/app/schemas/inventory_threshold_update.py).
- [Initial compatibility and pure fingerprint](../backend/app/services/inventory_threshold_configuration.py).
- [Guarded PostgreSQL verification](../backend/tests/test_inventory_threshold_update_postgres.py).
- [Representation tests](../backend/tests/test_inventory_threshold_update_schemas.py).
- [Initial compatibility tests](../backend/tests/test_inventory_threshold_update_compatibility.py).
- [Metadata tests](../backend/tests/test_inventory_threshold_update_models.py).
- [Offline migration/parity tests](../backend/tests/test_inventory_threshold_update_migration.py).
