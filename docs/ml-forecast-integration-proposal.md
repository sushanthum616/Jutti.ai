# ML forecast integration: decision and verification handoff

Prepared October 6, 2026 against main `9edd926`.
Status: **Directionally accepted; revised HTTP details await backend-owner approval.
No forecast HTTP endpoint or
API/database integration is implemented by this document.**

October 6 revision addresses [Sushant's four review points in issue #78](https://github.com/sushanthum616/RestroPilot/issues/78#issuecomment-6027438465).
Final contract acceptance, endpoint readiness and milestone sign-off remain distinct.
This documentation does not authorize forecast implementation, AWS resources or
database changes. Milestone #2A and the current low-stock sequence remain unchanged.

The approved [aligned synthetic dataset](ml-aligned-demo.md) and ML CI are merged.
This is the next bounded handoff, not a request to retrain or modify demo records.
Sushant owns the future PostgreSQL export and backend integration; Swagat owns
the model delivery and independent prediction verification.

## Delivery ready for transfer

Local archive: `ml/reports/aligned-demo-2025-delivery.zip`. It is gitignored;
distribution uses a separate GitHub prerelease asset, not a committed binary.
The GitHub coordination issue records the actual delivery link and pending review.
Archive SHA-256: `71dec55e3f7c5d0ed3d17c5713ece6dc65fee429d0cb5ec47b5361e1bdc0fd57`.

The archive contains the separately trained model, 730-row daily-sales CSV,
manifest, checksums, validation and evaluation evidence. Verify `SHA256SUMS`
against the received bundle before loading the trusted model. A checksum alone
does not establish trust in a sender; joblib loading can execute Python code.

- Dataset: `aligned-demo-2025-v1`, January 1–December 31, 2025.
- Restaurant 1: RestroPilot Demo (Synthetic), America/Los_Angeles.
- Item 1: Rice and Chickpea Bowl; item 2: Rice Side.
- CSV SHA-256: `264f8ec364dae295cf1140fc615fd1f06158ca9836d0dd4f4e0190cb25c799e7`.
- Model version: `demand-random-forest-aligned-demo-2025-v1`.
- Model SHA-256: `7fbdeca782c1fddabde88a2014dc8aea541ac80aa9127c39a651f2798c2152ef`.

These IDs are approved only for the identified demo environment. The original
five-item fixture is a different dataset even where numeric IDs overlap.

## Decisions requested from Sushant

Reply with approval or corrections for each row. Neither merging this proposal
nor passing ML tests establishes backend approval or endpoint readiness.

| Decision | Proposed first slice | Approval |
| --- | --- | --- |
| Endpoint | Read-only `GET /api/v1/restaurants/{restaurant_id}/forecasts/demand`, with required `menu_item_id` and `date` query parameters; one item and one next-day date per request. | Pending |
| Scope | Backend resolves permitted restaurant context and verifies item ownership. URL IDs alone do not authorize access. Follow the team's access policy before exposing the endpoint beyond trusted local development. | Pending |
| Result | Preserve the four Python forecast fields and add explicit restaurant, timezone, synthetic provenance, dataset version and history/model cutoffs in a context envelope. | Pending |
| Model selection | Verify actual model and history bytes against trusted, approved hashes and manifest, environment mapping and timezone. No client-supplied model paths or uploads. | Pending final review |
| History lifecycle | Publish the validated service and context together as one generation; each request captures it once. A refreshed snapshot may reuse the explicitly approved compatible model. No request-time training. | Pending final review |
| First demo | Use the approved offline bundle and January 1, 2026 target; label every result synthetic. Do not insert historical records into the development database. | Pending |
| Errors | Use the proposed stable 422/404/503/500 codes and envelope below, based on independent validation and typed exceptions, never exception-message parsing. | Pending final review |
| Preparation plan | Keep predictions fractional. User enters an explicit whole-item plan for shortage preview until a separate conversion policy is agreed. | Pending |

Proposed response shape for item 1 (not an existing API response):

```json
{
  "forecast": {
    "menu_item_id": 1,
    "date": "2026-01-01",
    "predicted_quantity": 28.990977160832923,
    "model_version": "demand-random-forest-aligned-demo-2025-v1"
  },
  "context": {
    "restaurant_id": 1,
    "timezone": "America/Los_Angeles",
    "is_synthetic": true,
    "dataset_version": "aligned-demo-2025-v1",
    "history_start": "2025-01-01",
    "history_end": "2025-12-31",
    "trained_through": "2025-09-10",
    "selected_through": "2025-11-05"
  }
}
```

History bounds describe the supplied snapshot for the requested item. Context
must come from verified configuration/history, not arbitrary request labels.
The Python service currently returns only `forecast`; backend must construct and
validate the context. It raises `ForecastError` without stable machine-readable
subcodes. The proposed handling below does not claim that typed ML subcodes or
HTTP handling already exist.

## Request and access rules

- Both backend IDs must be integers in `1..2147483647`; reject zero, negatives,
  fractions, boolean text and values beyond that bound.
- Require exactly one `menu_item_id` and one `date` query parameter. Inspect the
  original query multidict before scalar extraction. Reject repeated parameters
  even when values agree, and reject every unsupported key, including `days=7`.
- Require an exact, valid `YYYY-MM-DD` calendar date; reject timestamps,
  non-padded dates, surrounding whitespace and impossible dates.
- Establish permitted restaurant context before scoped database lookups or
  exposing forecasting metadata. URL IDs are selectors, not authorization.
  Access denial follows the team's access policy; it must not disclose another
  restaurant's records. Authentication/authorization responses are separate
  from the forecasting errors below.
- Next day is the requested item's validated `history_end + 1` in the
  restaurant's local calendar, not server tomorrow. The approved demo therefore
  serves January 1, 2026 from history ending December 31, 2025.
- Cognito implementation is outside this contract review and is not a prerequisite
  for trusted internal Milestone #2A development. Permitted-context handling is
  required before broader exposure; no public authentication is claimed here.

## Proposed stable error contract

All forecast-endpoint application and request-validation failures use this shape:

```json
{
  "detail": {
    "code": "forecast_unavailable",
    "message": "Forecasting is unavailable for the requested item."
  }
}
```

`code` is the stable consumer key; messages are sanitized display text, not
classification inputs. Do not echo raw exceptions, paths, SQL or supplied
query values. Endpoint-local handling must normalize FastAPI validation failures
to this envelope; do not change other endpoints' existing error contracts.

| HTTP | Stable code | Independently established condition |
| --- | --- | --- |
| 422 | `forecast_invalid_request` | Missing, malformed, repeated or unsupported query fields, invalid date syntax, or out-of-range IDs. |
| 422 | `forecast_unsupported_target` | A valid published generation establishes that the target is not the requested item's next local day, or falls within training/selection dates. |
| 404 | `forecast_restaurant_not_found` | Restaurant is absent from the permitted database scope. |
| 404 | `forecast_menu_item_not_found` | Menu record is absent from that permitted restaurant's database scope. |
| 503 | `forecast_unavailable` | Otherwise valid request cannot be served by the configured capability: no approved generation, missing/incomplete required history, incompatible or unbound artifacts, or an existing database item absent from trained pairs. |
| 500 | `forecast_internal_error` | Unexpected execution, database or response-validation failure. |

Proposed precedence: validate request structure, establish access context, resolve
the restaurant then the menu item in permitted scope, capture a ready generation,
check requested-item capability and then target eligibility. Return one error,
not combined causes. If no trusted generation/item history is available, do not
infer a 422 target error from stale or unverified metadata: return 503. If a valid
historical-demo generation is available, asking it to forecast today's date is
an unsupported target (422), not evidence of a new daily forecast capability.

An existing menu item missing from the model is **503, never 404**. After independent
request/scope/target checks, a remaining typed `ForecastError` maps to the coarse
`forecast_unavailable` category; unexpected exceptions map to 500. Never parse
`ForecastError` messages or treat every `ValueError` as an unavailable model.
Finer ML reason codes require a separately agreed typed error interface first.

## Approved artifact/history binding

The server-owned approval record must bind environment, restaurant/item mapping,
timezone, synthetic provenance, dataset/model versions, runtime compatibility,
trusted manifest and expected hashes for **both** the model and history snapshot.
Expected values come from trusted configuration, not from the same untrusted
files being checked or client-supplied labels.

Before publishing a generation, verify the actual bytes of the model and history
against those approved hashes, validate the manifest and mapping, and check history
coverage and model compatibility. Hash and load the same immutable captured bytes
or protected immutable files; do not validate a path and later load replaced bytes.
Reject failures before the generation can serve any requests. Verify trust and
hashes before deserializing joblib, since deserialization executes Python code.

For each refreshed history snapshot, approve its own bytes/hash and provenance
record and explicitly approve compatibility with the chosen model. Do not compare
new history with the old snapshot's checksum or assume that changing a version
label authorizes a replacement. The model need not change when history changes.

Planned rejection cases include old five-item history with the aligned model,
the old model with aligned history, an old fixture filtered to overlapping IDs,
and altered bytes relabeled with the approved dataset/version/synthetic flags.
Also reject mismatched environment mapping or timezone. These are integration
acceptance cases, not checks already implemented by the existing Python service.

## Consistent refresh generations

Build a new service from the validated snapshot and bind its context, hashes and
requested-item history bounds into one immutable generation. Publish that complete
generation atomically. Each request captures the generation once and uses it for
both inference and response context; it must not reread a mutable global context
after prediction. An in-flight request keeps its captured generation even if a
refresh publishes another one.

On failed refresh, publish no partial replacement. A retained older generation
can serve only targets it is still explicitly approved and eligible to serve;
never relabel it as refreshed or return its predictions for an unsupported date.
An explicitly approved compatible model may be reused with new valid history.
Reject an unapproved or mismatched model, not a model merely because it is older.
No refresh requires retraining as an automatic side effect.

## Data and lifecycle prerequisites

- Completed orders only, sum line quantities, group by restaurant-local
  `completed_at` date; never substitute creation timestamps.
- Real missing days remain unknown unless completeness and item availability are
  established. Synthetic full coverage does not establish real coverage.
- Inference needs at least 28 consecutive item-days ending the day before target.
  Targets must follow both training and model-selection periods.
- The current service checks IDs and synthetic provenance but cannot distinguish
  two synthetic datasets with overlapping IDs. Enforce the manifest/model binding
  at integration time; do not claim this check already exists in ForecastService.
- No live synthetic fallback, fabricated zero prediction, recursive seven-day
  forecast, prediction interval or conversion to order counts is implemented.
- Frontend currently requests `/forecasts?days=7` and shows order forecasts. That
  contract differs from next-day menu-item units and needs a separate consumer change.

## Verified Python reference and pending API acceptance

On October 6, the existing bundle checksums and ZIP integrity passed. Loading the
saved aligned artifact reproduced these historical predictions to absolute
tolerance `1e-12`, with no training or database access:

| Target date | Item | Expected units |
| --- | --- | ---: |
| 2026-01-01 | 1 — Rice and Chickpea Bowl | 28.990977160832923 |
| 2026-01-01 | 2 — Rice Side | 17.634866104310053 |

Unknown item 999 and the stale-history request for October 6, 2026 were rejected
by the saved-model service. These are Python checks, not HTTP integration proof.
All **81 ML tests passed** at the original reference checkpoint. The suite also
covers gaps, insufficient history, provenance,
artifact compatibility and prediction parity.

Once the backend owner implements the agreed interface, Swagat and Sushant will:

1. Verify the environment mapping and exact model/history manifest before testing.
2. Send real HTTP requests for both reference predictions and compare numeric
   results with Python using agreed absolute tolerance `1e-12` on the pinned
   runtime. Check exact IDs, dates, version and provenance/context fields.
3. Exercise ID boundaries, malformed dates, missing/repeated/unknown query keys
   (including repeated identical values and `days=7`), scope denial, missing
   restaurant/menu records, unsupported targets and unavailable capability.
   Distinguish a missing database item (404) from an existing untrained item
   (503). Check stable error envelopes, precedence and sanitized 500 responses;
   never parse exception text or return a zero/demo success fallback.
4. Exercise all artifact/history mixing, tampering, mapping and timezone cases
   listed above. Verify exact captured-byte checks before model loading and
   rejection before publication, even when IDs and version labels match.
5. Pause a request on generation A, publish validated generation B, and complete
   both old and new requests. Each prediction must retain its own generation's
   context and requested-item bounds. Test failed refresh, approved compatible
   model reuse, rejected unapproved model selection, immutable old snapshots
   and absence of request-time training.
6. Verify prediction requests leave database records and artifacts unchanged.
7. Record backend/ML commits, runtime versions, source hashes, request/response
   evidence, expected/actual values and test outcomes. Distinguish mocked HTTP
   tests from a live backend demonstration.

No live API parity result is available yet. The next implementation step depends
on the backend-owner decisions above; the 2025 dataset cannot forecast today.

## References

- [ML/backend responsibilities and daily-sales rules](ml-backend-handoff.md)
- [Saved-model Python interface](ml-inference.md)
- [Approved dataset and evaluation](ml-aligned-demo.md)
- [Shortage-preview contract](inventory-shortage-api-contract.md)
