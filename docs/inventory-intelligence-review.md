# Inventory intelligence: teammate review and next frontend slice

Prepared September 29, 2026 against main `a8a58a6`, after pulling the merged
[shortage UI PR #52](https://github.com/sushanthum616/RestroPilot/pull/52).
Synchronized with main `8886b61` after the aligned ML dataset delivery merged.
This is a review packet, not a record of teammate approval. No meeting, message,
GitHub issue or milestone has been created by preparing it.

## What is ready to review

| Capability | Implemented frontend behavior | Evidence |
| --- | --- | --- |
| Saved inventory | Scoped names, units, balances, saved timestamps and explicit missing-record states | [Inventory verification](live-inventory-verification.md) |
| Completed sales | Explicit local dates; returned order count and exact captured-sales revenue | [Dashboard verification](live-dashboard-verification.md) |
| Estimated usage | Completed-order quantities expanded through current recipes; no deduction | [Consumption verification](live-consumption-verification.md) |
| Manual shortage preview | Explicit whole-item plan versus saved stock; distinct sufficient, shortage and unknown statuses | [Shortage verification](live-shortage-verification.md) |

At PR #52's final head, 244 frontend tests, 26 desktop/mobile browser tests and
both GitHub quality jobs passed. The reports distinguish intercepted fixtures
from real database/API/browser proof. These are recorded results, not tests rerun
by this documentation task. The live shortage proof used one synthetic restaurant
and one menu item; unknown/zero/sufficient cases also have controlled test coverage.

M1 was already accepted by the team according to the September 27 handoff.
The working inventory label is M2A; the original roadmap calls the broader work
M3. Neither numbering nor full inventory milestone acceptance is changed here.

## A repeatable review demonstration

Frontend owner operates the browser; backend/database owner confirms the target
and source records. Use the intended configured local environment and exact CORS
origin. Keep `VITE_DATA_MODE=demo` for the separate analytics screens; the four
live screens always use their real endpoints. Obtain IDs from returned records.

On this Mac, reuse [the retained demo restart instructions](live-dashboard-verification.md#restart-this-macs-local-demo).
The demo now uses revision `0278b1d6bd85`; do not reseed or rerun migrations simply
to restart it. Teammates use their own configured API and
[database runbook](database-operations.md), checking actual revision rather than
assuming its older historical checkpoint is current. Do not share private env files.

| Step | Browser action | Expected for the unchanged synthetic demo |
| --- | --- | --- |
| 1 | Open `/inventory/live`; select the returned synthetic restaurant. | Rice 5000.0000 g, Chickpeas 3000.0000 g, Tomato 2000.0000 g; show saved timestamps. |
| 2 | Open `/dashboard/live`; explicitly enter January 15, 2026 twice. | One completed order and USD 27.00; explain captured sale prices. |
| 3 | Open `/inventory/consumption`; enter the same date window and load. | Rice 400.0000 g, Chickpeas 200.0000 g, Tomato 100.0000 g, labelled current recipes. |
| 4 | Change both consumption dates to January 16 and load. | Genuine empty-period message; no fabricated ingredient zeros. |
| 5 | Open `/inventory/shortages`; add returned Rice Side and enter 60 whole units. | Required rice 6000.0000 g, saved 5000.0000 g, shortage 1000.0000 g. Explain that there is no reporting date or stock reservation. |
| 6 | Edit quantity to 61 before submitting again. | Previous preview disappears; no result is labelled for an obsolete plan. |
| 7 | Return to saved inventory. | Shared restaurant retained; Rice remains 5000.0000 g. Previewing did not deduct anything. |
| 8 | At 390 px, focus/scroll the result table and operate form controls by keyboard. | All columns remain available inside the panel; no page-wide horizontal overflow. |

These numbers are reference cases, not assertions about another team's dataset.
If records differ, record the actual source values and independent expected result;
do not alter data to force agreement. For failure/retry, use browser request
blocking in an isolated local session, unblock and retry; avoid stopping a shared
backend. Do not delete stock rows to demonstrate unknown stock. Use the controlled
browser/component tests for those cases and label them accordingly.

Open DevTools Network to inspect scoped requests and full responses. Only the
shortage calculation uses POST; it must not create orders, plans, reservations,
stock movements or purchases. Screenshots alone do not prove database preservation;
the verification reports include before/after snapshot evidence.

## Review record — awaiting people

Record the actual reviewer, date, observed evidence and decision when reviewed.
Do not tick these merely because an automated test or PR merge succeeded.

| Owner | Review requested | Decision / reviewer / date |
| --- | --- | --- |
| Frontend — Samir | Demonstrate controls, exact values, stale-result handling, accessibility and honest demo/live labels. | Pending |
| Backend/database — Sushant | Confirm contracts, source quantities, timezone, stock timestamp meaning and preview read-only behavior. | Pending |
| ML/data — Swagat | Review independent recipe examples and distinguish manual integer plans from fractional predictions. | Pending |
| AI/agents — Ronish | Confirm any future tools keep explicit scope/context, unknown stock and calculation evidence; no automatic purchases. | Pending |
| Project owner/team | Decide acceptance of this read-only consumer slice and separately assess remaining M2A/M3 gates. | Pending |

Review completion means each required reviewer records either acceptance or
specific follow-up tasks with an owner. A merge is code integration, not automatic
team acceptance or evidence that every milestone deliverable is complete.

## Recommended next implementation: live order reads

Frontend can start a small read-only order adapter task using existing registered
routes. It does not depend on implementing order completion, forecasts or agents.
Keep this separate from the synthetic `/orders` screen's richer contract.

1. Add strict adapters for
   `GET /api/v1/restaurants/{restaurant_id}/orders` and
   `GET /api/v1/restaurants/{restaurant_id}/orders/{order_id}/items`, using the
   [order contract](order-api-contract.md) and [item contract](order-item-api-contract.md).
   Reuse shared HTTP/cancellation behavior; validate scope and distinct row IDs.
2. Preserve lowercase saved statuses, all nullable fields, UTC instants, whole
   quantities and exact captured unit sale-price strings. Repeated menu items are
   separate lines, not duplicate errors. Do not reject legacy status/timestamp
   combinations just because a future lifecycle design proposes tighter rules.
3. Test empty lists, missing restaurant versus missing order, invalid/mismatched
   responses, 422/500, cancellation and retry. No demo data or zero-total fallback.
4. In the following UI step, show a selected restaurant's saved orders and load
   items only for the selected order. Cancel/clear old details on context changes.
   Menu names may come from the scoped menu read, labelled current names; missing
   names must remain explicit. Captured sale_price never becomes current menu price.
5. Validate on the real demo: the completed order includes two units at 11.50 and
   one at 4.00; compare the separate dashboard's USD 27.00 without inventing an
   official order total in React. Confirm the actual IDs from responses.

Acceptance for the adapter step: exact schemas and scoped request paths, preserved
prices/nullable fields, no client arithmetic or writes, all focused and existing
checks passing. Demonstrate the API responses and tests first; the subsequent
order UI requires its own component/browser and live evidence.

## Coordination and blocked extensions

- **Backend/database:** existing order/item reads have no server pagination,
  date/status filters, embedded names or totals. Confirm dataset/CORS for the live
  check; agree a new contract before presenting filtered server coverage or totals.
- **ML/data + backend:** the approved two-item synthetic dataset and offline
  evaluation are now delivered in [the aligned dataset report](ml-aligned-demo.md).
  [Forecast integration](ml-backend-handoff.md) still needs the HTTP contract,
  serving/history lifecycle, real-data coverage and forecast-to-plan policy.
  Do not round fractional predictions into the manual shortage plan automatically.
- **Backend/database:** [order completion](order-completion-design.md) is approved
  internal design; `backend/app/main.py` currently registers order reads, not a
  public completion endpoint. Other stock writers are internal services. Public
  authentication/authorization and write contracts must precede frontend controls.
- **AI/agents:** read-only tools and their evaluation remain teammate-owned. No
  assistant HTTP endpoint is registered in `backend/app/main.py`; the frontend
  scripted assistant must not be presented as integrated AI.

No deadlines are assigned without team capacity and deadline information. Keep
all related steps on their feature branch, commit completed checkpoints, and pull
merged main before the next new unit of work. `AGENTS.md` remains excluded.
