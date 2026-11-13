# Offline takeaway model comparison results

Completed November 12, 2026 (America/Los_Angeles). The user explicitly authorized this offline comparison on the existing takeaway dataset. This does not lift backend integration, artifact-transfer or Toast-access prerequisites.

**Decision: retain Random Forest as the historical benchmark.** It has the lowest pooled validation MAE among the four frozen candidates. No active model, registry, backend, database or frontend was changed. This is a retrospective comparison: the test period had already been examined, so these scores are not fresh unbiased holdout evidence or current restaurant accuracy.

## Frozen experiment

Code and protocol committed before execution: `59d4221d3f7ff216d0d9d0d56703c795c773b886`. See [the protocol](ml-model-comparison-protocol.md).

Training split: January 1, 2017–December 31, 2018 (815 eligible labels; the last eligible training label is December 24, 2018). Validation: January 1–March 31, 2019. Exploratory test: April 1–July 31, 2019. Item selection uses only 2018 data. All models share the same observed targets and prior-28-day eligibility, preprocessing is fitted only on training rows, and validation MAE selects the method before test scoring. No holdout refit or test-driven tuning was performed.

## Overall results

| Method | Validation MAE (units) | Validation WAPE | Test MAE (units) | Test WAPE |
| --- | ---: | ---: | ---: | ---: |
| Seasonal baseline | 4.350 | 39.01% | 5.569 | 50.26% |
| Ridge | 3.700 | 33.18% | 4.442 | 40.09% |
| Random Forest | 3.569 | 32.01% | 4.172 | 37.66% |
| Histogram gradient boosting | 3.675 | 32.96% | 4.407 | 39.78% |

Validation covers 80/270 item-days (29.6%); test covers 239/366 (65.3%). MAE is average absolute error in units; WAPE is aggregate absolute error divided by observed quantities, not an accuracy percentage. Differences are descriptive, without a statistical significance claim.

## Per-item results

| Split | Item | Rows | Method | MAE (units) | WAPE |
| --- | --- | ---: | --- | ---: | ---: |
| validation | Pilau Rice | 41 | Seasonal baseline | 4.951 | 37.32% |
| validation | Pilau Rice | 41 | Ridge | 4.212 | 31.75% |
| validation | Pilau Rice | 41 | Random Forest | 4.010 | 30.22% |
| validation | Pilau Rice | 41 | Histogram gradient boosting | 4.211 | 31.73% |
| validation | Naan | 39 | Seasonal baseline | 3.718 | 41.67% |
| validation | Naan | 39 | Ridge | 3.161 | 35.42% |
| validation | Naan | 39 | Random Forest | 3.106 | 34.81% |
| validation | Naan | 39 | Histogram gradient boosting | 3.111 | 34.87% |
| validation | Plain Papadum | 0 | Seasonal baseline | unavailable | unavailable |
| validation | Plain Papadum | 0 | Ridge | unavailable | unavailable |
| validation | Plain Papadum | 0 | Random Forest | unavailable | unavailable |
| validation | Plain Papadum | 0 | Histogram gradient boosting | unavailable | unavailable |
| test | Pilau Rice | 119 | Seasonal baseline | 5.664 | 48.18% |
| test | Pilau Rice | 119 | Ridge | 4.690 | 39.89% |
| test | Pilau Rice | 119 | Random Forest | 4.541 | 38.63% |
| test | Pilau Rice | 119 | Histogram gradient boosting | 4.691 | 39.90% |
| test | Naan | 92 | Seasonal baseline | 4.750 | 55.95% |
| test | Naan | 92 | Ridge | 3.610 | 42.53% |
| test | Naan | 92 | Random Forest | 3.316 | 39.06% |
| test | Naan | 92 | Histogram gradient boosting | 3.462 | 40.78% |
| test | Plain Papadum | 28 | Seasonal baseline | 7.857 | 47.01% |
| test | Plain Papadum | 28 | Ridge | 6.122 | 36.63% |
| test | Plain Papadum | 28 | Random Forest | 5.416 | 32.40% |
| test | Plain Papadum | 28 | Histogram gradient boosting | 6.308 | 37.74% |

Plain Papadum has no eligible validation labels. It therefore supplies no evidence for validation selection or per-item deployment, despite having 28 scored test rows.

## Coverage and limitations

| Split | Item | Scored / calendar days | Unknown labels | Observed labels without sufficient history |
| --- | --- | --- | ---: | ---: |
| train | Pilau Rice | 393 / 730 | 20 | 317 |
| train | Plain Papadum | 72 / 730 | 62 | 596 |
| train | Naan | 350 / 730 | 26 | 354 |
| validation | Pilau Rice | 41 / 90 | 1 | 48 |
| validation | Plain Papadum | 0 / 90 | 5 | 85 |
| validation | Naan | 39 / 90 | 1 | 50 |
| test | Pilau Rice | 119 / 122 | 1 | 2 |
| test | Plain Papadum | 28 / 122 | 4 | 90 |
| test | Naan | 92 / 122 | 2 | 28 |

Missing days remain unknown; no zero-sales days were invented. The target is recorded order quantity, not independently verified completed sales. Scores condition on observed targets and 28 recorded prior days and may be biased by missingness. Earlier observed holdout quantities supply later lags: this is rolling one-day evaluation, not a fixed-origin multiday forecast. Availability before each prediction is assumed; ingestion timing is unverified. Old takeaway dates cannot establish readiness at today’s date.

## Reproduction and preservation

Run from the repository root with the project environment, choosing a fresh ignored output directory:

```sh
OMP_NUM_THREADS=1 .venv/bin/python -m ml.src.training.compare_takeaway ml/reports/indian-takeaway-clean-v1 --output-dir ml/reports/takeaway-comparison-v1
```

The successful local run contains `evaluation.json`, `predictions.csv`, and separate Ridge/RF/HGB research artifacts. The completion verification added `run_verification.json` and `SHA256SUMS`. These generated files stay local and ignored; only code, tests and this aggregate report are published.

- Source manifest SHA-256: `15822eb1ea28a1d01d255fc6d15cf0925996c646e3ecd215b542442e9d78a1fc`.
- Protocol SHA-256: `cfeea1a571ab479dc623270787a3ad87121eca13df4ef1c2e9aad2a024876623`.
- Comparison code SHA-256: `985f034864fd327e36d90cb6aad016523094949fcce4fb2387bfde3d694e172d`.
- Evaluation SHA-256: `9c5169f59e64c7e6cec71c8f978e7f44349970d01ffe66e547f09fb72e6348ab`.
- Original active artifact SHA-256 remains `064e963432d6fbbff4ba42879fedf78fc97128268bf8f017c6196d136d1e3312`.
- All 38 original cleaned-delivery and previous-experiment files matched their pre-run checksums. The tracked active registry has no diff.
- A second execution in a temporary directory produced byte-identical evaluation, predictions and all three model files. This verifies reproducibility in this environment, not across every platform.
- Runtime: python 3.12.14, numpy 2.5.3, pandas 3.0.5, scikit-learn 1.9.1, joblib 1.6.0; `OMP_NUM_THREADS=1`.
- Software checks: 73 ML tests passed; Ruff lint and formatting passed; dependency compatibility passed. Invented test fixtures are software tests, not training data for this comparison.

## Handoff and remaining prerequisites

1. Recommend historical model results as the capstone scope; Sushant and Samir must confirm. The authorized recommendation and PR #163 review request were [posted in issue #139](https://github.com/sushanthum616/RestroPilot/issues/139#issuecomment-6844736059). No final team scope agreement is claimed.
2. [PR #163](https://github.com/sushanthum616/RestroPilot/pull/163) has passing checks and Sushant was formally requested to review it. It remains open at this handoff; teammate approval and merge are not completed by this experiment.
3. Future HTTP integration requires the agreed route/access policy, item/date constraints, trusted model/history configuration, response/error examples and test target. Backend/database ownership stays with Sushant; ML then verifies prediction/context parity and refusal cases.
4. Toast owner permission and API access remain unconfirmed. Obtain confirmation privately before collection; do not put credentials in GitHub. Then reconcile a minimal approved sample and establish quantity/date/coverage semantics before training.
5. Reassess models on genuinely new, authorized data with an untouched chronological test period. Do not keep tuning against the examined 2019 test set or replace the active model based on this retrospective comparison alone.
