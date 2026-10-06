# ML forecast integration: decision and verification handoff

Prepared October 6, 2026 against main `9edd926`.
Status: **Proposal awaiting backend-owner review. No forecast HTTP endpoint or
API/database integration is implemented by this document.**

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
| Model selection | Server-owned registry/configuration binds the approved environment, mapping, manifest, model version and verified artifact hash. No client-supplied model paths or uploads. | Pending |
| History lifecycle | Use a validated, finalized daily-sales snapshot. Replace the service instance when the snapshot changes; never train in an HTTP request. | Pending |
| First demo | Use the approved offline bundle and January 1, 2026 target; label every result synthetic. Do not insert historical records into the development database. | Pending |
| Errors | Agree stable public error codes and HTTP statuses for invalid requests, missing items, unavailable history/model and unexpected failures. Do not expose raw exception text. | Pending |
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
subcodes. Agree how to classify failures without fragile message-string matching.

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
All **81 ML tests passed** at this checkpoint. The suite also covers gaps, insufficient history, provenance,
artifact compatibility and prediction parity.

Once the backend owner implements the agreed interface, Swagat and Sushant will:

1. Verify the environment mapping and exact model/history manifest before testing.
2. Send real HTTP requests for both reference predictions and compare numeric
   results with Python using agreed absolute tolerance `1e-12` on the pinned
   runtime. Check exact IDs, dates, version and provenance/context fields.
3. Exercise malformed IDs/dates, wrong restaurant scope, unknown items,
   insufficient/gapped/stale history, unsupported targets and incompatible
   artifacts. Verify agreed public errors and no zero/demo success fallback.
4. Verify snapshot replacement changes the available history without mutating
   the previous snapshot, selecting the old model, or training in request handling.
5. Verify prediction requests leave database records and artifacts unchanged.
6. Record backend/ML commits, runtime versions, source hashes, request/response
   evidence, expected/actual values and test outcomes. Distinguish mocked HTTP
   tests from a live backend demonstration.

No live API parity result is available yet. The next implementation step depends
on the backend-owner decisions above; the 2025 dataset cannot forecast today.

## References

- [ML/backend responsibilities and daily-sales rules](ml-backend-handoff.md)
- [Saved-model Python interface](ml-inference.md)
- [Approved dataset and evaluation](ml-aligned-demo.md)
- [Shortage-preview contract](inventory-shortage-api-contract.md)
