# Internal order-completion contract

## Schema checkpoint — September 29, 2026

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
