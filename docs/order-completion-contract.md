# Internal order-completion contract

## Atomic transaction checkpoint — September 30, 2026

Branch: `feature/order-completion`. Milestone #2A — Inventory Intelligence;
project stage Week 5. Implements the approved internal design in
[order-completion-design.md](order-completion-design.md).

**Implemented:** `record_order_completion(session, restaurant_id,
recorded_by_user_id, request)` in `app.services.order_completion`, with SQL in
`app.repositories.order_completion`. This is a trusted internal service, not a
public API or an authentication mechanism.

### Transaction behavior

- Requires a fresh engine-bound PostgreSQL session and owns one READ COMMITTED
  transaction. Rejects pending ORM work, outer transactions, connection-bound
  sessions, autocommit and unsupported isolation. Revalidates strict context IDs
  and the request before writes.
- Requires an active same-restaurant owner or manager. Claims a scoped retry key
  before ingredient locks; the existing partial order-consumption uniqueness also
  prevents a second completion under another key.
- Locks the actor FOR SHARE and the order FOR NO KEY UPDATE. For a new completion,
  loads every order line, locks referenced menu parents in increasing ID order,
  loads their recipes, then locks all ingredient parents followed by their balances
  in deterministic order. Children are not filtered by tenant in ways that hide
  inconsistent scope.
- Uses the current locked order and recipes, exact Decimal requirements and
  reviewed, initialized, reconciled stock. Rejects inactive menus/ingredients,
  unknown stock, inconsistent records and any insufficient ingredient. Validates
  the full balance set before applying deductions.
- Writes one negative movement per ingredient, updates balances and timestamps,
  and marks the order completed with database `clock_timestamp()`. Preserves
  order attribution, order lines and sale prices. Reconciles again and validates
  the result before one commit. Any failure rolls back the whole transaction.

Compatible future order-line writers must lock the Order parent before changing
children; recipe writers must lock the MenuItem parent. These locks do not protect
against arbitrary SQL that ignores the protocol. There is no optimistic check
against an earlier reviewed preview.

### Retry and errors

The version-1 SHA-256 fingerprint binds the kind, restaurant, actor, order and exact
reason, excluding the retry key. A matching retry returns original saved IDs,
timestamps and negative movements after current eligibility, order/history and
ledger checks. It does not recalculate edited recipes or deduct stock again.
Later menu/ingredient inactivation alone does not reject a valid replay.

Changed content under the same key is `idempotency_conflict`; another key for an
already consumed order is `already_consumed`. Legacy completed orders, cancelled
orders, malformed history and ledger discrepancies are rejected without repair.
Current non-order reversal services continue rejecting order consumption.

Database deadlocks, serialization failures and lock timeouts become the safe
`transaction_retry_required` code after rollback. Other DBAPI failures become
`database_error`. No raw database exception is exposed by the service and no
automatic retry runs. A caller can deliberately retry a transient failure using
the same key. Invalid request/context representations raise Pydantic validation
errors; a future HTTP boundary must map these without disclosing internal inputs.

Saved movements are the evidence. The schema does not independently prove that
administrative tampering has not removed movements and repaired balances.

### Verified examples and limits

The synthetic two-bowl/one-rice-side completion deducts 400.0000/200.0000/100.0000
grams from 5000/3000/2000, leaving 4600/2800/1900. Exact depletion to zero is
permitted. Replays remain valid after later stock use makes another deduction
impossible.

The report-compatibility case preserves the fixture's recorded prices (two bowls
at 12.00 and one side at 4.00): one completed order and 28.00 recorded revenue on
the completion's local calendar day. Read-only sales and usage requests cause no
further deduction. Current-recipe usage estimates can later differ from immutable
ledger evidence after recipe edits.

No public completion endpoint, authentication, order cancellation/return workflow,
development database upgrade or stock activation is included. No model, migration,
dependency, frontend, ML or agent files changed. This does not complete Milestone
#2A. The protected local progress tracker and presentations remain untouched.

### Verification

Final isolated database: `restropilot_seed_test_completion_d97b6ea9b31e`.
The existing migrations applied successfully through `0278b1d6bd85`.
Verified all 11 application tables: restaurants, users, menu_items, ingredients,
recipe_items, inventory, orders, order_items, expenses, inventory_operations and
inventory_movements, plus migration metadata in alembic_version.

- Completion PostgreSQL cases: **66 passed in 32.16 seconds**.
- Full backend suite: **2,854 passed, 2 warnings in 175.07 seconds**.
- Coverage includes exact deductions, replay after recipe/eligibility/stock changes,
  key conflicts, foreign-scoped records, unknown/uninitialized/insufficient stock,
  corrupt history, transaction-boundary failures, concurrent completions and other
  stock writers, compatible parent-locked edits, safe lock-timeout rollback/retry,
  hostile Decimal contexts and read-only report compatibility.
- The two existing warnings concern Starlette's httpx TestClient integration and
  the deprecated AnyIO BlockingPortal alias. No dependency was changed.
- The scratch application tables were empty after tests. The runner deleted only
  its own temporary database and confirmed its absence.
- Development remained at `21719c1643d3`, with nine application tables and
  21 application records. Its before/after schema, record and sequence-state
  fingerprint was identical:
  `3c0eb450a4acc0fdb2dedafd4b912e880bd85e6f214ce0e4e46c99b57d240942`.
  Development was not upgraded, seeded, opened for stock writes or otherwise changed.
- An earlier full run exceeded the verifier's five-minute timeout; its scratch
  database was cleaned and development rechecked. A subsequent earlier-code run
  passed 2,849 tests. The final run above includes all five added safe-error tests.
  One final-run launcher attempt omitted the backend import path and exited before
  database work; setting PYTHONPATH corrected that invocation.

Run from backend with a separately authorized, freshly migrated, empty local
scratch database configured privately as RESTROPILOT_TEST_DATABASE_URL:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_order_completion_postgres.py -q
.venv/bin/python -B -m pytest -p no:cacheprovider -q
```

The PostgreSQL fixture requires a local database name beginning
`restropilot_seed_test_`, matching migration/schema and empty application tables.
It must never target development. Without that test URL, PostgreSQL tests skip;
such a run alone is not this integration evidence.

**Next:** owner reviews and commits this verified internal feature, then pushes
the coherent feature branch for PR review. No Git operations were performed by
the assistant.

## Pure-calculation checkpoint — September 29, 2026 (historical)

Implemented `calculate_order_requirements` in
`app.services.order_completion`, following schema commit `9c24c0d`.

The function accepts trusted restaurant context and fully loaded mappings for one
order, all its lines, each referenced menu, and complete recipe/ingredient rows.
It performs no queries or writes and returns an immutable tuple of
`OrderIngredientRequirement`, ordered by ingredient ID. Each requirement contains
ingredient_id, preserved canonical unit, and a positive exact four-place Decimal.

It validates an open order with no completion timestamp, nonempty unique order
lines, strict saved field representations, same-restaurant relationships, complete
menu/recipe coverage, active menus/ingredients, unique recipe IDs/pairs and
consistent repeated ingredient records. Duplicate menu lines are allowed and their
quantities are combined. Duplicate ingredient names do not merge distinct IDs.

Each requirement sums line quantities multiplied by current recipe quantities.
Arithmetic uses a private precision-40 Decimal context with inexact results
rejected; the caller's context is preserved. Per-ingredient totals must remain
below 100000000 to fit a single negative Numeric(12,4) movement. Overflow fails;
requirements are never split to bypass movement uniqueness. The read-only
shortage preview's 100-menu limit is not imposed on saved orders.

The approved two-bowl/one-rice-side example produces 400.0000 grams of rice,
200.0000 grams of chickpeas and 100.0000 grams of tomato. Saved sale prices are
validated and preserved but do not affect ingredient arithmetic.

The calculator accepts mappings rather than ORM instances, so it does not trigger
lazy ORM loads. Callers must supply the intended order and every relevant child;
the function cannot infer an omitted line or a partially omitted recipe. The
future transaction service owns compatible locks and snapshot completeness.

Safe `OrderCompletionError.code` values distinguish invalid loaded data, ineligible
order state, missing/inconsistent/inactive records and quantity overflow without
printing saved values or validation details. No actor eligibility, stock sufficiency,
ledger reconciliation, retry fingerprint, database repository, transaction, endpoint
or completion timestamp assignment is implemented in this slice. Never use the
calculator to reconstruct an already completed operation during replay.

Verification:

- 85 new calculation cases; calculator plus completion schemas: **252 passed**.
- All schema files, completion/shortage/consumption calculation tests and health:
  **1,683 passed**, with two existing dependency warnings.
- Tests verify exact boundaries, whole-calculation failures, no input mutation,
  deterministic ordering, immutable results, no database calls, and unchanged
  ambient Decimal context.
- No PostgreSQL or full database integration suite was run. No application data,
  migration, model, frontend, ML, agent or protected local tracker changed.

From backend:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_order_completion_calculations.py tests/test_order_completion_schemas.py -q
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_*schemas.py tests/test_order_completion_calculations.py tests/test_inventory_shortage_calculations.py tests/test_ingredient_consumption.py tests/test_health.py -q
```

**Next task:** implement the internal atomic completion transaction around these
validated requirements, including scoped retry handling and deterministic locks,
then verify it in an authorized isolated PostgreSQL database. No public endpoint
or development stock activation is included.

## Schema checkpoint — September 29, 2026 (historical)

Branch: `feature/order-completion`, based on `a8a58a6`.  
Approved design: [order-completion-design.md](order-completion-design.md).  
Milestone #2A — Inventory Intelligence; project stage Week 5.

**Implemented:** request/result schemas and database-free validation tests only.
No transaction service, repository, HTTP endpoint, fingerprint function, stock
deduction or order-state change is implemented by this checkpoint.

The recently merged shortage UI and its live verification are separate read-only
consumer work. No frontend, ML or agent files were changed here.

## Request

Import `OrderCompletionRequest` from `app.schemas`.

| Field | Representation |
| --- | --- |
| order_id | Strict integer from 1 through 2147483647; no boolean/string/float coercion. |
| idempotency_key | UUID instance or hyphenated UUID text; uppercase text normalizes. |
| reason | Strict nonblank string, 1–500 characters; exact text preserved. |

Unknown fields are forbidden. Restaurant and actor are separate trusted context,
not request fields. No quantities, plan, prices, stock, status or timestamps may
be supplied. The model is frozen and revalidates existing instances when explicitly
passed through model_validate. Construction/copy helpers can still bypass initial
validation; the future service must always revalidate its input.

## Result

Import `OrderCompletionResult` and `OrderCompletionMovement` from `app.schemas`.

Result fields are restaurant_id, order_id, operation_id, completed_at, created_at
and a nonempty immutable tuple of movements. All IDs use the strict positive Int32
contract. Both timestamps require explicit aware datetimes or aware ISO timestamp
text and normalize to UTC. Numeric epoch values and naive timestamps are rejected.
created_at is the operation timestamp; completed_at is the order completion
timestamp. They are not required to be identical.

Each movement contains:

| Field | Representation |
| --- | --- |
| movement_id | Strict positive Int32 |
| ingredient_id | Strict positive Int32 |
| quantity_delta | Exact Decimal or plain signed decimal text; strictly negative and greater than -100000000, with at most four nonzero decimal places |
| unit | Strict nonblank string, 1–50 characters; exact text preserved |

Decimal values exactly representable at four places may contain redundant trailing
zeros; input text follows the existing adjustment parser's maximum four fractional
digits. Floats, integer quantities, nonfinite values, exponent text, zero and
positive deltas are rejected. JSON uses four-place decimal strings.

Movements must be supplied in increasing ingredient-ID order, with unique ingredient
IDs and unique movement IDs. The schema rejects bad ordering rather than silently
reordering evidence. Nested movement instances are revalidated, including copied
instances that bypassed original validation. Result and movement fields are frozen;
unknown fields such as a purported current balance are forbidden.

No upper movement-count limit was invented for this schema. Practical order-size
limits, if needed, require a separately agreed policy.

## Limits and next implementation slice

These types establish representation, not permission or database truth. They cannot
prove committed completion, ownership, actor eligibility, complete recipes,
sufficient stock, correct timestamps or valid ledger history.

The future internal service must implement all approved eligibility, locking,
idempotency, exact arithmetic, reconciliation and atomic rollback requirements.
Public write routes remain unavailable pending separate authentication and
restaurant-authorization work. Development migration and stock activation are
not part of this checkpoint.

## Verification

- New completion schema tests: **167 passed**.
- All backend schema test files plus the existing health test: **1,499 passed**,
  including the 167 new cases; two existing Starlette/httpx and AnyIO warnings.
- Tests cover required/forbidden fields, strict IDs and UUIDs, reason/unit limits,
  frozen objects, exact Decimal boundaries, aware timestamps, nonempty ordered
  unique movements, JSON round trips and nested validation bypass attempts.
- No PostgreSQL connection was made. No migration or data was changed.
- Full backend/database suite was not rerun for this schema-only slice.

From backend:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_order_completion_schemas.py -q
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_*schemas.py tests/test_health.py -q
```

Next: implement and test the internal completion transaction in small steps on
the same feature branch. Do not expose an endpoint or claim the feature complete
based on schemas alone.
