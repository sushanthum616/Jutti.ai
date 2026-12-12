# Phase B offline adapter foundation

Base: main 916cafca87737666e9eb79edcde9cf95904c25e9. No Phase A file or history
is changed. This packet records a bounded offline delivery, NOT full Phase B
completion. Square mapping/schema verification remains pending; Phase C is not started.

## Boundary

`app.integrations.pos.boundary.PosReadAdapter` exposes get_capabilities and read_page.
ReadQuery binds restaurant/provider/environment/merchant/location, a source-update
window (half-open, max 31 days), operation, page size, source generation, profile and
optional feature set. There is no universal OAuth implementation. Authentication
is provider-specific and no credential source is implemented in this delivery.

AdapterPage carries Phase A concrete records, complete order snapshot IDs, source
snapshot key, page number and a private continuation. No Square DTO reaches the
verification harness. All records are revalidated using Phase A parsers, scope,
window and order-bundle checks. Every order page contains whole parent/line snapshots,
not an implicit partial array. Cursor values are excluded from repr/serialization.

The labelled simulator reads only the sanitized RestroPilot fixture, using provider
simulator/environment simulated. SquarePosAdapter declares reads UNVERIFIED and
payments/refunds/inventory/webhooks UNSUPPORTED for this slice; it has no network,
query builder, credential argument or manifest switch that enables access. Its
SCHEMA_MISMATCH refusal is intentional, not a fake connected integration.

## Verification harness only

The preview session validates the complete page and stages revision/event changes
before accepting records or a checkpoint. Replay uses Phase A object/revision and
delivery identities. Source scope/window/profile/generation/snapshot and cursor
chain remain bound. Removed lines are retired from the current preview snapshot,
not deleted from restaurant history. Restart tests use a private in-memory checkpoint;
there is no durable worker, database checkpoint, public endpoint or production sync.

No integration module imports models, repositories, operational services, database
engines or network clients. No accepted order calls completion or changes stock,
finance reports, purchases or waste. No routes or app startup imports were added.

## Evidence levels

| Level | Meaning |
| --- | --- |
| DOCUMENTED BY SQUARE | Public docs confirm query-only GraphQL, Sandbox endpoint, selected fields, example query fields, cursors and partial errors |
| VERIFIED BY RESTROPILOT | Pure simulator/Phase A adaptation, typed boundaries, replay/error/privacy tests and no-effect isolation |
| NOT YET VERIFIED | Current authenticated Square schema, exact runnable projection, actual scopes/token, response mapping, revisions, nullability and Sandbox pagination |

The simulator fixture must not become an invented Square response. No Square raw
operational fixture or runnable guessed query is shipped. No production provider is
supported by this work. See phase-b-square-projection.md and phase-b-square-prerequisites.md.
