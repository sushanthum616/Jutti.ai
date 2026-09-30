# Approved aligned synthetic dataset and evaluation

Prepared September 29, 2026, from the backend-owner approval supplied by the user.
This completes the approved offline data generation, validation and evaluation
slice. It does not implement a PostgreSQL export, forecast API or live integration.

## Dataset and approval scope

- Restaurant 1: **RestroPilot Demo (Synthetic)**.
- Timezone: **America/Los_Angeles**; dates are local calendar dates.
- Menu item 1: **Rice and Chickpea Bowl**; menu item 2: **Rice Side**.
- Neither item has a separate variant recorded. Both are active in the confirmed
  demo environment. Other environments must verify their own identity mapping.
- January 1–December 31, 2025; exactly 365 days × two items = **730 rows**.
- Both items are assumed offered every day, with complete records and unlimited
  stock. Zero means an offered item had no completed sales. This realization
  happens to contain zero zero-sales rows; no observations were altered to force zeros.
- All rows are explicitly synthetic. Quantities represent completed-sale units,
  but are generated as daily aggregates: no underlying order timestamps or
  database records are fabricated or claimed as source observations.
- No closures, stockouts, promotions, holidays, refunds or availability changes
  are simulated. The future real-data export remains the backend owner's work.
  Missing real days must remain unknown without authoritative coverage evidence.

The original five-item fixture was not relabeled or changed. This is a new random
process for the approved two menu identities, followed by a separately fitted model.

## Exact generation specification

Generator: `numpy.random.Generator(numpy.random.PCG64(42))`.
Generate dates in ascending order; for each date, draw item 1 before item 2.
Make one scalar `rng.poisson(mean)` call for each item/day and no other RNG calls.

```text
base mean: bowl = 30, rice side = 18
weekday multipliers (Monday–Sunday): 0.80, 0.85, 0.90, 1.00, 1.20, 1.40, 1.10
mean = base mean × weekday multiplier × (1 + 0.05 × day_index / 364)
day_index: January 1 = 0; December 31 = 364
```

These are arbitrary approved demonstration parameters, not inferred restaurant
behavior. The manifest records Python, NumPy, pandas, scikit-learn and joblib
versions, generator source hashes, mapping and serialization details. CSV output
uses UTF-8, LF line endings, the five-column contract, no index and lowercase `true`.

## Reproduce without overwriting previous work

From the repository root, using the existing Python 3.12 ML environment:

```sh
.venv/bin/python -m ml.src.training.train_aligned_demo
```

The destination is `ml/reports/aligned-demo-2025/`. If it already exists, the
command refuses to overwrite it. To repeat the experiment, choose a new directory:

```sh
.venv/bin/python -m ml.src.training.train_aligned_demo --output-dir ml/reports/aligned-demo-2025-repeat
.venv/bin/python -m pytest ml/tests -q
.venv/bin/ruff check ml
.venv/bin/ruff format --check ml
```

Generated files remain gitignored under the repository's existing policy. Share
the output files separately; commit generator code, tests and this documentation.
Never load a joblib artifact from an untrusted source.

## Delivered files

Within `ml/reports/aligned-demo-2025/`:

| File | Contents |
| --- | --- |
| `daily_sales.csv` | Approved 730-row dataset |
| `manifest.json` | Mapping, timezone, provenance, coverage, RNG/seed/order, versions and generator hashes |
| `validation_report.json` | Schema, exact coverage, synthetic labels and byte-repeatability result |
| `baseline_report.json` | Separate baseline evaluation on the same chronological windows |
| `evaluation.json` | Full-precision overall/per-item metrics, candidate selection and embedded dataset manifest |
| `predictions.csv` | All 224 validation/test item-days, actuals and both methods' predictions |
| `demand-random-forest-aligned-demo-2025-v1.joblib` | Newly fitted aligned model with a distinct model version |
| `verification.json` | Saved-model test parity and January 1, 2026 demo predictions |
| `report.md` | Human-readable results |
| `SHA256SUMS` | Checksums of bundle files, excluding the checksum list itself |

Dataset SHA-256:

```text
264f8ec364dae295cf1140fc615fd1f06158ca9836d0dd4f4e0190cb25c799e7
```

## Validation and preservation

- Exactly 730 unique approved restaurant/item/date keys; 365 per item.
- Complete boundaries and coverage; no missing/unexpected keys or internal gaps.
- Nonnegative integer sales; all observations synthetic; total units **18,507**.
- Repeated generation produced identical CSV bytes and checksum.
- **81 ML tests passed**; ML Ruff lint and formatting checks passed.
- Saved-model inference matched all **112 test item-days** to absolute tolerance
  `1e-12`, using only history before each target date.
- Checksums of all nine pre-existing data/model/report files were unchanged.
- All delivered bundle checksums were verified. No database access or changes.

## Chronological evaluation

| Partition | Dates in 2025 | Rows |
| --- | --- | ---: |
| Training history | January 1–September 10 | 506 |
| Feature warm-up within history | January 1–28 | 56 |
| Usable training labels | January 29–September 10 | 450 |
| Validation | September 11–November 5 | 112 |
| Test | November 6–December 31 | 112 |

Both methods use identical evaluation dates and item keys. This is rolling
one-day-ahead evaluation; prior holdout actuals are available to later forecasts.
It is not a multi-day forecast produced at one fixed origin.

The two pre-existing Random Forest candidates were unchanged. **depth12-leaf7**
was selected using validation MAE only, with 100 trees, random state 42 and one
worker. No test-based tuning or refit on validation/test was performed.

| Split | Item | Baseline MAE | Model MAE | Baseline WAPE | Model WAPE |
| --- | --- | ---: | ---: | ---: | ---: |
| Validation | Overall | 6.2321 | 4.5842 | 23.6530% | 17.3984% |
| Validation | Rice and Chickpea Bowl | 6.1964 | 4.6204 | 19.1395% | 14.2715% |
| Validation | Rice Side | 6.2679 | 4.5479 | 30.8436% | 22.3799% |
| Test | Overall | 5.5536 | 4.4965 | 21.0491% | 17.0425% |
| Test | Rice and Chickpea Bowl | 6.1071 | 4.9862 | 18.4865% | 15.0934% |
| Test | Rice Side | 5.0000 | 4.0067 | 25.3394% | 20.3057% |

MAE is units per item-day; WAPE is an error percentage, not an accuracy score.
Results demonstrate performance on the specified synthetic process only.

## Limits and next handoff

The 2025 history supports a historical demo for January 1, 2026, not a forecast
for today's date. Predictions remain fractional expected units, not preparation
or purchase quantities. Forecast-to-plan conversion still needs agreement before
using the whole-item shortage-preview API.

Consumers must use this dataset's artifact and manifest together. The current
inference service checks IDs and synthetic provenance, but overlapping IDs alone
cannot distinguish the old synthetic fixture from this dataset. Its extra mapping
metadata is recorded, not enforced as a database identity check. Backend lifecycle
and dataset/artifact selection must address that before live integration.

Next: share these results with Sushant, agree the forecast API and model/history
lifecycle, and coordinate frontend/agent consumers. The future PostgreSQL daily-sales
export and backend integration remain Sushant's responsibility; no database-access
adapter was added by this ML task.
