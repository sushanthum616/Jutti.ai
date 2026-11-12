# Takeaway ML experiment: backend handoff

## Delivery status

The source review, exploration, training-only item selection, chronological split,
baseline/model comparison, duplicate sensitivity and offline inference adapter
are implemented. The original cleaned delivery is preserved. Synthetic ML generators and local
model outputs have now been retired; the takeaway artifact is the active model. No PostgreSQL data or backend endpoint was changed.

The model predicts **recorded order quantities on observed days**. It does not
establish completed sales, full daily demand, current forecasts or ingredient
requirements. This is an offline research handoff, not a production deployment.

## Coordination checkpoint (updated November 12, 2026)

The existing delivery links and model hashes were supplied in
[issue #78](https://github.com/sushanthum616/RestroPilot/issues/78#issuecomment-6099943128).
Sushant's preceding comment requested a hold on new dataset inspection, mapping,
import, replacement and retraining until explicit approval. Issue #78 is now
closed; [successor issue #139](https://github.com/sushanthum616/RestroPilot/issues/139)
is open without a backend response. The document-only approval and merge of
[PR #122](https://github.com/sushanthum616/RestroPilot/pull/122) did not approve a
final HTTP contract, backend implementation, data access or artifact transfer.
The hold remains in effect. The commands below are reproduction references, not
an instruction to resume that work. The former synthetic bundle and numeric-ID
endpoint proposal are superseded. A prospective restaurant pilot has separate
[Toast readiness gates](ml-toast-pilot-readiness.md), including unconfirmed owner
permission and API access.

Current ML-side completion: cleaning, historical experiment, offline inference,
active-model registry, local frontend export and delivery documentation. Backend
integration and independent API verification are still pending. A fresh software
check on October 10 passed all 69 ML tests, Ruff lint and formatting (26 files).
These tests use small invented temporary fixtures; this was not a new run against
the supplied dataset or a retraining of the project model.
On November 12, the same focused software checks passed: 69 ML tests, Ruff lint,
Ruff formatting for 26 files and `pip check`. No source dataset or model output
was inspected, and forecasting accuracy was not re-evaluated.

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

## Integration acceptance checklist (pending approval and implementation)

Use this checklist after the data-work hold is lifted. It describes future
acceptance evidence; none of these API checks is claimed as completed.

### Inputs needed from the backend owner

- Explicit approval and scope for the next data/integration stage.
- Reviewed source-key to database-ID mapping for the target environment, plus
  target meaning, timezone and missing-day/availability decisions from the table
  above. No mapping can be inferred from matching names or numeric IDs.
- Backend commit, approved test URL, permitted restaurant context and public
  configuration. Do not place credentials in GitHub comments or reports.
- Approved request/response schema and stable error codes. The current Python
  `TakeawayForecastError` is not a typed public HTTP error contract. Do not parse
  its human-readable messages to invent status/code distinctions.
- Authorized artifact-transfer channel and trusted configuration for the model,
  history snapshot and manifest hashes. Data and model binaries are not in Git.
  The registry checks model bytes; it does not establish an HTTP authorization
  policy or verify the bytes of an arbitrary history CSV supplied to inference.

### Checks owned by Swagat after the backend is available

| Check | Evidence required |
| --- | --- |
| Historical success | Compare HTTP and direct Python results for the same approved model bytes, source item and immutable history snapshot. The existing Pilau Rice replay for 2019-07-30 is a candidate reference, not a mapped database request. |
| Numerical parity | Record both unrounded quantities and absolute difference. Agree a tolerance before execution; proposed absolute tolerance is 1e-9 units for an identical runtime/artifact. |
| Context parity | Verify source identity, target date, method, model version, history cutoff and training/selection cutoffs. Preserve research-only, unverified completion/completeness and unknown timezone context. |
| Missing or stale history | A gap in the previous 28 days, history ending before target-minus-one, or future records must yield the agreed unavailable/error response, without zero filling or fallback. |
| Unsupported item | Unknown source keys and Plain Papadum without validation evidence must not return forecasts. Backend scope checks must follow the agreed access contract. |
| Artifact mismatch | Missing, changed or incompatible model/history configuration must fail before serving an approved-generation prediction. Record backend verification separately from existing local registry tests. |
| Request validation | Test invalid dates and unsupported scope/parameters against the newly agreed contract, rather than assuming the retired synthetic endpoint rules apply. |
| Side effects | Backend owner supplies evidence that requests do not train models or alter orders, stock or thresholds. Swagat checks request/result evidence in the approved environment. |

Record execution date, backend and ML commit IDs, runtime versions, artifact and
history hashes, approved identity mapping, exact requests, sanitized responses,
Python reference outputs, pass/fail outcomes and unresolved differences in the
verification report. Do not publish source history, model binaries or credentials
with that report. Service refresh behavior and how requests capture one consistent
model/history generation must also be agreed and tested before refresh is enabled.

Close the integration checklist only after both owners review the evidence.
A historical API parity pass does not establish present-day forecasting accuracy,
completed-sales semantics, inventory planning readiness or milestone acceptance.
