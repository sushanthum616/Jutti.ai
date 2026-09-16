# Saved-model inference

The ML module now exposes a restaurant-scoped `ForecastService` that loads a
trusted local model once, accepts a finalized sales-history snapshot, and predicts
one menu item's next day's sales. It does not train, write records, connect to
PostgreSQL, start a server or expose an HTTP endpoint.

## Python interface

Run from the repository root with the project environment activated:

```python
import pandas as pd

from ml.src.inference import ForecastService

history = pd.read_csv(
    "data/sample/generated/synthetic_daily_sales.csv",
    dtype="string",
    keep_default_na=False,
)
service = ForecastService(
    model_path="ml/models/demand-random-forest-v1.joblib",
    restaurant_id=1,
    history=history,
)
forecast = service.forecast_demand("2026-01-01", menu_item_id=1)
print(forecast.to_dict())
```

The return object follows the team's four-field forecast proposal:

```json
{
  "menu_item_id": 1,
  "date": "2026-01-01",
  "predicted_quantity": 35.64236302644756,
  "model_version": "demand-random-forest-v1"
}
```

This example comes from the existing synthetic demo artifact. It is an unrounded
expected quantity, not actual sales, an inventory instruction or a confidence
interval. Restaurant context is fixed when the service is created. The service
copies the supplied history; updating the caller's DataFrame does not update the
service. Construct a new service for a refreshed snapshot in this first version.

## CLI demonstration

```sh
source .venv/bin/activate
python -m ml.src.inference data/sample/generated/synthetic_daily_sales.csv \
  --restaurant-id 1 --menu-item-id 1 --date 2026-01-01
```

The CLI prints JSON with `forecast` and `context` objects. Context includes
restaurant ID, synthetic provenance, training cutoff and validation-selection
cutoff. It labels forecasts from the demo model explicitly. This CLI envelope
is not a new backend API contract; the Python `ForecastResult` retains the four
fields above. No files are written and no training occurs during inference.

For the current dataset, January 1, 2026 is the next date after history, not the
computer's current date. A live integration must supply data finalized through
the restaurant's yesterday before asking for its next calendar day's forecast.

## Feature consistency and input requirements

Training and inference use the same historical feature formulas. Inference adds
an in-memory target row with a missing label, computes only its features, and
discards the row. No fabricated sale or predicted value is added to source data.

- Require valid daily sales data and at least 28 consecutive observations for
  the requested restaurant/item, ending exactly one day before the target date.
- Reject missing dates, unknown restaurant/item pairs, invalid IDs, target-day
  observations and future observations for the requested item.
- Reject targets within the fitted training or validation-selection periods;
  retrospective predictions there would use parameters chosen with later data.
- Accept only one-day-ahead predictions. No recursive multi-day forecasts or
  cold-start fallback are implemented.
- Require matching synthetic/real provenance between the model and history.
  The current synthetic artifact is therefore for demo history only.
- Require compatible feature names/version, fitted pipeline, metadata and the
  exact scikit-learn version used to save the model.
- Reject non-finite or negative model output; preserve fractional expected units.

Failures raise `ForecastError`, a `ValueError` subclass with an actionable message.
CLI failures return a nonzero status. Load only trusted local joblib artifacts:
loading a serialized Python object can execute code. Compatibility checks happen
after loading and are not a security sandbox for untrusted files.

The present artifact records trained restaurant/item pairs in its validation
per-item metadata. Because training required complete coverage for those series,
the service uses that list to reject unseen combinations even when individual IDs
were seen separately. This is the current artifact format, not a database lookup.

## Validation and remaining integration work

Tests verify feature parity with offline evaluation, saved-prediction parity,
unchanged inputs/artifacts, one load per service, no fit calls, explicit failure
paths, correct provenance, and the CLI response.

Next, agree with the backend owner how the forecast service receives authorized
restaurant context and daily historical data. The backend should own database
access, request/response validation, history refresh and HTTP error mapping. The
agent can then call the approved backend forecast tool. Nothing in this module
grants database access, authenticates callers or makes purchasing decisions.
