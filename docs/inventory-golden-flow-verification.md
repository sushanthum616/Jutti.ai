# Inventory golden-flow verification

Verified: October 9, 2026
Owner: Sushant Humagain — Backend / Database
Branch: `test/inventory-golden-flow`
Application base: `8c436436d6afe6acc4817973a81812006fcef252`
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.

## Result and scope

A single integration scenario links existing trusted internal opening, order
completion, waste and non-order reversal services to the real FastAPI movement
history and recorded-waste reads, using PostgreSQL and synthetic records.
The test calls the actual routes through TestClient with a scratch-bound session
factory; responses and business services are not mocked or intercepted.

This is backend integration evidence, not a browser, frontend, agent or
authentication acceptance check. It does not complete the overall inventory
milestone or replace the existing focused failure, rollback and concurrency tests.

Implementation: [golden-flow test](../backend/tests/test_inventory_golden_flow_postgres.py).

## Independent expected values

The fixture prepares an open order with two Rice and Chickpea Bowls at
`12.00` each and one Rice Side at `4.00`: captured sale total `28.00`.
This is distinct from the legacy completed order retained by the seed fixture.

All ingredient quantities below are exact decimal **grams**.

| Step | Rice | Chickpeas | Tomato |
| --- | --- | --- | --- |
| Saved balances before opening | 5000.0000 | 3000.0000 | 2000.0000 |
| Three trusted openings | 5000.0000 | 3000.0000 | 2000.0000 |
| Complete the open order | 4600.0000 | 2800.0000 | 1900.0000 |
| Record Rice waste | 4474.7500 | 2800.0000 | 1900.0000 |
| Reverse that waste | 4600.0000 | 2800.0000 | 1900.0000 |

Completion records deltas of `-400.0000`, `-200.0000`, and `-100.0000`.
Waste records `-125.2500` for Rice; its reversal records `+125.2500`.

The final ledger contains **six operations and eight movements**:
three openings, one completion with three ingredient movements, one waste and
one reversal. IDs are discovered from saved results, not assumed contiguous.

## Assertions exercised

- Before openings, saved balances remain `uninitialized`: history is empty and
  reported gross waste is null, rather than zero.
- Openings add evidence without changing any saved balance row or timestamp.
  After subsequent writes, unaffected ingredient rows remain exactly unchanged.
- After initialization and every stock change, both HTTP reads return the expected
  scope, exact units/quantities, timestamps, evidence references and current
  reconciliation. All three ingredient ledgers reconcile with difference
  `0.0000`.
- Order lines, captured sale prices, original attribution, unrelated records and
  previously recorded operation/movement evidence remain unchanged.
- Completion retries immediately and after waste/reversal return the original
  result without applying consumption again. Waste retries immediately and after
  reversal likewise return the original result. Reversal is retried immediately.
  Every matching retry preserves all business rows.
- The waste report uses the original waste's saved timestamp converted to the
  restaurant's stored timezone. It reports gross `125.2500`, one qualifying
  original waste entry and, after correction, one reversed qualifying entry.
  Reversal does not net gross waste to zero. Other initialized ingredients report
  known zero waste, distinct from their pre-opening null state.
- Each GET runs in a read-only, repeatable-read transaction. SQL capture admits
  only reads and the read-only setting; flush/commit are prohibited. All business
  rows and sequence values are unchanged after the request, and pooled
  connections are returned. Configured CORS is also verified.

Write retries may advance PostgreSQL sequences during conflict claims; the test
does not promise unchanged sequences for those writes. Read requests do promise
unchanged sequences. Recorded timestamps do not establish physical event or
commit chronology. The fixed waste period follows the original waste, including
if execution crosses a local midnight.

## Isolation and development preservation

Tests used one owned local database:
`restropilot_seed_test_e9f75c3d65934ce8`.

Existing migrations were applied there to head `9eaf31c8d742`; inspection
confirmed **17 application tables plus `alembic_version`**. The stronger
local psycopg/loopback/scratch-name/no-query-override guard completes before the
reused fixture may seed. The fixture additionally verifies migration head,
metadata table parity and an empty application schema before synthetic setup.

The normal development database was snapshotted read-only before testing.
The private runner compares exact per-table row hashes/counts, schema fingerprint,
revision and every public sequence's value/called state afterward. No development
seed, opening, stock write, migration, reset, downgrade or threshold command is
part of this task. Private logs and state fingerprints remain outside Git; no
database URL or credentials are recorded here.

After all tests, the owned temporary database was successfully deleted.
Development preservation checks passed: **24 application records across 17
application tables** remained unchanged, as did the `alembic_version` record,
schema and sequences. Development head remains `9eaf31c8d742`.
This is exact stored-record preservation, not only a count comparison.

## Verification results

| Run | Result |
| --- | --- |
| Golden flow + completion/history/waste/reversal PostgreSQL regressions | **208 passed**, zero failures/errors/skips; 101.04 s |
| Full backend suite, including the new scenario | **4,424 passed**, zero failures/errors/skips; 272.64 s |
| Golden-flow rerun after Astra's preservation-assertion correction | **1 passed**, zero failures/errors/skips; 5.42 s |

The full suite ran before the final test-only assertion strengthening.
The one affected test was rerun afterward; application code and the other tests
were unchanged. The strengthened assertions passed.

From `backend/`, with `DATABASE_URL` and `RESTROPILOT_TEST_DATABASE_URL`
both privately set to the same owned, empty migrated scratch database:

```bash
python -B -m pytest -p no:cacheprovider \
  tests/test_inventory_golden_flow_postgres.py \
  tests/test_order_completion_postgres.py \
  tests/test_inventory_movement_history_postgres.py \
  tests/test_inventory_waste_report_postgres.py \
  tests/test_inventory_waste_postgres.py \
  tests/test_inventory_reversal_postgres.py -q --tb=short

python -B -m pytest -p no:cacheprovider tests -q --tb=short
```

The private runner uses the existing backend virtual environment and saves
JUnit reports outside the repository. Do not point these opted-in fixtures at a
development/shared database or a database containing application records.

Two existing dependency warnings were reported: Starlette's httpx TestClient
deprecation and AnyIO's BlockingPortal alias deprecation. No dependency changes
were made.

Astra reviewed the plan and final source. Its required correction strengthened
opening and unaffected-ingredient timestamp preservation checks; the corrected
scenario was rerun. Final Astra review confirmed the correction and found no
remaining blockers. The architect reviewed source/documentation; execution evidence was supplied by the
primary agent.

These are this checkpoint's results. Earlier handoffs' 4,274 / 4,423 full-suite
counts remain historical evidence, not the current run.

## Boundaries and next task

This scenario does not expose public lifecycle/stock writes, implement Cognito,
activate the development ledger, reverse completed-order consumption, prove a
reversal retry after a later stock write, or establish real browser/agent use.

Consumer acceptance for low-stock and audit reads remains separately tracked in
the [inventory audit handoff](inventory-audit-handoff.md) and
[low-stock handoff](inventory-low-stock-handoff.md). Their deferred work remains
deferred; passing this backend scenario does not imply team acceptance.

**Recommended next task:** review this test/documentation pull request and its
PostgreSQL CI result before selecting another backend slice from the existing
milestone plan.
