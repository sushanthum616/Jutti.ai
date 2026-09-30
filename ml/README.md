# ML development environment

The approved two-item backend-aligned synthetic dataset has a separate reproducible
experiment: `python -m ml.src.training.train_aligned_demo`. It refuses existing
output directories and preserves the original fixture/model. See
[dataset specification, results and handoff](../docs/ml-aligned-demo.md).

Use Python 3.12 and a repository-root `.venv`. Run these commands from the
repository root using a Python 3.12 installation:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r ml/requirements-dev.txt
python -m pip check
```

On Windows, activate with `.venv\Scripts\Activate.ps1` instead.

`requirements.txt` pins the direct ML/data dependencies. `requirements-dev.txt`
also installs the existing backend/test dependencies, plotting packages,
JupyterLab, ipykernel and Ruff. Transitive dependencies are resolved by pip; these
files are not a complete environment lock.

## Current Mac setup

The initial local environment was created using the available Codex-bundled
Python 3.12.14 because macOS's `/usr/bin/python3` is Python 3.9.6. Activate the
existing `.venv`; there is no need to recreate it for each session. This environment
depends on that bundled base interpreter remaining available. To use a standalone
Python installation later, recreate the environment with the commands above.

## Notebooks and editor

Select the repository's `.venv/bin/python` as the Python interpreter and notebook
kernel in VS Code (the Python and Jupyter extensions are needed for notebooks).
The current environment also has a `Python (RestroPilot)` Jupyter kernel. To
register it again after recreating the environment:

```sh
python -m ipykernel install --sys-prefix --name restropilot --display-name "Python (RestroPilot)"
```

Alternatively, after activation, start JupyterLab with:

```sh
python -m jupyterlab
```

Use notebooks for exploration only. Reproducible data, feature, training and
evaluation code belongs under `ml/src/`, following the team engineering standard.
The first data preparation tools are now available under `ml/src/data/`.

## First milestone: synthetic sales data

From the repository root, after activation:

```sh
python -m ml.src.data.generate_sample
python -m ml.src.data.daily_sales data/sample/generated/synthetic_daily_sales.csv --report data/sample/generated/validation_report.json
python -m pytest ml/tests -q
ruff check ml
ruff format --check ml
```

This generates one year of explicitly synthetic daily sales for five fictional
menu items and validates the result. Use `--overwrite` when intentionally
regenerating an existing CSV. See [the proposed data contract](../docs/ml-data-contract.md)
for definitions and limitations, and [the sample data guide](../data/sample/README.md)
for output handling.

## Second milestone: previous-week baseline

From the repository root, after activation:

```sh
python -m ml.src.evaluation.baseline data/sample/generated/synthetic_daily_sales.csv
```

This predicts each day's menu-item sales using sales from exactly seven days
earlier for the same restaurant/item. The final 56 days are the test period;
the preceding 56 are validation. Evaluation advances one day at a time, using
only already-observed sales for that day's prediction.

Outputs in the gitignored `ml/reports/baseline/` directory:

- `report.md`: readable aggregate and per-item MAE/WAPE results and limitations.
- `report.json`: full metrics, date ranges, source hash, generation time, model
  version and runtime versions.
- `predictions.csv`: actuals, predictions, source dates, forecast origins and splits.

Use `--overwrite` to intentionally replace the report, or `--output-dir` to keep
another run. `--validation-days` and `--test-days` configure holdout lengths.
See [the baseline evaluation guide](../docs/ml-baseline.md) for assumptions and
metric definitions. The baseline has no fitted parameters and is not yet a
production API.

## Third milestone: historical features and first learned model

From the repository root, after activation:

```sh
python -m ml.src.training.train_demand data/sample/generated/synthetic_daily_sales.csv
```

The experiment builds strictly historical lag/rolling features, fits two fixed
Random Forest configurations on training data, selects using validation MAE and
scores the frozen model against the baseline on identical test dates. It saves
a versioned pipeline under `ml/models/` and comparison reports under
`ml/reports/first-model/`. Generated output is gitignored. Pass `--overwrite` for
an intentional repeat run; run `--help` for other output and split options.

See [the first-model guide](../docs/ml-first-model.md) for feature definitions,
selection rules, evaluation assumptions and artifact contents. Synthetic scores
are development evidence only.

## Fourth milestone: saved-model inference

Use the existing model to forecast the day after the synthetic history ends:

```sh
python -m ml.src.inference data/sample/generated/synthetic_daily_sales.csv --restaurant-id 1 --menu-item-id 1 --date 2026-01-01
```

`ForecastService` loads a trusted model once and exposes
`forecast_demand(target_date, menu_item_id)` for a restaurant and history snapshot.
It requires 28 consecutive days through the day before the target. It does not
train or write data. The CLI labels synthetic output and includes model context.

See [the inference guide](../docs/ml-inference.md) for the Python interface,
result schema, compatibility checks and error behavior. Backend/database/API
integration remains the next step and requires coordination with the backend owner.

## Verify the existing backend

From the repository root, after activation:

```sh
python -m pip check
cd backend
python -m pytest tests -q
python -m alembic --version
```

The health test does not require a running database. Database features additionally
need Docker Desktop/PostgreSQL and local environment configuration. Installing the
Python packages does not start PostgreSQL or configure API keys.

Keep `.venv`, notebook checkpoints, private datasets and generated model artifacts
out of Git. Install frontend dependencies when the frontend owner provides its
`package.json` and lockfile.
