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
