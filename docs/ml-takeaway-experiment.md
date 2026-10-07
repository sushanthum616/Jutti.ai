# Takeaway observed-order experiment

This is a separate historical experiment on recorded order quantities. The
supplied files do not establish order completion, zero-sale days, availability,
timezone or currency. They cannot replace the existing completed-sales contract
or synthetic demo identities by relabeling columns.

## Frozen design before holdout evaluation

- Training labels: 2017-01-01 through 2018-12-31. Earlier records may supply lags.
- Validation: 2019-01-01 through 2019-03-31.
- Test: 2019-04-01 through 2019-07-31. August is a partial source month.
- Item selection uses 2018 only: at least 330 recorded days and 60 examples with
  all preceding 28 calendar days recorded. Rank by recorded days, then units,
  then source key. Compare each restaurant's top three eligible items by summed
  recorded days, with restaurant-key tie breaking; choose the strongest group.
- Target: daily recorded item quantity. Preserve duplicate candidates in the
  primary experiment. Keep missing item-days unknown, including missing labels.
- Require all previous 28 calendar days for every forecast. Features are item
  identity, weekday, month, lags 1/7/14/28 and historical means over 7/28 days.
- Baseline: same item's quantity exactly seven calendar days earlier.
- Model: random forest, 100 trees, seed 42, one worker. Try depth 6/leaf 3 and
  depth 12/leaf 7; choose lowest validation MAE, with first configuration winning
  ties. Do not refit on holdouts. Select baseline if it wins or ties validation.
- Score both methods on identical observed item-days with eligible history.
  Report overall/per-item MAE and WAPE and all excluded-day counts. A model can
  predict an unknown-label day if history is sufficient, but it cannot be scored.
- Use rolling one-day evaluation: earlier observed holdout quantities can supply
  later lags. This assumes the historical records were available by each next day;
  the files do not verify ingestion latency. It is not a fixed-origin forecast.
- Repeat with excess exact duplicates removed as a sensitivity analysis. Keep
  primary item selection and hyperparameters fixed. No result from this scenario
  determines the primary model or authorizes deleting original records.

These rules are working choices for the user's requested offline experiment,
not evidence of source completeness or approval of a production API contract.
The final test is inspected only after selection is frozen. All model and data
outputs stay local under ignored directories; source files and prior models are
preserved. The training and inference interface will use the same features.

## Reproduce exploration

```sh
.venv/bin/python -m ml.src.data.analyze_takeaway \
  ml/reports/indian-takeaway-clean-v1 \
  --output-dir ml/reports/takeaway-exploration-v1
```

The cleaner delivery checksums are verified before analysis. Use a new output
directory for a rerun. Exploration tables cover training years only so item and
feature choices do not depend on validation or test outcomes.

## Recorded run

The training-only selection chose restaurant 2: Pilau Rice, Naan and Plain
Papadum. There are 815 usable training examples. Depth 6 / leaf 3 won validation;
the model also beat the weekly baseline on validation. No refit followed.

| Split | Scored item-days | Baseline MAE | Model MAE | Baseline WAPE | Model WAPE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Validation | 80 / 270 | 4.350 | 3.569 | 39.01% | 32.01% |
| Test | 239 / 366 | 5.569 | 4.172 | 50.26% | 37.66% |

MAE is units per scored item-day. WAPE is an error percentage, not accuracy.
The test MAE reduction is about 25.1%, conditional on the eligible, observed days.
It does not establish forecasting accuracy on the excluded 127 item-days.

| Item | Validation days | Test days / calendar days | Test baseline MAE | Test model MAE | Test model WAPE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pilau Rice | 41 | 119 / 122 | 5.664 | 4.541 | 38.63% |
| Naan | 39 | 92 / 122 | 4.750 | 3.316 | 39.06% |
| Plain Papadum | 0 | 28 / 122 | 7.857 | 5.416 | 32.40% |

Plain Papadum remains in the frozen experiment so there is no test-based item
reselection, but it has no validation evidence. The research inference service
must refuse this item. The overall validation result represents only two items.

Removing the 275 excess duplicate lines (284 units across the entire source)
in the sensitivity scenario gives test model MAE 4.151 and WAPE 37.54%, on the
same 239 item-days. This is a diagnostic comparison with different target totals,
not a reason to promote that scenario or change the cleaned source.

```sh
.venv/bin/python -m ml.src.training.train_takeaway \
  ml/reports/indian-takeaway-clean-v1 \
  --output-dir ml/reports/takeaway-experiment-v1
```

The local output includes the separate joblib artifact, full evaluation JSON,
per-item coverage, predictions, duplicate sensitivity predictions and a calendar
panel with unknown labels left blank. Existing output directories are protected
from overwriting. Independent checks reproduced every pooled MAE/WAPE and replayed
the saved model against every validation/test prediction.
