# Frontend capstone demonstrations

## Current live review — September 29, 2026

Start with [the inventory intelligence review walkthrough](inventory-intelligence-review.md#a-repeatable-review-demonstration).
It covers real saved inventory, completed-sales summary, current-recipe usage and
manual shortage preview, with source-value checks and a pending teammate review
record.

These four screens have recorded live verification; the sections below retain
the earlier synthetic presentation and original inventory checklist. Forecast,
finance, menu analytics and assistant views remain demos. A manual shortage plan
is not an ML forecast, and a successful preview does not deduct stock.

## Historical synthetic five-minute walkthrough

Start in demo mode. Say: “This is the frontend checkpoint. Business screens use
synthetic fixtures; the assistant is scripted. The backend connection screen uses
the real restaurant/inventory contract.” Do not claim live AI or trained model
accuracy from sample values.

1. **Overview (45 sec):** show revenue, orders, operating profit, food cost.
   Switch 7 days to 30 days and Revenue to Orders. Expand chart data. Export CSV.
2. **Inventory (45 sec):** select Needs attention, open Mozzarella, inspect stock
   and projected shortage. Switch to Usage & waste, search for an absent item to
   demonstrate the empty state, then clear the filter.
3. **Finance + menu (45 sec):** explain revenue → food cost → gross profit →
   operating expenses → operating profit. Open a menu dish and show contribution
   margin and its recipe. Explain calculations belong to backend services.
4. **Forecast (45 sec):** compare last week and predictions. Point out lower/upper
   estimates, model version, baseline MAE and evaluation period. Clearly call the
   displayed evaluation numbers illustrative. Review the ingredient prep list.
5. **Assistant (60 sec):** ask “Are we prepared for Saturday?” Inspect forecast and
   inventory evidence. Approve opens a confirmation; cancel it, then Modify the
   quantity with a note and confirm. Explain that the demo records intent only.
6. **Connection (30 sec, optional):** with the actual backend running and seeded,
   click Test connection, select a restaurant, and inspect exact balances. If the
backend is not available, demonstrate the honest error/retry state instead.
7. **Technical handoff (30 sec):** show feature folders, shared client, Zod schemas,
   automated checks, and `frontend-handoff.md`. Explain pending backend endpoints.

## Manual acceptance checklist

- [ ] Desktop at 1440 px and mobile at 390 px show all navigation and no page overflow.
- [ ] Tables scroll within their panels on mobile; menu controls remain usable.
- [ ] Keyboard focus is visible; dialogs trap focus, close with Escape, and restore focus.
- [ ] CSV exports match the selected filters/period and download successfully.
- [ ] Chart tooltips and chart-data tables expose the same source values.
- [ ] Assistant modification validates quantity and requires a note.
- [ ] No recommendation executes without explicit confirmation.
- [ ] Backend connection shows real records from the intended local database.
- [ ] Errors are never displayed as zero balances or empty successful results.
- [ ] No secrets, private data, or generated dependency folders enter the PR.

## Original live inventory integration checklist (historical)

This checklist was written before live verification. Its original pending state
is superseded by [the inventory report](live-inventory-verification.md) and the
[current review packet](inventory-intelligence-review.md). Agree the intended local API/database with
the backend owner before using it; no schema change or operational write is needed.

1. Confirm backend startup, an intended restaurant/dataset, and CORS for the exact
   frontend origin. Keep frontend `VITE_DATA_MODE=demo`; live inventory uses the
   real API independently. Configure only the public `VITE_API_BASE_URL` and restart
   Vite if it changes.
2. Open **Live inventory** at `/inventory/live`. Select an ID returned by the
   restaurant list. Verify the browser requests only that restaurant's ingredients
   and inventory, and compare displayed names, units, active state and exact
   quantities with the returned records. An unchanged approved seed has Rice
   `5000.0000`, Chickpeas `3000.0000`, Tomato `2000.0000` grams; confirm the actual
   data rather than assuming the seed or ID `1` exists.
3. Search by name and ID, clear search and refresh. Verify timestamps include the
   selected restaurant's timezone. Navigate from Backend connection to Live
   inventory and confirm the selection carries over; a full reload clears it.
4. Use approved test data or mocked tests for zero/missing balance, inactive
   ingredient, duplicate name and missing-detail cases. Do not corrupt the real
   dataset to manufacture them. Missing balances must read “Not recorded”.
5. Simulate an unavailable API in a controlled local session. Confirm visible
   error/retry, with no fixture fallback or successful empty list. Switch
   restaurants while a request is pending and verify old results never reappear.
6. Record frontend/API commit identifiers, tested origin, dataset/date, viewport,
   expected/observed values and results. Label mocked versus real-DB evidence.
   Screenshots alone do not prove database persistence or CORS correctness.
