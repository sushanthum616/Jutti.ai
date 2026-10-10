# Active takeaway inference

The primary CLI now uses the checksum-bound model in `ml/active-model.json`.
Synthetic model fallback and the former numeric-ID `ForecastService` were removed.

```sh
.venv/bin/python -m ml.src.inference \
  ml/reports/takeaway-experiment-v1/demo_history.csv \
  --restaurant-key takeaway_r2 \
  --item-key takeaway_r2:item:1bc816b892e21700 --date 2019-07-30
```

This is a historical replay. For Python integration, use
`TakeawayExperimentService(active_model_path(), restaurant_key, history)` from
`ml.src.takeaway_inference` and `ml.src.active_model`, then call
`forecast(target_date, menu_item_key)`.

Outputs carry source identities and explicit research context. Dates must follow
model selection and be the day after history ends, with all previous 28 calendar
days recorded. Unknown identities, incompatible models, unvalidated items and
missing history produce errors; they never produce zero or synthetic predictions.

See [the current handoff](ml-takeaway-backend-handoff.md) for the output envelope,
limitations and backend decisions. Database/API integration is not implied by
activating a local model.
