# Internal inventory opening contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

This is the first implementation slice on `feature/inventory-opening`:
request validation and deterministic retry fingerprints only.

There is no opening endpoint, transaction service, database reader, reconciliation
implementation or development-data activation in this slice. The stock models and
migration were verified separately; see [stock schema verification](inventory-stock-verification.md).

## Reviewed input for one existing balance

`InventoryOpeningRequest` is an internal request for one ingredient. It requires:

| Field | Meaning |
| --- | --- |
| ingredient_id | Strict positive PostgreSQL integer ID. |
| idempotency_key | Explicit UUID; identifies a retry, not authorization. |
| expected_quantity_on_hand | Reviewed saved quantity, not a replacement stock value. |
| expected_unit | Exact reviewed canonical unit, maximum 50 characters. |
| expected_updated_at | Reviewed timezone-aware balance timestamp; normalized to UTC. |
| reason | Required nonblank audit reason, maximum 500 characters. |

Missing fields and additional fields are rejected. In particular, the payload
cannot supply restaurant identity, actor identity, roles, authorization flags,
replacement balances, movement deltas or a force/create-missing option.

Quantities accept Python Decimal values or plain nonnegative decimal strings.
JSON numeric tokens, Python ints/floats/bools, negative/nonfinite values, overflow
and nonzero precision beyond four decimal places are rejected. Text uses up to
eight integer digits and four fractional digits; exponents and surrounding
whitespace are rejected. Decimal inputs may contain harmless trailing zeros.
The stored quantity range is zero through 99999999.9999. Serialization uses
exact four-place decimal strings without rounding.

Units and reasons remain exactly as supplied after length/nonblank validation.
No implicit unit conversion or trimming occurs. Zero is an explicit reviewed
quantity; absence of stock must never be replaced with zero.

## Retry fingerprint

`opening_request_fingerprint(restaurant_id, recorded_by_user_id, request)`
returns a SHA-256 digest of a versioned canonical payload containing:

- Operation kind: opening.
- Strict restaurant and actor IDs provided separately by the internal caller.
- Ingredient, reviewed quantity, unit, timestamp and reason.

Equivalent Decimal representations and timezone offsets produce the same hash.
Changing a review field, restaurant or actor produces a different hash.
The idempotency key is deliberately excluded: it locates an operation, while the
fingerprint compares that operation's inputs. The future transaction service must
reject an existing key with different content.

Request fields are revalidated before hashing, including objects created with
Pydantic validation-bypass APIs. Hashing performs no database reads or writes.
A valid ID and fingerprint do not authenticate a person or authorize stock changes.

## Required next service behavior

The transaction service must verify trusted execution context and actor eligibility,
then compare the reviewed snapshot with locked same-restaurant records before
writing. The schema cannot verify existence, ownership, authorization or freshness.

Opening must preserve quantity_on_hand and updated_at, record one explicit opening
movement for known stock, and leave unknown stock unknown. Retries must verify
existing operation identity and content rather than write another opening.
A future selected batch must share one transaction so failures cannot partially
activate its balances.

Reconciliation must compare saved balances with valid movement history and report
discrepancies without repairing them. None of this runtime behavior is claimed
complete by the validation tests.

No public stock-write API should be added before trusted identity and
restaurant-scoped authorization are implemented.
