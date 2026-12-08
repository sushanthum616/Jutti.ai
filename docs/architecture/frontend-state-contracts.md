# Frontend state contracts - Phase A

Status: interface design only, December 8, 2026. No React files, API routes or
runtime flags change. These are the states later API/UI work must agree on;
constructing them does not establish a working POS connection.

Executable state names are in `backend/app/contracts/operations.py`. Financial,
inventory-application, incident and personal states stay independent. The API must
return only authorized restaurant facts; changing a selected restaurant in the
browser is not proof of access. Clear account-scoped data on sign-out/account
change and reject stale responses from the previous restaurant.

## Shared request behavior

Every form needs loading, denied, invalid-input, unavailable and interrupted-
response handling. A timeout after a write can mean the commit succeeded. Keep the
original command UUID and unchanged payload, check its saved status, then retry
that exact command when supported. Do not show a duplicate as a new successful
write or generate a new request key simply because confirmation was lost.

Display amounts as supplied by the money contract, with currency; quantities use
explicit units. Unknown stock is not zero. A source coverage/freshness label must
remain visible where stale data would change the manager's decision.

## POS connection

`ConnectionState` is DISCONNECTED, CONNECTING, CONNECTED, SYNCING, SYNC_FAILED or
RECONNECT_REQUIRED.

| State | Manager-facing behavior |
| --- | --- |
| DISCONNECTED | Explain permissions, show Connect if permitted |
| CONNECTING | Show provider handoff/pending confirmation; no claim that import started |
| CONNECTED | Show approved location, capabilities, coverage and latest sync |
| SYNCING | Show bounded progress; keep last successful data visibly dated |
| SYNC_FAILED | Show safe failure code/next step and retry only if permitted |
| RECONNECT_REQUIRED | Explain revoked/expired connection; offer fresh authorization |

A connection may support orders without ingredient inventory, recipes or webhooks.
Show unsupported capabilities explicitly. Neither tokens nor authorization codes
are included in the display contract. Refresh/callback results from an older
connection generation are discarded by the server, not accepted as reconnection.
Every connection transition also requires its current state_version. This fences
old sync results after a retry within the same generation; the browser must not
replace newer progress with an old run result. These server-controlled versions
are concurrency preconditions, not authorization.
Import review separates imported records from missing recipes, opening stock,
thresholds and conversions; do not invent a readiness percentage.

## Inventory setup and stock

`InventoryFrontendState` includes CONFIGURED, MISSING_CATEGORY,
MISSING_CONVERSION, LOW_STOCK, UNKNOWN_STOCK, THRESHOLD_UNCONFIGURED and INACTIVE.
These are facets, not mutually exclusive claims: an item can be categorized and
still low; a low-stock row can also need an optional purchase conversion.

- CONFIGURED: the required setup for the requested action is valid.
- MISSING_CATEGORY: offer category setup without removing historic item records.
- MISSING_CONVERSION: explain the exact package/ingredient factor needed; do not
  guess box weight or treat count as mass.
- LOW_STOCK: use the existing inclusive threshold classification and offer stock
  update/history actions.
- UNKNOWN_STOCK: say that stock is not recorded or cannot currently be established;
  do not replace it with zero or a confident shortage.
- THRESHOLD_UNCONFIGURED: offer threshold setup; this is not a low-stock finding.
- INACTIVE: show archive status and block unsupported new operations.

Display entered quantity/unit and normalized quantity together in the confirmation
for converted entries. A historical conversion version is evidence, not permission
to change the ingredient's canonical unit.

## Notifications and inbox

Show both condition state OPEN/RESOLVED and personal state UNREAD/READ/
ACKNOWLEDGED/SNOOZED. Reading, acknowledging or snoozing does not fix stock.
Show snooze expiry. An episode closed because configuration was removed or an
ingredient became inactive must not claim stock recovered. If current stock is
unknown, show that uncertainty even when an earlier low-stock episode remains open.

Use `InboxKind` and `InboxAction` as finite codes. The six condition kinds are
low stock, sale review, POS connection issue, POS sync failure, waste follow-up and
inventory setup. Resolve action codes using known app routes and scoped resource
IDs; never render a provider-supplied action URL. Empty inbox is distinct from
failed inbox loading. One alert may be shared across permitted managers while
read/acknowledgement is personal.

## Sales and reconciliation

`reconciliation_frontend_state(record)` maps PENDING to PENDING, MISSING to
NEEDS_REVIEW, and MATCHED/MANUALLY_RECORDED/COMPLIMENTARY/VOIDED/REVIEWED to
RESOLVED. Preserve the detailed backend state in the UI. Resolved means the
financial review classification is resolved, not that ingredients were returned
or every inventory task succeeded.

- PENDING: wait for coverage, grace or complete payment evidence. Explain partial
  payments/split checks without calling the sale absent.
- NEEDS_REVIEW: neutral wording, such as "Sale needs review". Show completed
  activity reference, coverage and permitted resolution actions.
- RESOLVED: show who reviewed it, when, the saved business reference and the reason.

Also show `InventoryEffect` independently: PENDING_SETUP, APPLIED, NEEDS_REVIEW or
NOT_APPLICABLE. A real manual sale remains recorded even if stock application is
pending. Show a setup/review task instead of claiming inventory changed. A late
POS match links existing evidence; it must not show a second sale or stock
consumption. A complimentary or void resolution is not a physical stock return.

## Waste quick action

`WasteFrontendState` is IDLE, RECORDING, SUCCEEDED, INVALID_UNIT,
INSUFFICIENT_STOCK, DUPLICATE_REPLAY, UNCERTAIN or UNAVAILABLE.

| State | Manager-facing behavior |
| --- | --- |
| IDLE | Choose ingredient, amount/unit, reason, occurrence time and optional note |
| RECORDING | Show pending state; retain exact command and input |
| SUCCEEDED | Show saved operation/history reference and normalized amount |
| INVALID_UNIT | Explain missing/invalid conversion; do not silently convert |
| INSUFFICIENT_STOCK | Keep input, show supported refusal; never invent negative stock |
| DUPLICATE_REPLAY | Show the original saved receipt, not a second deduction |
| UNCERTAIN | Say confirmation was interrupted; check the original command |
| UNAVAILABLE | Explain service unavailability without claiming no save occurred |

Place Record Waste on the item/history/inbox surfaces and use the existing mobile
sheet/form conventions. Avoid a five-page path for a daily action. Historical
waste is immutable; a correction links a supported reversal or adjustment.

## Later acceptance checks

Tests must cover desktop/phone layouts, keyboard/focus, readable units, invalid
conversions, foreign-restaurant denial, stale requests, interrupted saves and all
states above. Backend and browser tests must agree on exact response contracts.
Phase A's pure tests do not replace those later integration/browser checks.
