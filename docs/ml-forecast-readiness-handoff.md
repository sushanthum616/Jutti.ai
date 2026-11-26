# Forecast and Saturday-readiness handoff (proposal)

For: backend/database owner (Sushant) and agent owner (Ronish). From: Swagat (ML).
Prepared November 19, 2026, on branch `feature/ml-forecast-readiness`.

## Status

**This is a proposal awaiting scoped approval, not an integration.** Everything was
produced locally from the existing cleaned takeaway delivery. Retraining and new
data stay on hold under [issue #139](https://github.com/sushanthum616/RestroPilot/issues/139).
Nothing here changes the active model (`takeaway-observed-rf-v1`), the frontend
export, the database, the API or the agent. Please reply on #139 with which parts
may proceed.

## What it does

It answers the main demo question, "Are we prepared for Saturday?", offline:

```text
dish forecast (next 7 days) -> ingredient needs (recipes) -> minus stock on hand
-> shortages, the day each runs out, suggested order and cost
```

## What is new on this branch

| Piece | What it is | Kind of data |
| --- | --- | --- |
| v2 model `takeaway-active-rf-v2` | One-day-ahead forecast widened from 3 to 39 menu items (top 20 per restaurant; restaurant 1 has 19 that qualify) | Real takeaway history |
| v3 model `takeaway-horizon-rf-v3` | Forecasts each of the next 1-7 days from data available on the forecast day; produces next week's forecast | Real takeaway history |
| Demo sales report | Sales history with every date shifted forward 383 weeks, so it ends Saturday 2026-12-05 (demo expo day) with weekdays preserved | Real history, shifted dates |
| Recipe table (`data/demo/recipe-table-v1`) | 21 dishes, 27 ingredients, 104 grams-per-portion rows, mapping from the 39 menu items | Illustrative, authored |
| Ingredient prices | 13 ingredients priced from ONS 2019 UK average retail prices (9 direct, 4 named proxies); 14 left unpriced | Public statistics |
| Stock snapshot (`data/demo/stock-snapshot-v1`) | 53 balances at close on 2026-12-05, set from a stated rule with six deliberately low | Illustrative, authored |
| Readiness report | Per restaurant and ingredient: need through the target day, run-out day, status, suggested order and cost | Derived |

Code: `ml/src/features/takeaway_v2.py`, `ml/src/features/takeaway_horizon.py`,
`ml/src/training/train_takeaway_v2.py`, `ml/src/training/train_takeaway_horizon.py`,
`ml/src/demo_sales_report.py`, `ml/src/data/recipe_table.py`,
`ml/src/demo_readiness.py`, with 29 new test cases. Commands are in
[ml/README.md](../ml/README.md).

## Results (historical test period, April-July 2019)

| Model | Scored | Baseline MAE (same weekday last week) | Model MAE | Reduction |
| --- | ---: | ---: | ---: | ---: |
| v2, 1 day ahead | 4,758 item-days | 2.52 units | 1.93 units | 23.4% |
| v3, all horizons 1-7 days | 33,306 forecasts | 2.52 units | 1.94 units | 22.9% |
| v3, Saturday targets only | 663 per horizon | 3.54 units | 3.02 units | about 15% |
| v3, 7-day totals per item | 4,524 item-weeks | 7.20 units | 5.76 units | 20.0% |

- v2 beats the baseline on all 39 items. v3 error barely grows from 1 to 7 days
  ahead because same-weekday history predicts much better than yesterday's sales in
  this data (correlation 0.72 vs 0.50). A leakage check (multiplying every quantity
  after the forecast day by 50) left all features unchanged.
- These scores include zero-sale days and are **not comparable** with v1's scores.

## Demo output for Saturday 2026-12-12 (display dates; first dated 2026-11-21)

| Restaurant | Verdict | Short ingredients (runs out on) | Priced order cost |
| --- | --- | --- | ---: |
| takeaway_r1 | Not ready | Chicken breast (Sat), yoghurt (Fri) | GBP 10.11 + yoghurt unpriced |
| takeaway_r2 | Not ready | Chicken breast (Fri), papadums (Fri), onion (Sat), basmati rice (Sat) | GBP 32.44 + papadums unpriced |

The shortages come from the deliberately low demo stock. They demonstrate the logic
and are not findings about the restaurants.

## Decisions needed (please answer on #139)

1. **Zero filling.** v1 and the existing [backend handoff](ml-takeaway-backend-handoff.md)
   say missing days are never zero. v2/v3 add one rule: on a day the restaurant
   recorded any order, an unsold item counts as zero; days with no records stay
   unknown. This is what makes 39 items possible. Accept it, or keep v1 only?
2. **Which model the demo uses.** Proposal: v3 for the forward forecast; v1 stays the
   active model until an explicit switch.
3. **Shifted dates.** Proposal: show replayed history with dates shifted by whole
   weeks, labelled on every screen as "Replayed historical data (2015-2019), dates
   shifted for demo".
4. **Demo data in the database.** Whether the illustrative recipes and stock may be
   seeded into a local demo database, and in what form (see below).
5. **Recipe review.** The gram amounts were set from typical UK takeaway portions.
   Someone on the team should review them before the demo.

## Proposed next steps, if approved

**Backend (Sushant)**

- Seed a local demo database: 21 `MenuItem`, 27 `Ingredient` (with `unit_cost` from
  `ingredient_prices.csv` where priced), 104 `RecipeItem` (`quantity_required` =
  grams per portion), and 53 `Inventory` balances. Restaurant and item IDs must come
  from an approved mapping, not from name matching.
- Agree a read-only contract for next week's forecast and the readiness result.
  The offline files already have a stable shape: `forward_forecast.csv` (273 rows:
  item, display date, horizon, model and baseline forecast) and `readiness.json`
  (per restaurant: ready, short, tight, order cost, priced share).
- Decide whether the shortage calculation stays in Python or moves into a backend
  service, given the existing inventory shortage contracts in `docs/`.

**Agent (Ronish)**

- A `get_readiness(target_day)` tool reading the approved readiness source and
  returning per-ingredient status, run-out day and suggested order, with evidence
  cards built in Python as the existing tools do.
- Suggested orders as proposals only, behind the manager's Approve / Modify /
  Dismiss step. Nothing places an order.
- The answer must repeat the labels: research model, replayed dates, illustrative
  recipes and stock, retail-price estimate.

**ML (Swagat), after approval**

- Parity checks between any backend endpoint and the Python outputs, following the
  existing acceptance checklist.
- Optional: weather and holiday features; the same pipeline on a second public
  dataset as a generalization check.

## Limits to state in the demo

- Research models on 2015-2019 history; not production-ready. Targets are recorded
  order quantities, not verified completed sales. Currency of sales is not supplied.
- The 39 items are about 58-60% of units sold but only 37-41% of sales amount, so
  ingredient needs and costs cover part of the kitchen.
- Recipes and stock are authored demo data. Prices are 2019 retail averages
  (higher than wholesale) and cover about 80% of the needed weight.
- The readiness check assumes no deliveries before the target day.

## Reproduce

Source data, cleaned delivery, model binaries and reports stay local and
gitignored. With the existing cleaned delivery in place:

```sh
python -m ml.src.training.train_takeaway_v2 \
  ml/reports/indian-takeaway-clean-v1/clean_takeaway_dataset \
  --output-dir ml/reports/takeaway-experiment-v2
python -m ml.src.demo_sales_report --output-dir ml/reports/demo-sales-report-v2
python -m ml.src.training.train_takeaway_horizon \
  ml/reports/indian-takeaway-clean-v1/clean_takeaway_dataset \
  --output-dir ml/reports/takeaway-experiment-v3
python -m ml.src.data.recipe_table --output-dir ml/reports/ingredient-requirements-v1
python -m ml.src.demo_readiness --output-dir ml/reports/readiness-v1
```

Recipe references: 6000+ Indian Food Recipes Dataset (Kanishka Jain, Mendeley Data,
2020, DOI 10.17632/xsphgmmh7b.1, CC BY 4.0), not copied into the repository.
Prices: ONS shopping prices comparison tool data download, January 2018 to January
2025 (Open Government Licence).
