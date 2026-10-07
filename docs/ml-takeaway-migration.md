# Migration to takeaway data as the primary ML source

At the project owner's request, the synthetic ML workflow is retired. The active
artifact is `takeaway-observed-rf-v1`, bound by SHA-256 in `ml/active-model.json`.
Activation chooses the project model; it does not assert production readiness.

## Removed

- Five-item synthetic generator and aligned two-item synthetic generator.
- Synthetic random-forest training entry points and their model-specific tests.
- Former numeric-ID inference implementation and unused synthetic feature module.
- Local original/aligned model binaries, generated sales CSVs, synthetic evaluation
  reports and the old local synthetic delivery ZIP.
- Synthetic training commands in the primary setup and inference guides.

Historical Git commits and previously published releases are not rewritten.
Invented unit-test fixtures and the independent backend development seed are not
trained ML models and remain separate from the new dataset. Existing database
records are not deleted or relabeled.

## Active workflow

1. Clean the four supplied CSVs with `ml.src.data.clean_takeaway`.
2. Explore with `ml.src.data.analyze_takeaway`.
3. Train/evaluate with `ml.src.training.train_takeaway`.
4. Explicitly activate a trusted local artifact with `ml.src.active_model`.
5. Use `ml.src.inference` with source restaurant/item keys and recorded history.

The registry has no synthetic fallback. Missing or changed artifact bytes fail
closed. A fresh clone needs the source files or a privately shared authorized
artifact; generated data and binaries are not published through Git.

The completed-sales validator and seasonal baseline utilities remain for future
verified exports. Source order dates still do not establish completion, missing
days still do not mean zero, and historical data still cannot support today's
forecast. No recipe, stock, currency, timezone or database mapping is invented.
