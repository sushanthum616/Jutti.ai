# Inventory threshold update — read-only runtime readiness

Verified **October 10, 2026**. Milestone **#2A — Inventory Intelligence**;
project stage **Week 5**. Week labels describe the project plan, not calendar weeks.
Application base: `866e749`, after migration verification PR #105 merged.
Verification branch: `test/inventory-threshold-runtime-readiness`.

## Result

**Passed:** the existing low-stock read endpoint executed successfully against the
unchanged local synthetic demo after migration to `54e79c2ab610`.

Two real PostgreSQL-backed GET requests returned HTTP **200** and identical exact
responses. Each endpoint executed **one SELECT**. Before/after database snapshots
matched across all **24 application records**, **17 application tables**, **17 ID
sequences**, schema/catalog definitions and the Alembic revision.

This is local read readiness, not threshold-update execution, browser acceptance,
authentication or overall milestone completion. No data replacement, synthetic
history import, policy update, threshold command, stock operation or migration
was performed during this checkpoint.

## Existing implementation and teammate changes

The existing route, service, repository and calculator were reused without edits:

`GET /api/v1/restaurants/{restaurant_id}/inventory/low-stock`

It assesses saved stock against configured exact-unit thresholds using the approved
inclusive boundary: `quantity_on_hand <= threshold_quantity`. Unsupported query
parameters are rejected by the existing API. This live checkpoint used only the
normal positive read; existing tests cover the separate error/validation cases.

Main also includes the separate agent-service/frontend integration from PR #88
and the landing/sign-in preview from PR #104. Neither changed this backend route,
its persistence or the migration chain. The agent paired-service demonstration
remains pending. The sign-in page is explicitly unavailable: it does not implement
Cognito, tokens, sessions or API protection.

Existing restaurant mutation routes remain unauthenticated. That existing gap is
not repaired by a disabled sign-in page. New public inventory/lifecycle write
endpoints remain unexposed; this verification does not authorize public writes or
claim that every existing API is protected. PostgreSQL roles/membership and the
approved Cognito architecture remain unchanged.

## Target and read-only safeguards

The private verifier reused only the previously reviewed target and snapshot
helpers. It did not invoke their backup, restore, migration, cleanup or development
upgrade functions. It required the successful migration report, unchanged source
pins and an exact match to its retained final development snapshot before reads.

Checks pinned the existing healthy PostgreSQL 16 Docker service, loopback target,
effective connection peer and cluster identity. Environment database overrides
were rejected before a private process-only setting was supplied for application
import. Credentials and raw business records were not printed or committed.

Snapshot and request connections were configured for PostgreSQL **REPEATABLE READ**
and **READ ONLY**; `transaction_read_only` was verified on the server before access.
Connection, statement and lock timeouts were bounded. No other database clients were observed at the snapshot gates. Each
request received a fresh Session; explicit Session flush/commit attempts were
blocked, and instrumentation required SELECT-only endpoint SQL and one query.
Sessions/connections closed before the final independent snapshot.

The exact baseline comparison covers all rows and counts, columns/defaults,
constraints, indexes, functions/triggers, other catalog objects, sequence
ownership/default bindings and sequence states. Sequence consistency with maximum
IDs is inspected read-only. There was no `nextval`, `setval`, probe insert, writer
service, scratch fixture or temporary database creation.

## Recorded response

Restaurant `1` is the retained local synthetic demo. These identifiers are local
evidence, not portable mappings or client-authorized restaurant membership.

| Ingredient | ID | Saved quantity | Threshold | Unit | Status |
| --- | ---: | --- | --- | --- | --- |
| Rice | 1 | `5000.0000` | `5000.0000` | grams | `low_stock` |
| Chickpeas | 2 | `3000.0000` | absent | grams | `unconfigured` |
| Tomato | 3 | `2000.0000` | absent | grams | `unconfigured` |

All three ingredients remain active. Their saved stock timestamps are unchanged:
`2026-01-15T18:00:00Z`. Rice's threshold unit is exactly `grams`; the two absent
thresholds retain null quantity/unit fields. The response basis is
`saved_stock_and_configured_thresholds`.

Both complete responses matched independently specified historical demo facts,
including IDs, names, active flags, Decimal strings, nulls and timestamps. The
preflight exact database match established that those historical expected facts
still apply before the first request. No missing value was treated as zero.

The old timestamps do not establish fresh stock, demand, reorder advice or ledger
reconciliation. Stock-operation and movement tables remain empty. The preserved
Rice policy is still revision `1`; no update execution or additional audit evidence
was created.

## Verification evidence

- Fresh database-free API, calculator, schema and service tests:
  **257 passed in 2.02 seconds**.
- Two in-process GETs: **200 / 200**, identical expected bodies,
  **one SELECT per request**, distinct read-only Sessions.
- Fresh database snapshots before and after: exact match to each other and the
  retained post-migration checkpoint; revision `54e79c2ab610`, 24 application
  records, 17 tables and 17 sequences preserved.
- Existing Starlette/httpx and AnyIO deprecation warnings appeared in pytest.
  The live helper also emitted the existing Starlette/httpx import warning.
  No dependency was installed or changed; no functional failures occurred.

The two operational requests are not additional pytest tests. No full backend
suite was rerun on development. PR #105 PostgreSQL, ML and agent CI checks passed
before merge; those are separate CI evidence, not this local live run. PostgreSQL
scratch fixtures that create/reset records were never pointed at development.

Private helper and sanitized verification evidence are retained outside Git with
restricted permissions. Only this documentation file is part of the checkpoint.
The protected progress tracker is stale (Week 2/Milestone #1) and was left untouched;
current verified guidance places this work in Milestone #2A/Week 5.

## Transport boundary and handoff

Transport was **in-process FastAPI TestClient**. Only the exact `get_db` dependency
was overridden to supply controlled read-only Sessions against the verified live
PostgreSQL database. The route, response schema, service, repository and calculator
were real; response bodies were not mocked.

This does **not** verify normal `SessionLocal` configuration/wiring, an external
HTTP server, networking/CORS, a browser/frontend, authentication or the internal
threshold-update writer. Existing error, unknown-stock, inactive-ingredient and
retry/concurrency tests remain separate evidence; they were not simulated by
changing this demo.

Consumers may rely on the recorded local exact-unit read result while the target
and saved facts remain unchanged. Other environments need their own checks. The
current demo remains in place; Swagat dataset inspection, mapping, replacement,
import and retraining remain paused until explicit owner approval.

**Single recommended next task:** review this runtime-readiness checkpoint PR.
After its acceptance, coordinate the remaining low-stock frontend/agent consumer
verification with their owners; do not implement duplicate consumer code or
advance public writes based on this read-only result. Milestone #2A remains open.

## Sources

- [Migration verification](inventory-threshold-update-migration-verification.md).
- [Original synthetic demo facts](inventory-threshold-demo-verification.md).
- [Low-stock API contract](inventory-low-stock-api-contract.md).
- [Read route](../backend/app/api/inventory_low_stock.py).
- [Existing PostgreSQL HTTP tests](../backend/tests/test_inventory_low_stock_api_postgres.py).
- [Agent/frontend integration handoff](agent-dashboard-frontend-handoff.md).
- [Sign-in preview and backend boundaries](frontend-landing-auth-handoff.md).
