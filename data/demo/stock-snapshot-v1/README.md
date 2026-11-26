# Demo stock snapshot v1 (illustrative)

`stock_on_hand.csv` gives each restaurant's ingredient balance at close on the
display date 2026-12-05 (the last replayed day; the Dec 5 demo expo). **These balances are authored
demo data, not real stock counts.** The source takeaway files contain no stock.

| Column | Meaning |
| --- | --- |
| `restaurant_key` | Source restaurant key (`takeaway_r1`, `takeaway_r2`) |
| `ingredient_key` | Ingredient in `data/demo/recipe-table-v1/ingredients.csv` |
| `quantity_on_hand` | Balance in the ingredient's unit (grams) |
| `as_of_display_date` | Snapshot date, in the demo's shifted display dates |

53 rows: every ingredient each restaurant's forecast items use (27 for
`takeaway_r1`, 26 for `takeaway_r2`, which has no Meat Samosa).

## How the balances were set

Balances were derived from the v3 forward forecast for 2026-12-06 to 2026-12-12 (originally dated 2026-11-15 to 2026-11-21; same quantities)
multiplied by the recipe table, rounded up to 100 g:

- Most ingredients: 1.6 times the forecast need for those 7 days.
- Deliberately low, so the demo shows shortages: `takeaway_r1` chicken breast
  (0.85x) and yoghurt (0.7x); `takeaway_r2` chicken breast (0.65x), onion (0.8x),
  basmati rice (0.9x) and papadums (0.5x).

Because the balances were set from the forecast, the shortages they produce
demonstrate the readiness logic; they are not findings about the restaurants.
The column names follow the backend `Inventory.quantity_on_hand` field. The local
demo loader (`backend/app/seed_takeaway.py`) loads these balances into `inventory`.
