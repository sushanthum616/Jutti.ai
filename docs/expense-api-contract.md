# Expense read API contract

The backend implements `GET /api/v1/restaurants/{restaurant_id}/expenses`.
This read-only slice returns saved operating expenses using the existing Expense
model. It introduces no writes, financial aggregates, inventory changes, or migrations.

## Response

`200 OK` returns an array of `ExpenseRead` objects ordered by ascending expense
`id`, not by incurred date. An existing restaurant with no expenses returns `[]`.

| Field | JSON representation |
| --- | --- |
| `id` | Positive PostgreSQL integer expense ID. |
| `restaurant_id` | Owning restaurant ID, matching the path. |
| `category` | Stored string, maximum 100 characters. |
| `amount` | Decimal string with exactly two places, from `0.01` through `9999999999.99`, in the restaurant's currency. |
| `incurred_on` | Date-only string, `YYYY-MM-DD`; no timezone conversion. |
| `description` | Stored string, maximum 500 characters. |
| `recorded_by_user_id` | Positive PostgreSQL integer User ID or `null`; the field is always present. |
| `created_at` | ISO 8601 timezone-aware creation timestamp normalized to UTC (`Z`). |

Illustrative response, not a claim about current development data:

```json
[
  {
    "id": 1,
    "restaurant_id": 1,
    "category": "Utilities",
    "amount": "125.50",
    "incurred_on": "2026-01-16",
    "description": "Electricity bill",
    "recorded_by_user_id": null,
    "created_at": "2026-01-15T18:30:00Z"
  }
]
```

Amounts remain Decimal in Python and serialize without floating-point conversion
or rounding. The response schema rejects nonpositive, nonfinite, excessive-precision,
and out-of-range amounts. Category and description preserve stored case and whitespace;
this read does not impose a category vocabulary or a new nonblank constraint.
The incurred date is independent of the creation timestamp and may differ from its
UTC calendar date.

The recorder ID is returned as stored, including records attributed to inactive users.
No user details are returned. This endpoint filters by `Expense.restaurant_id` and
does not join User or enforce restaurant consistency on the optional recorder link.
The existing ordinary foreign key guarantees a referenced user exists, not that
both records belong to the same restaurant. Ownership validation for future writes
is separate work.

## Errors and behavior

- `restaurant_id` must be an integer from `1` through `2147483647`.
- `404`: restaurant does not exist; `{"detail": "Restaurant not found."}`.
- `422`: invalid path ID, rejected before ORM queries; standard FastAPI validation
  error list in `detail`.
- `500`: SQLAlchemy failure during restaurant lookup or expense query;
  `{"detail": "Unable to list expenses."}`. Logs contain only the exception class,
  not connection details or the exception message. Failures are not empty lists.

The repository filters and orders rows, the service verifies restaurant existence
and builds response objects, and the router handles HTTP errors. Sessions close
without committing. Listing does not change expenses, inventory, other application
records, or sequences. Existing CORS configuration applies.

This local development endpoint has no authentication, pagination, date/category
filters, totals, or profit calculations. Restaurant scoping is not authorization.
Concurrent changes between the existence check and list query are possible; a
transaction-wide snapshot is not promised.

## Verification

Database-free response-schema and endpoint checks:

```sh
# From backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_expense_schemas.py tests/test_expenses.py -k "schema or without_database" -v
```

PostgreSQL integration tests require an explicitly authorized, empty, migrated
local temporary database named `restropilot_seed_test_*`, configured privately
through `RESTROPILOT_TEST_DATABASE_URL`. Do not use the development database.
Without that variable, integration tests are skipped. The fixture verifies empty
application tables, uses the real request-session lifecycle with the temporary
engine, and cleans only its own records afterward.

```sh
# With the authorized temporary database configured and migrated, from backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_expenses.py -v
```

Coverage includes restaurant isolation, ID ordering, empty versus missing resources,
nullable and inactive recorders, exact money/date/timestamp serialization, database
defaults, invalid IDs, sanitized query failures and recovery, read-only SQL, absence
of commits, unchanged rows/sequences, and OpenAPI registration. Passing database-free
checks does not establish PostgreSQL integration success; report that run separately.
