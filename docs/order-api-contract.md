# Order response contract

## Current implementation

`OrderRead` is implemented and exported from `app.schemas`. This stage defines
and tests a response schema only. There is no Order HTTP endpoint yet.
The next planned backend slice is a restaurant-scoped read-only order list.

| Field | JSON representation |
| --- | --- |
| `id` | Integer from `1` through `2147483647`. |
| `restaurant_id` | Integer from `1` through `2147483647`; owning restaurant. |
| `status` | Exactly `open`, `completed`, or `cancelled`. |
| `created_at` | Required timezone-aware timestamp, normalized to UTC (`Z`). |
| `completed_at` | Timezone-aware timestamp normalized to UTC (`Z`), or `null`. |
| `recorded_by_user_id` | Integer from `1` through `2147483647`, or `null`. |

All six fields must be present, including nullable fields. The schema reads ORM
attributes without changing the model. It rejects invalid statuses, naive timestamps,
out-of-range/coerced identifiers, and extra dictionary fields. Timestamp normalization
preserves the instant and fractional seconds.

Illustrative serialized response, not current database data:

```json
{
  "id": 1,
  "restaurant_id": 1,
  "status": "open",
  "created_at": "2026-01-15T18:30:00Z",
  "completed_at": null,
  "recorded_by_user_id": null
}
```

This is a saved-record read contract, not an order creation or update request.
It does not invent completion times or enforce new status/timestamp lifecycle rules.
The current model has no constraint tying completion time to status or ordering
completion after creation. Recorder restaurant consistency, lifecycle validation,
and creating an order together with its initial items remain separate service work.

## Frontend coordination

The existing frontend orders demo proposes `/api/v1/orders` and a different shape:
string IDs, `placed_at`, capitalized statuses including `Preparing`, `channel`, item
names/quantities, and a calculated `total`. Its handoff explicitly labels those
fields as a proposal, not an approved backend contract.

This schema preserves the approved database model: integer IDs, `created_at`, and
lowercase statuses. It does not add a sales channel, embed OrderItems, or calculate
subtotals. Do not connect the existing demo validator directly to this schema.
A future live orders adapter must agree the scoped route and response with backend;
a richer summary needs a separately agreed contract and server-side calculations.
No frontend or agent code is changed by this schema step. The synthetic agent sales
tool is not integrated with this response and cannot obtain totals from these fields.

## Verification

From `backend/`, with the existing environment and no database required:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_order_schemas.py -v
```

Tests cover ORM reads without mutation, identifier limits, valid/invalid statuses,
UTC normalization across calendar days, fractional seconds, nullable fields,
required fields, rejection of demo-only fields, JSON round trips, and schema types.
These checks do not claim HTTP or PostgreSQL integration verification.
