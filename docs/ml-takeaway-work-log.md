# Takeaway ML work log

## 1. Review and exploration

- Verified the cleaned delivery checksums and reviewed the source contract.
- Preserved all source files, the cleaned master, synthetic fixtures and models.
- Added training-period monthly totals, weekday means, item coverage ranking,
  duplicate diagnostics and largest-order review. No outliers were deleted.
- The recorded-day weekday means show Friday/Saturday concentration in both
  restaurants. For restaurant 2, Saturday averages about 311 recorded units
  versus 60 on Tuesday in 2017–2018. Missing-day completeness is unverified.
- Selected restaurant 2's Pilau Rice, Naan and Plain Papadum using 2018 coverage.
- Committed the design before evaluating holdouts: `259f567`.

## 2. Training and evaluation

- Added calendar-based lag/rolling features with a strict 28-day history rule.
- Kept unknown labels missing and retained duplicates in the primary experiment.
- Trained a separate random forest using 815 eligible training examples.
- Selected depth 6 / leaf 3 using validation; test data did not fit or select it.
- Test MAE: 4.172 versus baseline 5.569; WAPE: 37.66% versus 50.26%.
- Reported every excluded calendar day and each item's separate metrics.
- Repeated evaluation with duplicate excess removed using fixed primary choices.
- Independently recomputed metrics and replayed all saved-model predictions.
- Committed model evaluation and documentation: `2345ab9`.

## 3. Offline delivery and integration handoff

- Added an isolated research inference service with source-scoped identities.
- Verified historical replay, no training during inference, copied history,
  feature/version compatibility, missing-history handling and stale-date refusal.
- Blocked Plain Papadum inference because validation has no eligible examples.
- Verified that the latest source history cannot support the next day for the
  two validated items under the fixed history requirement; no zeros were invented.
- Prepared backend ownership/decision handoff, local charts and delivery package.
- No database import, HTTP deployment, teammate message or production activation
  is part of this completed offline work. Backend integration awaits the concrete
  source/mapping/contract decisions listed in the handoff.

## 4. Synthetic retirement and current delivery checkpoint

- PRs #86 and #87 merged the takeaway workflow and retired the synthetic ML
  generators, project models and local outputs. Sections 1–3 above describe the
  earlier implementation stages; their preservation statements are historical.
- The takeaway model is active for historical research, not production forecasts.
- Shared existing handoff, registry, evaluation and reproduction links in
  [issue #78](https://github.com/sushanthum616/RestroPilot/issues/78#issuecomment-6099943128).
- On October 10, reran the existing ML software suite: 69 tests passed; Ruff lint
  passed and all 26 Python files met formatting checks. These tests use temporary
  invented fixtures and did not retrain the delivered project artifact.
- Added the backend-owner inputs, ML acceptance cases and required evidence to the
  existing handoff. HTTP schema/error choices and numerical tolerance remain
  proposals until jointly agreed; no API parity result is claimed.
- No new dataset processing, database operation or project-model change. Further
  data work remains on hold pending the approval requested in issue #78.
