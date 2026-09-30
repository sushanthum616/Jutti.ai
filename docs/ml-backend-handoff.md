# ML / backend integration handoff

Prepared: September 29, 2026  
ML owner: Swagat Neupane  
Backend coordination: Sushant Humagain  
Reviewed implementation checkpoint: `019d44d` (PR #44)  
Status: **Proposal for teammate review; dataset and API decisions are pending.**

**September 29 update:** The backend owner approved the separate 2025 synthetic
dataset using restaurant 1 and items 1–2, America/Los_Angeles dates, complete daily
coverage and the specified seeded process. Generation and evaluation are now
recorded in [the aligned dataset delivery](ml-aligned-demo.md). That delivery
supersedes the pending synthetic-dataset choices below; the original proposal is
retained as history. Real-data coverage, forecast API and forecast-to-plan policy
remain pending. Backend owns the future PostgreSQL export; ML adds no DB adapter.

## Purpose and first delivery

Connect the existing offline model to trustworthy restaurant sales history and
then to a backend forecast endpoint. The initial prediction is **next-day units
sold per menu item**, not order counts, revenue, ingredient quantities or a
multi-day forecast made at one origin.

The next ML delivery is an agreed data contract, explicit item mapping, aligned
historical dataset, validation report and reproducible evaluation. This document
does not authorize database changes or establish team agreement by itself.

## Current implementation

- Synthetic generator and daily-sales validator are implemented.
- Previous-week baseline and Random Forest evaluation use chronological splits,
  historical features, MAE and WAPE. Model selection uses validation data.
- Saved-model `ForecastService` loads a trusted artifact and predicts without
  training or writing data.
- The original dataset contains 1,825 synthetic rows: restaurant 1, five fictional
  item IDs and daily dates throughout 2025. These identities are not an approved
  mapping to database records. Preserve this dataset as a development fixture.
- ML tests at the reviewed checkout: **69 passed**. This proves neither real-world
  forecast accuracy nor database/API integration.
- No daily-sales database export, forecast HTTP endpoint or ML CI job is present
  at this checkpoint. The frontend forecast remains a separate demo contract.

## Decisions requested from the backend owner

Record confirmed values and the reviewer/date before implementing dependent work.

| Decision | Proposed approach | Confirmation |
| --- | --- | --- |
| Demo restaurant | Select an explicit restaurant in an agreed demo environment; preserve existing development records. | Pending: ID, name and environment |
| Menu identities | Map each source item to the same actual dish and variant using an explicit mapping. | Pending: IDs, names and variants |
| Timezone | Use the selected restaurant's saved timezone. | Pending: timezone |
| Sales source | Completed orders only; aggregate order-line quantities using local completion dates. | Pending |
| History | Prefer one year of clearly labeled synthetic history aligned with the chosen menu until suitable real data is available. | Pending: dates and dataset approach |
| Coverage | Explicitly establish complete source days and item availability. | Pending: coverage source and rules |
| Zero sales | Add zero only for an offered item on a confirmed complete day with no completed sales. | Pending |
| Unknown history | Preserve as unknown and reject/investigate gaps; do not fabricate zeros. | Pending |
| Business-day exceptions | Confirm closures, late-night business days, refunds and item launch/retirement handling. | Pending; do not infer policies |
| Forecast API | Agree request/response fields, errors, history refresh and model lifecycle. | Pending |
| Forecast-to-plan policy | Keep expected units fractional; separately agree how a forecast becomes a whole-item preparation plan. | Pending; no automatic rounding |

### Item mapping template

Populate this with verified identifiers. Do not replace IDs alone to relabel sales
of one dish as another dish. Synthetic history should be generated for the agreed
menu, and a new model should be trained for that dataset.

| Source dataset item key | Backend restaurant ID | Backend menu-item ID | Dish / variant | Verified by / date |
| --- | --- | --- | --- | --- |
| Pending | Pending | Pending | Pending | Pending |

## Daily-sales contract

One row per restaurant, menu item and restaurant-local calendar date:

| Field | Requirement |
| --- | --- |
| `restaurant_id` | Positive integer, explicitly mapped to the intended restaurant |
| `menu_item_id` | Positive integer, explicitly mapped to the intended menu item |
| `date` | Local calendar date in `YYYY-MM-DD` format |
| `quantity_sold` | Nonnegative integer total of completed-sale units |
| `is_synthetic` | `true` for demonstration data; do not mix real and synthetic observations in one dataset |

Backend export responsibilities:

1. Join orders and order items and verify menu-item ownership. All linked records
   must belong to the selected restaurant.
2. Keep completed orders with valid `completed_at` values. Do not substitute
   `created_at` for a missing completion time.
3. Convert completion timestamps into the restaurant's timezone before grouping.
4. Sum quantities by restaurant/item/local date; do not count order lines as units.
5. Check source completeness and menu availability before constructing zero rows.
6. Record the source environment, extraction time, coverage window, mapping,
   timezone, provenance and any exclusions in a dataset manifest.

Worked aggregation example: two eligible lines for the same item with quantities
3 and 2 on the same local day produce one row with quantity 5. Open/cancelled
orders do not contribute. A missing day's export is not evidence of zero sales.

The validator checks structure and internal gaps, not whether a whole item or
boundary dates were omitted. Compare against the agreed item catalog and coverage
window independently. Stockouts can make observed sales lower than actual demand.

## ML preparation and acceptance

Swagat will:

- Preserve the existing synthetic fixture and save the aligned dataset separately.
- Validate columns, values, uniqueness, coverage, provenance and mapped identities.
- Evaluate the previous-week baseline and Random Forest on identical dates,
  reporting overall and per-item MAE/WAPE without calling WAPE an accuracy score.
- Keep training, validation and test chronological; do not tune on test results.
- Package the trusted artifact with source hash, mapping, dependency/feature
  versions, date cutoffs, evaluation and a known prediction example.
- Coordinate ML CI so regression tests run automatically.

Inference needs **28 consecutive days ending the day before the target**. The
current default training setup needs at least **168 complete days per item**:
28 warm-up days, 28 usable training days, 56 validation days and 56 test days.
One year is the proposed demo target, not a guarantee of good model performance.
Unknown trained item pairs and mismatched real/synthetic provenance are rejected.

## Backend inference handoff

The existing interface is:

```python
service = ForecastService(trusted_model_path, restaurant_id, history)
result = service.forecast_demand(target_date, menu_item_id)
```

The result contains `menu_item_id`, `date`, `predicted_quantity` and
`model_version`. Backend integration must supply restaurant context and expose
synthetic provenance, history origin and relevant model metadata. The HTTP contract
is still to be agreed; this document does not claim an endpoint already exists.

Backend owns database access, scoped request handling, response validation,
typed error mapping and model/history lifecycle. Model paths must be server-owned.
Training must stay outside request handling. The current service copies a history
snapshot: new history requires a new service instance or an explicitly implemented
refresh design. Model artifact loading is for trusted local artifacts only.

Verify API/Python prediction parity and failures for unknown items, wrong scope,
insufficient/gapped/stale history, unsupported dates and incompatible artifacts.
Errors must not become zero predictions or synthetic fallback in live mode.

Frontend coordination must replace the demo's weekly-order/MAPE/interval assumptions
with supported next-day menu-item units and MAE/WAPE. No prediction intervals or
fixed-origin multi-day forecasts are currently implemented.

## Inventory coordination

The shortage preview accepts positive **whole menu-item quantities**. It is a
read-only, undated what-if calculation, not an ML forecast, purchase or stock
deduction. Do not send fractional predictions or silently round them into this API.

Swagat's immediate inventory task is an independent check of the documented recipe
and stock examples. Establish actual recipes, canonical units and stock first.

```text
Required ingredient = sum(planned item units × recipe quantity per item)
Shortage = max(required ingredient − known stock, 0)
```

Unknown stock remains unknown. For the unchanged synthetic examples in the
inventory handoff, the expected values are:

| Scenario | Rice | Chickpeas | Tomato |
| --- | ---: | ---: | ---: |
| January 15 completed-order usage estimate | 400 g | 200 g | 100 g |
| Plan: 40 bowls + 10 rice sides — required | 7,000 g | 4,000 g | 2,000 g |
| Documented saved stock | 5,000 g | 3,000 g | 2,000 g |
| Plan shortage | 2,000 g | 1,000 g | 0 g |

These are documented expectations, **not a new live verification**. If actual
records differ, compute expectations from the actual records and record the
difference. Do not reseed or overwrite development data to force a match.
Consumption estimates use current recipes and are not historical stock movements;
never deduct the estimate from saved inventory again.

## Delivery sequence and completion checklist

1. [ ] Backend and ML confirm restaurant/menu identities, timezone and coverage.
2. [ ] Record the dataset decision, mapping and synthetic provenance.
3. [ ] Independently check recipe/stock examples; distinguish document checks
       from live database evidence.
4. [ ] Build aligned history and verify aggregation, exclusions and missing data.
5. [ ] Produce validation, baseline/model reports and trusted artifact.
6. [ ] Agree the forecast API and fractional forecast-to-plan policy.
7. [ ] Integrate inference and prove parity plus failure behavior.
8. [ ] Coordinate frontend/agent consumers and add ML CI.

Dataset agreement reviewer/date: **Pending**  
Recipe/stock verification evidence: **Pending**  
Forecast API agreement reviewer/date: **Pending**

## References

- [ML daily-sales contract](ml-data-contract.md)
- [Saved-model inference](ml-inference.md)
- [First-model evaluation](ml-first-model.md)
- [Inventory intelligence handoff](inventory-intelligence-handoff.md)
- [Shortage-preview contract](inventory-shortage-api-contract.md)
- [ML setup and commands](../ml/README.md)
