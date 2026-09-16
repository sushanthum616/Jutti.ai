# Sample sales data

Generate clearly labeled synthetic data from the repository root:

```sh
source .venv/bin/activate
python -m ml.src.data.generate_sample
python -m ml.src.data.daily_sales data/sample/generated/synthetic_daily_sales.csv --report data/sample/generated/validation_report.json
```

The default output has 1,825 observations: five fictional menu items across 365
days. The generator refuses to overwrite an existing CSV unless `--overwrite`
is supplied. Use `--help` for date range, seed and output options.

`generated/` is gitignored. The script and seed reproduce the sample, so generated
CSV/report files do not need to be committed. Do not place private restaurant
data in this tracked sample directory.

Read [the proposed ML data contract](../../docs/ml-data-contract.md) for field
definitions, assumptions, source mapping and validation limitations. No observed
restaurant sales or forecasting accuracy claims are contained in this sample.
