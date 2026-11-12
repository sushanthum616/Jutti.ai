# ML: supplied takeaway order data

The project's active ML dataset is the four supplied takeaway order/catalogue
CSVs. The active model is `takeaway-observed-rf-v1`, selected in
[`active-model.json`](active-model.json) and bound to its exact SHA-256 checksum.
The synthetic generators, synthetic training pipelines, old inference interface
and local synthetic model/dataset outputs have been removed. Small invented unit
test fixtures remain for deterministic software tests; they are not project data.

## Environment

Use Python 3.12 and the repository `.venv`:

```sh
source .venv/bin/activate
python -m pip install -r ml/requirements-dev.txt
```

For a fresh environment: `python3.12 -m venv .venv`. In VS Code, select this
`.venv` as the Python interpreter. No PostgreSQL or Docker is needed for this
local ML workflow.

## Current coordination status

The existing offline ML delivery is complete. As of November 12, 2026,
[issue #78](https://github.com/sushanthum616/RestroPilot/issues/78) is closed and
[successor issue #139](https://github.com/sushanthum616/RestroPilot/issues/139)
remains open without a backend response. The document-only approval and merge of
[PR #122](https://github.com/sushanthum616/RestroPilot/pull/122) did not approve a
final HTTP contract, API implementation, data access or artifact transfer. New
dataset inspection, mapping, import, replacement and retraining remain on hold
pending explicit scoped approval.
The commands below document reproducibility; do not rerun the project data stages
as part of routine status checks. Software tests use temporary invented fixtures.
See the [backend handoff acceptance checklist](../docs/ml-takeaway-backend-handoff.md#integration-acceptance-checklist-pending-approval-and-implementation)
for the inputs and verification required after approval.
For a prospective restaurant pilot, see the
[Toast readiness plan](../docs/ml-toast-pilot-readiness.md); restaurant owner
permission, API access and location scope are unconfirmed.

## Prepare and train from the supplied files

Run from the repository root. Use new output directories when rerunning; each
stage refuses to overwrite existing results.

```sh
python -m ml.src.data.clean_takeaway /Users/swagat/Desktop/Datasets \
  --output-dir ml/reports/indian-takeaway-clean-v1
python -m ml.src.data.analyze_takeaway ml/reports/indian-takeaway-clean-v1 \
  --output-dir ml/reports/takeaway-exploration-v1
python -m ml.src.training.train_takeaway ml/reports/indian-takeaway-clean-v1 \
  --output-dir ml/reports/takeaway-experiment-v1
python -m ml.src.active_model \
  ml/reports/takeaway-experiment-v1/takeaway-observed-rf-v1.joblib
```

These stages are already completed in the current local workspace. Source data,
model binaries and reports remain local and gitignored. On a fresh clone, supply
licensed source files and reproduce the model, then activate that local artifact.
The registry fails closed for a missing/changed artifact; there is no synthetic
fallback. Load only trusted locally trained joblib files.

## Predict using the active model

```sh
python -m ml.src.inference ml/reports/takeaway-experiment-v1/demo_history.csv \
  --restaurant-key takeaway_r2 \
  --item-key takeaway_r2:item:1bc816b892e21700 --date 2019-07-30
```

The bundled snapshot replays a historical evaluation day. For another request,
provide the daily recorded-quantity CSV with 28 consecutive records through the
previous day. The source ends in 2019; it cannot support today's forecast.
Plain Papadum is blocked because it has no eligible validation examples.

The Python interface remains `TakeawayExperimentService` in
`ml.src.takeaway_inference`; obtain its model path with `active_model_path()`.
The retired numeric-ID `ForecastService` is not compatible with these source keys.

## View the new dataset results in the app

```sh
python -m ml.src.export_takeaway
cd frontend
npm run dev
```

Open `/forecast` (Takeaway model) in the app. The export binds the cleaned-source
manifest and evaluation to the active artifact, then recomputes historical
predictions from that artifact. It shows measured errors and missing-day coverage,
not a synthetic week-ahead forecast or invented confidence intervals.

The local file `frontend/public/takeaway/summary.json` is gitignored. Missing or
invalid exports show an unavailable state; no sample-data fallback is used.
It is copied into a local frontend build by Vite, so do not publish that build
with derived data until redistribution rights are confirmed. Other inventory,
finance and operations demo views remain separately labeled fixtures; the supplied
CSV files do not provide the fields needed to replace those views truthfully.

## Limits and integration

The model predicts recorded item quantities, not verified completed sales.
Missing days remain unknown. Source restaurant/item keys are not database IDs.
No recipes, stock, currency or timezone are inferred. The active model is the
project's research model, not a production deployment or an inventory instruction.

- [Cleaning and dataset specification](../docs/ml-takeaway-dataset.md)
- [Experiment and results](../docs/ml-takeaway-experiment.md)
- [Backend handoff](../docs/ml-takeaway-backend-handoff.md)
- [Toast pilot readiness](../docs/ml-toast-pilot-readiness.md)
- [Synthetic retirement and migration](../docs/ml-takeaway-migration.md)

## Checks

```sh
python -m pytest ml/tests -q
ruff check ml
ruff format --check ml
```

The separate completed-sales validator and seasonal baseline utilities remain
available for future verified backend exports; they do not generate data or select
an active model. Their contract is not silently imposed on the takeaway CSVs.
