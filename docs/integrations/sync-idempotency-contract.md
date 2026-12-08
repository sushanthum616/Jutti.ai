# POS sync identity and replay contract

Status: Phase A pure identities/decisions only; no importer or worker. Executable:
`backend/app/contracts/pos.py`; operational states: `operations.py`.

## Object, revision and delivery identity

Object identity is the tuple restaurant_id, provider, environment, external merchant,
external location, object kind, parent object (order lines), fact subtype (refund
versus void), external object ID. The deterministic SHA-256 key hashes canonical
JSON of this tuple. Restaurant and environment are essential even if remote IDs
look globally unique. A line UID is scoped to its order. A refund/void namespace
cannot collide merely because a provider reuses an ID.

Revision evidence includes provider version (explicitly null if unavailable), source
updated time and optional comparable numeric sequence. Content digests use only
validated normalized business fields, excluding revision metadata; decimal
representations and timestamps normalize before hashing. No raw provider body hash
or payload archive is required.

`assess_revision` returns FIRST_IMPORT, EXACT_REPLAY, REVISED,
ADVANCED_NO_EFFECT or STALE. Same revision with changed content is a conflict;
unproven ordering is refused. Changing between sequence-based/time-only or versioned/unversioned ordering requires a separate reviewed source-mode migration, not automatic fallback. A newer revision with identical facts advances source
metadata without another revenue/order/stock effect. Digests are not database
uniqueness or exactly-once execution by themselves.

A delivery key uses restaurant/provider/environment/merchant/location plus provider
event ID. Repeated event IDs with different normalized facts need a conflict alert.
Delivery dedupe does not replace object/revision dedupe: polling and different events
can carry the same record. Webhook bodies are prohibited until that event's upstream
schema is reviewed; signature verification is provider-specific future code.

## Required behavior

| Situation | Contract / later persistence rule |
| --- | --- |
| First import | One source mapping and accepted revision; stage/projection only when compatible |
| Exact replay / repeated page | Return existing evidence; unique identities prevent duplicate business effects |
| Revised order | Preserve new source revision and recompute the authorized projection; not another sale |
| Cancelled order | Preserve cancellation revision; no implicit physical stock restoration |
| Late arriving record | Use source occurrence/business time, not import time; old revision cannot overwrite newer accepted facts |
| Refund | Separate immutable correction identity and source revision; do not subtract it again on replay |
| Partial refund | Track cumulative accepted correction/financial state; retain original sale, never negative remaining value |
| Split payments | Exact order/check references and scoped allocations; match only confirmed allocations covering the amount |
| Duplicate webhook | Deduplicate delivery then object/revision; acknowledge only according to durable processing policy |
| Interrupted sync | Do not advance the checkpoint ahead of committed facts; retain pending durable work |
| Restarted sync | Resume the same query/window contract; safely reread an overlap; don't turn partial coverage into complete coverage |

## Coverage and jobs

Persist fixed query/window/schema contract, pagination position, source cutoff,
connection generation and run/lease identity. Checkpoint and accepted page facts
commit together; last attempted and last successful sync remain different values.
SyncMetadata forbids claiming complete coverage for an error, unfinished run or
future window. A coverage boolean is trusted adapter evidence, not a browser claim
or proof that offline source records have already uploaded.

No partial totals on capacity/timeouts; mark partial sync and expose a safe code.
Use bounded retries/backoff and respect provider Retry-After. Provider-specific late
upload guarantees need a recovery overlap/window before missing-sale decisions.
A webhook can arrive out of order; fetch an approved authoritative projection if
needed. Do not request a prohibited full object just to confirm a safe event.

Disconnect increments the connection generation, stops scheduling and fences queued
or in-flight work. A later token refresh cannot restore the disconnected connection.
Revocation, disconnect and imported-data deletion are distinct audited commands.
Credentials/cursors never enter response DTOs, public logs or source facts. Store
only protected server-side cursor state; SyncMetadata carries an opaque checkpoint
reference, not the provider cursor or token itself.

## Projection boundaries

Fractional source quantities stay Decimal facts. Legacy OrderItem integer quantities
and two-decimal prices cannot be widened/coerced incidentally. `legacy_line_projection_allowed`
is a conservative staging check, not proof of menu/recipe mapping or authorization.
Unsupported facts remain visible as setup/review requirements; no fabricated data.
