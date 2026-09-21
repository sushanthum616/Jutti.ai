# Restaurant request and response contract

Status: Restaurant create, list, and get-by-ID endpoints are implemented with
PostgreSQL persistence. `GET /health` remains unchanged. These are the first
Restaurant write/read endpoints toward Milestone #1; update/delete and dashboard
integration remain future work.

Schemas are exported as `RestaurantCreate` and `RestaurantRead` from
[app.schemas](../backend/app/schemas/__init__.py). They correspond to the existing
[Restaurant model](../backend/app/models/restaurant.py) and
[database schema](database-schema.md); no database constraints or migrations changed.

## Create request: RestaurantCreate

All three fields are required strings. Surrounding whitespace is removed before
validation. Nulls, non-string values, and unknown fields are rejected, including
client-supplied `id` or `created_at`.

| Field | Validation |
| --- | --- |
| `name` | Nonblank after trimming; at most 150 characters. Unicode names are supported. |
| `currency` | Exactly three uppercase ASCII letters, such as `USD`. Lowercase is rejected. This checks format only, not membership in an ISO currency registry or supported-currency list. |
| `timezone` | Nonblank after trimming; at most 64 characters; recognized by Python `zoneinfo` using the runtime timezone database. Examples: `UTC`, `America/Los_Angeles`, `Asia/Kathmandu`. |

```json
{
  "name": "RestroPilot Demo",
  "currency": "USD",
  "timezone": "America/Los_Angeles"
}
```

These are API input rules, stronger than the database's string-length/nullability
checks. They do not change what direct SQL can store. The runtime must have timezone
data available; it is present in the existing WSL environment. No dependency was
installed for these schemas.

## Read response: RestaurantRead

The response extends the validated Restaurant fields with required `id` (integer)
and `created_at` (timezone-aware datetime). `from_attributes=True` supports reading
SQLAlchemy object attributes without putting database access into the schema.
The caller must supply a persisted/refreshed record with its generated fields set.

`created_at` is normalized to UTC and serialized as an ISO 8601 timestamp. Naive
or null timestamps are rejected; the original ORM object is not modified.

```json
{
  "id": 7,
  "name": "RestroPilot Demo",
  "currency": "USD",
  "timezone": "America/Los_Angeles",
  "created_at": "2026-01-15T18:30:00Z"
}
```

## Create endpoint

`POST /api/v1/restaurants` accepts `RestaurantCreate` JSON and returns
`201 Created` with `RestaurantRead` only after the transaction commits. PostgreSQL
generates the identifier and timestamp. The repository inserts and flushes the row;
the service validates the response inside a transaction and commits it; the router
handles HTTP behavior. A request-scoped session is closed after use.

- `422 Unprocessable Entity`: invalid request; no row is inserted.
- `500 Internal Server Error`: a SQLAlchemy failure; response body is
  `{"detail": "Unable to create restaurant."}`. The transaction rolls back, and
  logs contain only the exception class rather than SQL, parameters or credentials.
- There is no name uniqueness rule, singleton enforcement, or idempotency key;
  repeated valid POSTs can create separate restaurants, consistent with the model.
- Authentication/authorization is not implemented yet. This is a local development
  endpoint, not a completed production access-control boundary.

Database settings are loaded when a database-backed request needs a session, so
importing the app and exercising `/health` do not require a PostgreSQL connection.
Running the create endpoint requires the configured PostgreSQL service and the
existing migration `21719c1643d3` applied. No automatic table creation occurs.

Update/delete are not implemented. Update schemas will be added when
that endpoint is scoped; nullable update fields must not silently clear required
columns.

## List endpoint

`GET /api/v1/restaurants` returns `200 OK` with a JSON array of `RestaurantRead`
objects ordered by ascending `id`. An empty database returns `[]`. It reads the
current saved records without inserting, updating, deleting, or committing data.
The request-scoped session closes the read transaction when the request finishes.

A SQLAlchemy query failure returns `500 Internal Server Error` with
`{"detail": "Unable to list restaurants."}`; it is not disguised as an empty list.
Logs contain only the exception class. Timestamps use the same UTC response
contract as creation.

The initial MVP list has no pagination, filtering, or authentication/tenant
restriction; it returns all restaurants. Access control and bounded pagination
must be separately scoped before broader deployment.

## Detail endpoint

`GET /api/v1/restaurants/{restaurant_id}` returns `200 OK` with one
`RestaurantRead` object for the requested primary key, including its UTC timestamp.
It performs a read only; it does not create records or commit changes.

- `restaurant_id` must be an integer from `1` through `2147483647`, matching the
  positive range of the database's generated PostgreSQL `INTEGER` IDs.
- `404 Not Found`: no matching record; body is `{"detail": "Restaurant not found."}`.
- `422 Unprocessable Entity`: invalid path ID (noninteger, nonpositive, or outside
  the supported range); rejected before a database query.
- `500 Internal Server Error`: SQLAlchemy failure; body is
  `{"detail": "Unable to retrieve restaurant."}`. Logs contain only the exception
  class, and database failures are not reported as missing records.

The existing local-development authentication/authorization limitation applies to
this route too. A known ID is not an authorization check.

## Verification

From `backend/`, these checks require no PostgreSQL connection:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_restaurant_schemas.py tests/test_health.py -v
```

Tests cover valid input, trimming, length boundaries, invalid/missing values,
unknown/server-managed fields, timezone validation, ORM attribute loading, UTC JSON
serialization and generated JSON Schema. ORM objects are instantiated in memory;
these are not persistence or endpoint integration tests.


PostgreSQL integration tests are in `backend/tests/test_restaurants.py`. Set
`RESTROPILOT_TEST_DATABASE_URL` privately to an **empty, migrated, disposable local**
PostgreSQL database named `restropilot_seed_test_*`. Never point it at development
or production data. These tests use real commits and remove their Restaurant test
records afterward. Without the variable they are explicitly skipped. The existing
seed tests use the same isolated database convention.

```sh
# With the isolated database configured and migrated:
.venv/bin/python -B -m pytest -p no:cacheprovider tests -v
```

Endpoint coverage includes an independent connection confirming persistence,
server-generated fields, UTC responses, invalid requests with no insert, sanitized
write failures, rollback after a flushed insert, and successful requests after a
failure. OpenAPI registration is also checked without connecting to PostgreSQL.

List endpoint checks cover empty results, POST-to-GET round trips, deterministic
ID ordering, exact response fields, UTC timestamps, read-only SQL, unchanged rows,
and sanitized query failures. All three Restaurant operations appear in OpenAPI.

Detail endpoint tests cover lookup of the requested record among multiple saved
restaurants, POST-to-detail round trips, unchanged data/read-only SQL, missing IDs
in empty and nonempty databases, invalid ID boundaries, sanitized failures, and
OpenAPI path validation and response codes.
