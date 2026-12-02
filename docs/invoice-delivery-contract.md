# Invoice delivery: read a supplier invoice, approve, add to stock

Status: **proposed** (2026-12-01), for the Dec 5 expo. Development data only.

The manager photographs a supplier invoice in the Assistant. The agent reads it,
code checks it and turns each line into an ingredient and a quantity in grams,
and the manager approves (and can edit) every line before anything is saved.
Stock changes only through the backend's existing receipt service.

```
photo ──► POST /agent/invoices/read ──► proposal (nothing saved)
                                          │ manager edits / removes lines
                                          ▼
          POST /agent/invoices/apply ──► one backend receipt per approved line
                                          ▼
          POST /restaurants/{id}/ingredients/{ingredient_id}/inventory/receipts
```

| Part | Owner |
| --- | --- |
| Agent endpoints (sections 1–2) | Ronish |
| Assistant receipt button + Approve card | Ronish |
| Backend receipt route + opening the demo stock ledger (section 3) | Swagat |

## 1. `POST /api/v1/agent/invoices/read` (agent, port 8001)

Request (JSON; the image is base64, no data-URL prefix):

```json
{ "image": "<base64>", "media_type": "image/jpeg" }
```

- `media_type`: `image/jpeg` or `image/png`; the bytes must match it.
- At most **8 MB** of image after decoding; larger → `413`.
- Unknown fields → `422`. Busy (2 runs already) → `429`, same as `/query`.

Response `200`:

```json
{
  "proposal_id": "7c1e2b0e-5d0a-4a43-9a51-3f1b8f0b9d1a",
  "invoice": {
    "supplier": "Delta Dry Goods Co.",
    "invoice_number": "DDG-26-0917",
    "invoice_date": "2026-11-24",
    "subtotal": "294.10",
    "tax": null,
    "total": "306.10"
  },
  "lines": [
    {
      "line": 1,
      "description": "Basmati Rice Extra Long Grain",
      "quantity": "3",
      "unit": "bag 10 kg",
      "unit_price": "18.50",
      "line_total": "55.50",
      "match": "matched",
      "ingredient_id": 1,
      "ingredient_name": "Basmati rice (dry)",
      "grams": "30000",
      "conversion": "3 × 10 kg = 30,000 g",
      "status": "ready",
      "price": {
        "invoice_per_kg": "1.85",
        "on_file_per_kg": "2.80",
        "change_percent": "-33.9",
        "direction": "down",
        "alert": true,
        "text": "Price down 33.9%: $1.85/kg on this invoice vs $2.80/kg on file."
      }
    },
    {
      "line": 6,
      "description": "Vegetable Oil",
      "quantity": "2",
      "unit": "jug 20 L",
      "unit_price": "38.60",
      "line_total": "77.20",
      "match": "matched",
      "ingredient_id": 25,
      "ingredient_name": "Vegetable oil",
      "grams": null,
      "conversion": "Volume (20 L) can't be converted to grams; enter the weight.",
      "status": "needs_quantity",
      "price": null
    }
  ],
  "checks": [],
  "summary": "Read 6 lines from Delta Dry Goods Co. invoice DDG-26-0917 ($306.10): 5 ready, 1 needs a quantity. Prices: 1 up, 1 down vs the cost on file.",
  "model": "qwen3.5:9b",
  "seconds": 6.8
}
```

- Money and quantities are decimal **strings**.
- `match`: `matched` (code found the ingredient by name), `suggested` (the model
  picked it from the restaurant's ingredient list; show it as a suggestion),
  `none` (not one of the restaurant's ingredients, e.g. takeout containers).
- `status`: `ready` (ingredient and grams known), `needs_quantity` (ingredient
  known, weight not: volume or count units), `skip` (no ingredient). The Approve
  card pre-selects only `ready` lines.
- `price`: this line's price per kg against the ingredient's **cost on file**
  (the backend's `unit_cost`, dollars per gram), computed in code from
  `line_total / grams`. `alert` is true for a change of **10% or more** either way;
  `change_percent` is signed with one decimal. `null` when there is no cost on
  file (`unit_cost` 0), no weight (volume/count units) or a free/credit line.
  Computed from the read grams, not grams the manager edits on the card. Nothing
  is saved: the cost on file is not updated. The summary ends with
  "Prices: N up, M down vs the cost on file." when there are alerts.
- `checks`: arithmetic problems code found (a line's quantity × price ≠ its
  total, lines ≠ subtotal). Show them as a warning above the lines.
- `422` `{"detail": "..."}` when no invoice can be read from the image;
  `503` when the model fails (generic message, as `/query`).

## 2. `POST /api/v1/agent/invoices/apply` (agent)

Only the lines the manager approved, with the grams the manager confirmed:

```json
{
  "proposal_id": "7c1e2b0e-5d0a-4a43-9a51-3f1b8f0b9d1a",
  "supplier": "Delta Dry Goods Co.",
  "invoice_number": "DDG-26-0917",
  "lines": [
    { "line": 1, "ingredient_id": 1, "grams": "30000" },
    { "line": 6, "ingredient_id": 25, "grams": "36800" }
  ]
}
```

- 1–50 lines; `grams` > 0 and < 100,000,000 with at most 4 decimals; each
  ingredient must belong to the configured restaurant and use grams.
- The agent sends one backend receipt per line, with an idempotency key derived
  from the **invoice itself**: supplier + invoice number + line + ingredient
  (case and spacing ignored), not from `proposal_id`. So pressing Approve twice,
  retrying after a timeout, **or photographing the same invoice again** never
  adds stock twice:
  - same key, same grams → the backend replays the earlier receipt; the agent
    reports the line as `already_recorded` (the receipt was created before this
    request started);
  - same key, different grams → the backend refuses (`idempotency_conflict`);
    the line fails and nothing is added.
  - Known limit: a re-read that numbers the lines differently gets new keys.
- Reason recorded in the ledger: `Invoice DDG-26-0917 from Delta Dry Goods Co.
  (read by the assistant, approved by the manager)`.

Response `200` (also when some lines fail; each line says what happened):

```json
{
  "recorded": 1,
  "already_recorded": 0,
  "failed": 1,
  "results": [
    { "line": 1, "ingredient_name": "Basmati rice (dry)", "grams": "30000", "status": "recorded", "detail": null },
    { "line": 6, "ingredient_name": "Vegetable oil", "grams": "36800", "status": "failed",
      "detail": "Stock for this ingredient hasn't been opened, so a delivery can't be added." }
  ],
  "summary": "Added 1 of 2 lines to stock. 1 failed: Vegetable oil."
}
```

`status` is `recorded`, `already_recorded` or `failed`. Lines are separate
receipts, so one can succeed while another fails; retrying the same request is
safe (lines recorded the first time come back as `already_recorded`, with the
summary saying e.g. "1 was already added from this invoice earlier: Basmati
rice (dry).").

## 3. Backend (Swagat): receipt route + open the demo ledger

### 3a. Route (development app only, `create_legacy_development_app`)

`POST /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/receipts`

Wraps the existing `record_inventory_receipt` service
(`backend/app/services/inventory_receipt.py`, contract
[`inventory-receipt-contract.md`](inventory-receipt-contract.md)). Body = its
`InventoryReceiptRequest`:

```json
{
  "idempotency_key": "0b6f1d0e-2b9c-5c1e-9f43-1d2a7e6b5c10",
  "quantity": "30000.0000",
  "unit": "grams",
  "reason": "Invoice DDG-26-0917 from Delta Dry Goods Co. (read by the assistant, approved by the manager)"
}
```

- **Actor:** the development app has no sign-in, so use the restaurant's active
  manager (lowest user id). Label the route development-only, like the demo sales
  routes; the signed-in app needs real authorization later.
- `201` with the `InventoryReceiptResult` fields: `restaurant_id`,
  `ingredient_id`, `operation_id`, `movement_id`, `quantity_received`
  (4-place string), `unit`, `created_at`. A retry with the same key and body
  returns the original receipt (also `201`).
- `404` `{"detail": "Ingredient not found."}` (same text as the waste route).
- `409` `{"detail": {"code": "<code>"}}` for the service's rejection codes:
  `stock_not_initialized`, `unknown_stock`, `unit_mismatch`,
  `idempotency_conflict`, `reconciliation_failed`, `balance_out_of_range`,
  `actor_not_eligible`, `stock_ownership_inconsistent`,
  `receipt_history_inconsistent`.
- `422` for request validation (FastAPI default).

### 3b. Open the stock ledger in the demo setup

The takeaway demo loads balances but no ledger history, so every ingredient is
`uninitialized` and the receipt service correctly refuses (`stock_not_initialized`).
In `scripts/setup_takeaway_demo.py`, after balances are loaded, record an opening
for each restaurant's ingredients with `record_inventory_opening_batch`, at the
current `quantity_on_hand`, by that restaurant's manager, with deterministic
idempotency keys (e.g. `uuid5(<namespace>, "opening:<restaurant>:<ingredient>")`)
so re-running the setup is safe. This also makes the waste report and movement
history show real ledgers instead of "ledger unavailable".

**Done when:** on a freshly set-up database,
`POST .../restaurants/2/ingredients/<basmati id>/inventory/receipts` with
`30000.0000` grams returns `201`, and `GET .../restaurants/2/inventory` shows
the rice balance up by 30,000 g; the same request again returns the same
receipt and the balance doesn't change.

## Limits (say these in the demo)

- Development data and the development app only; no sign-in on these routes yet.
- The model reads; it never writes. Code converts units and checks the maths;
  the manager approves each line; the backend's receipt service writes.
- Units: weights (g, kg, lb, oz, including pack sizes like "bag 10 kg" or
  "case (6 x 1 kg)") convert automatically. Volumes (L, qt) and counts
  (bunch, can) need the manager to enter grams.
- No expenses, supplier records or prices are saved yet: stock only.
