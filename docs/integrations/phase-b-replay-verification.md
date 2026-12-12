# Phase B: in-memory replay verification

Status: pure offline harness. No importer, database, worker, synchronization job,
financial reporting or inventory operation is implemented. API:
`PreviewVerificationSession(query)`, `accept(page, supplied_cursor=None)`,
`checkpoint()` and `from_checkpoint(query, checkpoint)`.

## Normalized boundary

The harness receives only the provider-neutral AdapterPage, revalidates it and uses
Phase A object/revision/delivery identities. It never sees Square DTOs, credentials,
provider headers, GraphQL errors or raw bodies. A receipt contains counts and
completion only. Current records are normalized facts for inspection, not orders
created in RestroPilot. Partial/full refunds and voids remain independent source
facts; they never trigger revenue adjustments or stock returns here.

## Atomic acceptance

For a new page, validate all records, query/source scope, update window, complete
order bundles, currencies, source revisions, event identity and cursor sequence
before changing accepted state. Stage changes in local copies and use one local
commit point. Any invalid final record, contradictory revision, changed event body,
looping cursor or capacity refusal leaves current facts, evidence and continuation
unchanged. Provider partial errors must fail in the adapter before producing a page.

Repeated exact pages return a replay receipt without advancing the continuation or
changing records/history. A new delivery event for that same page may add only its
private dedupe evidence. Reusing that event ID for different normalized facts is a
conflict. A different page/event carrying the same source revision is still an
object replay, not another accepted order, sale or stock effect.

The session is bounded to 10,000 known object identities, 1,000 pages, 1,000 event
identities and 30,000 accepted revision-history references. No unbounded payload
archive exists. These are verification limits, not production workload claims.

## Complete order snapshots

Order pages must include each complete parent order and its returned line set.
When a parent revision advances, remove lines absent from its new complete snapshot
from the CURRENT preview projection only; retain their latest source evidence and
accepted-history references. This does not delete business records or audit history.
A stale parent cannot restore a removed line or overwrite a newer parent. A current
parent cannot contain stale line evidence or a child source update after the parent
snapshot. An unchanged parent revision with a changed line set is a conflict.

No child update time/version is synthesized from the parent. The adapter must supply
proven source facts; independently unchanged line evidence may remain unchanged
within a newer complete snapshot. Exact provider-specific revision semantics remain
a schema/adapter verification requirement.

## Continuation and restart

A query key binds restaurant/provider/environment/merchant/location, operation,
window, page size, features, profile and source generation. The first accepted
source_snapshot_key is fenced across all subsequent pages and checkpoint restore.
For simulator data it identifies the authored fixture plus visibility cutoff. This
is adapter evidence, not a claim that Square offers a frozen database snapshot.

PrivateCursor keeps its opaque value out of repr and serialization. The verifier
stores token digests and checks expected page positions, repeated values, loops,
changed windows/profiles/generations and conflicting repeated pages. Completion is
set only after the last valid page; it is not provider coverage proof for production
missing-sale detection.

VerificationCheckpoint is a private same-process Python snapshot. It contains only
normalized evidence, private continuation and consistency digests; its repr reveals
no contents. Restore revalidates scope, records, current order bundles, snapshot key,
page chain and integrity. It is NOT an HTTP credential, authenticated signature,
durable checkpoint, encrypted storage or proof of complete provider history. Do not
accept checkpoints from a browser or deserialize them from untrusted data. A future
persistent worker requires a separately reviewed storage/lease/authorization design.

## Failure isolation

Adapter errors expose a fixed code only; no raw provider error or rejected value is
attached. Tests cover malformed final records, changed events/revisions, stale
snapshots, line removal, private restart, changed query/snapshot, repeated cursors,
refund/void facts and no network/domain-service imports. The simulator pipeline test
interrupts page two, preserves the original checkpoint and resumes with the same
source snapshot after a private in-memory restart.
