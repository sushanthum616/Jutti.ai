# Takeaway ML experiment: backend handoff

## Delivery status

The source review, exploration, training-only item selection, chronological split,
baseline/model comparison, duplicate sensitivity and offline inference adapter
are implemented. The original cleaned delivery is preserved. Synthetic ML generators and local
model outputs have now been retired; the takeaway artifact is the active model. No PostgreSQL data or backend endpoint was changed.

The model predicts **recorded order quantities on observed days**. It does not
establish completed sales, full daily demand, current forecasts or ingredient
requirements. This is an offline research handoff, not a production deployment.

## Scope and evidence

Restaurant source namespace: `takeaway_r2`. These keys are not database IDs.

| Item | Source key | Research inference status |
| --- | --- | --- |
| Pilau Rice | `takeaway_r2:item:1bc816b892e21700` | Supported only with eligible history after selection cutoff |
| Naan | `takeaway_r2:item:f697045c1c2d88a7` | Supported only with eligible history after selection cutoff |
| Plain Papadum | `takeaway_r2:item:bc946896778f01f9` | Refused: no eligible validation examples |

Training window: 2017–2018, with 815 eligible labels, ending 2018-12-24 in this
run. Validation: January–March 2019. Test: April–July 2019. The chosen random
forest has 100 trees, depth 6, minimum leaf size 3 and seed 42. No holdout refit.

On 239 of 366 test item-days, model MAE is 4.172 units and WAPE 37.66%, versus
baseline MAE 5.569 and WAPE 50.26%. Full per-item metrics, coverage and limitations
are in `ml-takeaway-experiment.md` and the local evaluation report. Test performance
does not establish the suitability of excluded days or the unvalidated item.

## Offline interface

Use `ml.src.takeaway_inference.TakeawayExperimentService`, loading only a trusted
local artifact. Construct it with a source restaurant key and a daily observed
history DataFrame. Call `forecast(target_date, menu_item_key)`.

The result contains source restaurant/item keys, date, predicted recorded
quantity, method, model version and research context. There is deliberately no
numeric database `menu_item_id`. Context states `production_ready=false`, unknown
timezone, unverified completeness/completed status and the model cutoffs.

The service rejects unknown restaurants/items, incompatible artifacts,
unvalidated items, dates within model selection, stale/future history and gaps
within the previous 28 calendar days. It copies history and never trains, fills
missing sales, writes stock, or queries a database. Recreate it for new history.

### Verified historical replay

The delivery includes a 28-day historical snapshot and a saved example for
Pilau Rice on **2019-07-30**, predicted quantity **5.786962471658667**. This is a
replay of an evaluated historical date, not a forecast for today.

```sh
.venv/bin/python -m ml.src.takeaway_inference \
  ml/reports/takeaway-experiment-v1/demo_history.csv \
  --model ml/reports/takeaway-experiment-v1/takeaway-observed-rf-v1.joblib \
  --restaurant-key takeaway_r2 \
  --item-key takeaway_r2:item:1bc816b892e21700 \
  --date 2019-07-30
```

Using the full source to request 2019-08-04 correctly fails for Pilau Rice and
Naan because the preceding 28 days have gaps. Plain Papadum fails the validation
gate. A current-date request also fails because the source history is stale.
Do not disable these checks to make a dashboard display a forecast.

## Decisions needed before backend integration

| Decision / input | Owner | Current state |
| --- | --- | --- |
| Accept a separately labeled recorded-order research target, or obtain completed-order evidence | Swagat and Sushant | Offline experiment implemented; production meaning not agreed |
| Restaurant/item mapping in an isolated import environment | Sushant, reviewed with Swagat | No mapping supplied; do not reuse synthetic IDs |
| Authoritative availability, closure and export completeness | Backend/data owner | Absent; missing days stay unknown |
| Duplicate-line interpretation | Data owner and Swagat | Primary retains; sensitivity supplied; no source deletion |
| Timezone and timestamp semantics | Data owner | Unknown; no conversion inferred |
| API endpoint, authentication, error format and unavailable-state UI | Sushant | Requires contract agreement; no endpoint claimed |
| Recipes, ingredient units, stock and conversion rules | Backend/data owner | Not supplied by these CSVs; required for inventory forecasts |
| Recent data and retraining evaluation | Swagat with data owner | Required before any present-day forecast |

The former completed-sales `ForecastService` has been removed. The primary
`ml.src.inference` command resolves the active takeaway model. An integration must
not imply that this source model is validated for the existing demo restaurant. The offline envelope above is a
proposal to review, not a substitute for agreement on the backend contract.

## Reproduction and packaging

Use the commands in `ml-takeaway-dataset.md` and `ml-takeaway-experiment.md` with
the project Python environment. Generated reports and model artifacts stay local
under ignored `ml/reports/`. The local delivery ZIP contains exploration tables,
evaluation outputs, a separate model, historical replay, readiness results,
documentation, code/source hashes and file checksums. Do not upload source or
derived data until redistribution rights are established.
