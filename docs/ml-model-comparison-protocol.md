# Offline takeaway model comparison protocol

This protocol is frozen before the comparison run. It extends the existing
recorded-order experiment without changing its source, selection, features,
splits, active model, inference contract or database. Source keys are local
identifiers, never database IDs. This is an offline retrospective comparison;
the test labels and earlier test results have already been examined, so this
test period is not a fresh unbiased holdout. The prior exploratory result does
not choose a candidate in this protocol.

## Data and evaluation

- Verify the cleaned delivery checksums. Use its daily observed quantities and
  the existing 2018-only `select_items` decision. Keep all selected items,
  including Plain Papadum if it has no eligible validation labels.
- Use `build_panel`, `FEATURES`, `eligible_rows` and `coverage_report` from the
  existing experiment. Training labels span 2017-01-01 through 2018-12-31; validation is
  2019-01-01 through 2019-03-31; test is 2019-04-01 through 2019-07-31.
- Score only rows with an observed label and 28 complete prior calendar days.
  Missing labels stay unknown. The same keys and labels are scored by every
  candidate. Earlier observed holdout quantities may supply later lags, as in
  the original rolling one-day evaluation; ingestion latency is unverified.
- Fit learned preprocessing and estimators on the original training rows only.
  Do not refit after selection or use test results for selection. Clip every
  prediction at zero before scoring and saving.

## Frozen candidates and decision

All learned models use dense one-hot item identity with unknown items rejected,
and the same numeric features in `ml.src.features.takeaway.NUMERIC` order.

1. `baseline`: quantity from the same item seven calendar days earlier.
2. `ridge`: Ridge with alpha 1; standardize numeric columns using a
   `StandardScaler` fitted on training rows only. Do not scale one-hot columns.
3. `rf`: the existing selected random forest configuration: 100 trees,
   max depth 6, minimum leaf 3, seed 42, one worker.
4. `hgb`: HistGradientBoostingRegressor with max_iter 100, learning_rate 0.1,
   max_leaf_nodes 15, l2_regularization 1, random_state 42 and
   early_stopping False.

Choose the lowest pooled validation MAE. Exact ties resolve in the above order.
WAPE and test metrics are descriptive and cannot override this choice. Report
overall and per-item MAE, WAPE, scored rows and calendar coverage for validation
and test. A zero-row item has null metrics, not a zero error. Plain Papadum's
known absence of eligible validation rows prevents any per-item promotion claim,
regardless of its test result. No candidate is promoted automatically.

## Reproduction and boundaries

Run `python -m ml.src.training.compare_takeaway SOURCE --output-dir NEW_DIRECTORY`
with the project ML environment. A successful run writes `evaluation.json`,
`predictions.csv` and separate `ridge.joblib`, `rf.joblib` and `hgb.joblib` files
to a new local ignored output directory. The evaluation records the verified
source manifest SHA-256, this protocol's SHA-256, runtime package versions,
selection and coverage, plus the comparison source file SHA-256. Run with
`OMP_NUM_THREADS=1` for reproducible single-threaded fitting. The saved
estimators are research artifacts only.
No registry or active artifact is changed, and the output is not published.
