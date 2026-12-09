# Phase B labelled POS simulator

Status: implemented offline fixture reader, not a Square or production provider.
No routes, SQL models, migrations, workers, live sync, credential handling or domain
mutation are added. The adapter imports only Phase A contracts and the neutral
Phase B boundary. This module never calls inventory or financial services.

## Interface and fixture identity

`SimulatorPosAdapter(fixture, visible_at=aware_timestamp)` implements
`PosReadAdapter.get_capabilities()` and `read_page(query, cursor=None)`.
`from_fixture(path, visible_at=...)` reads a bounded local RestroPilot-authored JSON
fixture. The required header is `restropilot-simulator-fixture-v1` and the label is
`RESTROPILOT SANITIZED SIMULATOR - NOT A POS PROVIDER`. Provider/environment must
be `simulator` / `simulated`; it cannot impersonate Square.

The fixed profile is `simulator-v1`. Source scope and source_generation must match
the fixture. Fixture records are normalized Phase A records, not copied raw POS
responses. Construction validates every record and keeps typed normalized facts.
Unknown or prohibited fields cause a safe rejection with no retained error body.
A malformed final fixture record does not expose an earlier successful page.

Locations, catalog/menu/modifiers, orders/lines, transaction facts and correction
facts have explicit fixture capabilities. Inventory, webhooks and incremental sync
are unsupported: pagination/window verification is not a real sync worker.
`unsupported_operations` simulates missing provider capabilities. Financial fact
operations require their Phase A feature flags. Catalog modifier records are omitted
when the optional modifiers feature is not requested. No prices are silently added.

## Read window, pages and snapshot binding

The half-open window filters source_updated_at. `visible_at` separately controls
when a delayed fixture entry becomes available. It is explicit trusted test time,
not `now()` or a fabricated provider source timestamp. A new visibility time starts
a new source snapshot; old continuations cannot resume it.

Pages contain whole entry groups. An order group contains one root order and all
of that snapshot's lines, with the same explicitly simulated revision. The adapter
never splits that group. Page packing stops before a repeated source object or a
changed event ID, so revisions and exact repeated deliveries remain separate pages.
An order's unchanged root fields may produce ADVANCED_NO_EFFECT while a changed
line is REVISED; neither classification means a new sale or stock deduction.

The private continuation is bound to the full query key, normalized fixture digest,
visibility time and page number. Its value is excluded from repr/JSON. Every page
also includes source_snapshot_key, a digest of fixture identity and visibility.
Changing data or visibility changes that key. Transient failure rules do not change
source identity, so a recovered reader can continue an interrupted page sequence.
This is internal in-memory verification state, not a durable checkpoint or a client
authorization credential. The verification harness must validate expected cursor,
query and snapshot and accept a whole page atomically.

## Included scenarios

The sanitized fixture covers:
- First completed order and exact duplicated page/event.
- Newer order snapshot with changed quantity and a fractional additional line.
- Cancellation with an explicitly absent line from the newer complete snapshot.
- Historical creation date with later source update and delayed visibility.
- Transaction status facts without card/customer data.
- A partial refund of 200 minor units and a distinct remaining refund of 1000,
  together totaling the original 1200; neither is applied to live reports.
- A separate void fact; no automatic stock return.

`replay_page(query, page_number)` deliberately repeats delivery for tests; it is
not an HTTP operation. `failures` injects finite safe codes by operation/page,
including AUTH_FAILED, TIMEOUT, RATE_LIMITED, PARTIAL_RESPONSE and INVALID_RESPONSE.
No arbitrary provider message/header/response is stored in an error. On recovery,
create a new reader with the same source fixture and transient failure removed.

## Verification

`backend/tests/test_phase_b_simulator.py` checks protocol compatibility, labels,
scoping, exact replay/revision semantics, whole snapshots, pagination, visibility,
source snapshot keys, private cursors, resume after error, optional capabilities,
malformed/prohibited/unknown fields and safe failures. Tests run without a POS
account, database or network. These tests prove the simulator contract only; they
do not prove Square's current schema or authenticated Sandbox behavior.
