# Restaurant request and response contract

Status: Restaurant create, list, get-by-ID, partial-update, and delete endpoints
are implemented with PostgreSQL persistence. `GET /health` remains unchanged.
This completes the basic Restaurant CRUD surface; authentication, broader domain
APIs, and dashboard integration remain future work toward Milestone #1.

Schemas are exported as `RestaurantCreate`, `RestaurantRead`, and `RestaurantUpdate` from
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

Partial-update and deletion behavior are defined below.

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

## Partial-update endpoint

`PATCH /api/v1/restaurants/{restaurant_id}` accepts `RestaurantUpdate` JSON and
returns `200 OK` with the full saved `RestaurantRead` after committing.

- Supply at least one of `name`, `currency`, or `timezone`. Fields use the same
  validation and whitespace trimming as creation; omitted fields stay unchanged.
- Empty objects, explicit `null`, non-string/invalid values, unknown fields, `id`,
  and `created_at` are rejected with `422`. The original ID and creation timestamp
  are preserved. IDs follow the detail endpoint's `1..2147483647` bounds.
- A missing restaurant returns `404` with `{"detail": "Restaurant not found."}`;
  PATCH never creates one. Repeating the same valid update returns `200`.
- All supplied changes are one transaction. A SQLAlchemy failure rolls back and
  returns `500` with `{"detail": "Unable to update restaurant."}`. Logs contain
  only the exception class; response validation happens before commit.

Example request: `{"name": "Updated Restaurant Name"}`.

A currency edit changes the restaurant's currency label; it does not convert or
rewrite historical monetary amounts. A timezone edit changes the reporting zone,
not stored instants. This endpoint does not yet have authentication/authorization
or version-based conflict detection; concurrent edits to the same field use the
last committed update. These remain local-development limitations.

## Delete endpoint

`DELETE /api/v1/restaurants/{restaurant_id}` permanently removes a restaurant only
when no existing foreign-key references prevent deletion. It returns `204 No
Content` with an empty body after the transaction commits. IDs use the same
`1..2147483647` bounds as detail/update.

- `404 Not Found`: no matching restaurant, including a repeated delete;
  `{"detail": "Restaurant not found."}`.
- `409 Conflict`: PostgreSQL rejects deletion because related records exist;
  `{"detail": "Cannot delete a restaurant with related records."}`. The transaction
  rolls back and both the restaurant and related records are preserved. Inactive
  records still count as references.
- `422 Unprocessable Entity`: invalid path ID, rejected before a database query.
- `500 Internal Server Error`: other SQLAlchemy failures;
  `{"detail": "Unable to delete restaurant."}`. Unrelated integrity errors are not
  misclassified as conflicts. Logs contain only the exception class.

The repository uses a single `DELETE ... RETURNING` statement. Existing database
foreign keys enforce reference protection at deletion time; there is no cascading
cleanup, manual child deletion, soft delete, or migration change. Only PostgreSQL
SQLSTATE `23503` is classified as a related-record conflict, after rollback.

Authentication/authorization remains unimplemented. This local-development route
must gain appropriate access controls before deployment; knowing an ID is not
permission to delete a restaurant.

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
and sanitized query failures. All five Restaurant operations appear in OpenAPI.

Detail endpoint tests cover lookup of the requested record among multiple saved
restaurants, POST-to-detail round trips, unchanged data/read-only SQL, missing IDs
in empty and nonempty databases, invalid ID boundaries, sanitized failures, and
OpenAPI path validation and response codes.

Update tests cover single/multiple-field changes, omitted-field preservation,
unchanged IDs/timestamps and other restaurants, independent-connection persistence,
repeat updates, null/empty/invalid requests, missing records, invalid IDs, rollback
after a flushed update, sanitized failures, and recovery on a subsequent request.

Deletion tests cover a complete create/list/detail/update/delete flow, empty 204
responses, independently verified committed deletion, repeated/missing deletes,
invalid IDs, preservation of unrelated restaurants, real foreign-key conflicts
(users, menu items, ingredients, orders, and expenses), rollback after an executed
delete, sanitized failures, and distinguishing non-FK integrity errors from 409.
