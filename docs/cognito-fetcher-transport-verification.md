# Cognito JWKS fetcher: controlled TLS verification

**Result: passed for the isolated fixture scope below.** Not live Cognito or HTTP
authentication acceptance.

Verified October 18, 2026, America/Los_Angeles.
Owner: Sushant Humagain — Backend / Database.
Milestone: **#2A — Inventory Intelligence**, project stage **Week 5**.
Branch: `test/cognito-jwks-fetcher-transport`; base main `0eabcc4` after PR #121.

## 1. Authorization and unchanged scope

The owner explicitly approved the [two-file controlled verification plan](https://github.com/sushanthum616/RestroPilot/blob/bfc54e8078aad3d6222a3820f073e463f2a19ff6/docs/cognito-fetcher-transport-verification-plan.md).
The proposal remains on its separate preserved branch; this test branch is based
directly on main and does not include that documentation commit.

Only [the new controlled test module](../backend/tests/test_cognito_jwks_http_transport.py)
and this report are added. No application, dependency, model, migration,
configuration, route, dataset, frontend, ML or agent code changes. The original
backup checkout and protected progress/presentation files were not edited.

The real [HttpxJwksFetcher](../backend/app/core/cognito_jwks_http.py) is exercised;
the older experiment's separate fetch helper is not. Its [historical report](cognito-jwks-transport-verification.md)
and 17 test cases remain unchanged and were excluded from these runs.

## 2. Environment and isolation

Existing Python 3.12.3, HTTPX 0.28.1, httpcore 1.0.9, cryptography 50.0.2,
PyJWT 2.15.1, pytest 9.1.1 and OpenSSL 3.0.13. No packages were installed or upgraded.

- Request URL, issuer hostname, port 443, JWKS path, Host and TLS SNI remain the
  configured values of a synthetic issuer profile. No real pool/client is selected.
- **Test-only connection routing**, not ordinary DNS: exact hostname/443 resolution
  returns one fixture-owned ephemeral `127.0.0.1` port. It never invokes system or
  public DNS. Actual socket connections reject every other address/port. Forbidden
  attempts are recorded so sanitized fetcher errors cannot hide them.
- A generated CA and DNS-SAN certificates provide explicit test trust through the
  private transport-builder seam. The real HTTPX transport keeps certificate and
  hostname verification enabled, `trust_env=False`, zero retries and no proxy.
  This substitution proves local TLS enforcement, not the production CA bundle or
  AWS connectivity. No machine trust/security settings changed.
- Independent boundary patches stay installed through all fixture teardown. A
  failed shutdown retains restrictions and stops the bounded run. No such failure
  occurred. Guard self-tests consumed only their expected blocked attempts;
  unexpected connection/database attempts would stop verification.
- CA private keys remain in memory; required leaf-key files use private directories
  and permissions outside Git. Fixtures assert their removal after all listener
  and handler threads stop/join. Matching temporary directories numbered **0 before
  and 0 after** all runs; no test server was retained.
- The new module blocks SQLAlchemy Engine connection paths. No PostgreSQL service,
  AWS/public endpoint, external DNS, real identity or application server was used.

## 3. Observed adapter behavior

| Case | Actual result and limitation |
| --- | --- |
| Valid TLS/JWKS and signed token | Real fetcher/provider/verifier accepted an in-memory synthetic signed token after complete key validation. Fixture observed exact JWKS path, Host and SNI. Not browser login or live Cognito evidence. |
| Untrusted CA / wrong hostname | Both failed at the observed SSL certificate-verification boundary and became sanitized unavailable outcomes. No HTTP request reached the handler. Verification was never disabled. |
| Redirect / 503 | Relative and unowned-host redirects, plus 503, failed closed. Exactly one resolution, socket connection and original request occurred; no redirect target or retry was attempted. |
| Response boundaries | Actual HTTP parser/stream path rejected non-identity encoding, excessive declared size, chunked overflow and truncated body. Empty/exact-cap bytes were accepted by transport, but rejected as invalid JWKS without publishing a provider snapshot. |
| Header/body stall | Typed HTTPX `ReadTimeout` was observed, then sanitized. Final broader-run observations: approximately **0.257 / 0.296 seconds** with synthetic 0.25-second phase waits. |
| TLS handshake stall | Typed HTTPX `ConnectTimeout` was observed, then sanitized: approximately **0.253 seconds** with a synthetic 0.25-second connect wait. No TCP blackhole or external intermediary was tested. |
| Continuous trickle | Timely chunks under 0.75-second phase waits exceeded a compatible 1-second acceptance budget. Rejected at approximately **1.009 seconds**, with no HTTPX phase error, no published snapshot and a released leader slot. This proves observed late-result rejection, not hard interruption at one second. |
| Finite resolver-stub delay | A 0.8-second controlled stub delay exceeded the synthetic 0.5-second acceptance budget. Actual successful TLS/200 response headers and expected request were observed with no transport/protocol error, then lateness was rejected at approximately **0.815 seconds**. No keys published; leader/waiter state released. Not real DNS cancellation evidence. |
| Environment / cookies | Unusable proxy/CA environment settings did not override explicit trust. Two fresh clients sent identity encoding and no Authorization or Cookie, despite a synthetic Set-Cookie response. |
| Cleanup / guards | Every exercised real response and transport closed. Listeners, accepted sockets and handler threads stopped/joined, including no-request shutdown. Guard self-tests rejected unowned peers, unsupported resolver options and Engine connections before access. Not an exhaustive OS leak proof. |

Timings are final broader-run observations, not service guarantees. All limits are
explicit synthetic test inputs; they do not select deployment defaults. The
[approved five-second MVP policy](cognito-key-provider-design.md#94-approved-mvp-cooperative-timeout-policy)
remains a result-acceptance budget. DNS/OS/library work can outlive it; no automatic
provider replacement, background cancellation subsystem or expired-key fallback
was added.

## 4. Primary verification results

| Selection | Result | Files / scope |
| --- | --- | --- |
| New controlled module | **20 passed**, 9.01 seconds | 1 file; owned loopback TLS only |
| Combined targeted | **499 passed**, 9.90 seconds | 6 files; includes those 20 plus existing 479 offline tests |
| Broader database-free backend | **3,946 passed**, 25.07 seconds | 73 files; includes targeted tests and the new local TLS module |

All three runs had **zero failures, errors or skips**. Totals overlap and must not
be added. The broader run had two existing Starlette/httpx and AnyIO deprecation
warnings. It is database-server-free, **not strictly offline**, because the new
module opens approved local sockets. Existing in-memory SQLite tests and static
migration SQL generation remain included; no PostgreSQL migration was applied.

**34 database-backed modules and the historical 17-case transport experiment were
not collected.** No new full PostgreSQL suite or GitHub CI result is claimed here.
PR #121's green CI belongs to the prior fetcher implementation commit, not this
new test branch. Earlier 479/3,926 and 421/3,868 figures describe different prior
selections and remain historical.

All runs used the existing backend virtual environment, bytecode/cache writes
disabled, `DATABASE_URL=sqlite://`, and both PostgreSQL test overrides removed.
Each pytest subprocess had a 60-second outer budget; none reached it. Private
JUnit reports, full sanitized logs and version/hash evidence remain outside Git.
No cleanup, isolation or test failure occurred during these runs. Astra requested
stronger guard lifetime and timeout/late-response attribution during pre-run source
review; these test-only corrections were made before execution.

Equivalent reproduction from `backend/` with that existing environment active:

```bash
unset RESTROPILOT_TEST_DATABASE_URL TEST_DATABASE_URL
export DATABASE_URL=sqlite:// PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD"
python -B -m pytest -q -s -p no:cacheprovider tests/test_cognito_jwks_http_transport.py
python -B -m pytest -q -s -p no:cacheprovider \
  tests/test_cognito_jwks_http.py tests/test_cognito_key_provider.py \
  tests/test_cognito_token_verifier.py tests/test_current_user_schemas.py \
  tests/test_current_user_service.py tests/test_cognito_jwks_http_transport.py
```

The broader selection used these explicit exclusions (all other root-level
`test_*.py` files at this checkpoint, 73 files, were included):

```python
from pathlib import Path
import pytest
excluded = set("""
test_current_user_postgres.py test_dashboard_summary_postgres.py test_expenses.py
test_ingredient_consumption_postgres.py test_ingredients.py test_inventory.py
test_inventory_adjustment_postgres.py test_inventory_golden_flow_postgres.py test_inventory_low_stock_api_postgres.py
test_inventory_low_stock_postgres.py test_inventory_movement_history_postgres.py test_inventory_opening_batch_postgres.py
test_inventory_opening_postgres.py test_inventory_receipt_postgres.py test_inventory_reconciliation_postgres.py
test_inventory_reversal_postgres.py test_inventory_shortage_postgres.py test_inventory_stock_postgres.py
test_inventory_threshold_configuration_postgres.py test_inventory_threshold_postgres.py test_inventory_threshold_update_execution_postgres.py
test_inventory_threshold_update_postgres.py test_inventory_waste_postgres.py test_inventory_waste_report_postgres.py
test_menu_items.py test_order_cancellation_execution_postgres.py test_order_cancellation_postgres.py
test_order_completion_postgres.py test_order_items.py test_orders.py
test_recipe_items.py test_restaurants.py test_seed.py
test_user_identity_postgres.py test_cognito_jwks_transport_feasibility.py
""".split())
files = sorted(str(p) for p in Path("tests").glob("test_*.py")
               if p.name not in excluded)
assert len(files) == 73  # Checkpoint-specific; review later source additions.
raise SystemExit(pytest.main(["-q", "-s", "-p", "no:cacheprovider", *files]))
```

## 5. Review and handoff

Astra pre-run review found no remaining blockers after its guard-lifetime and
late-response evidence corrections. Final Astra source/results/documentation
review also found no blockers and requested no further implementation changes or
tests. Its read-only review confirmed the saved log/XML totals and the report's
controlled-versus-live verification boundaries; test execution and protected-hash
verification remain the primary agent's evidence. Primary protected hashes confirm
all twelve checked application/dependency/historical evidence files unchanged.
No schema change or adapter defect was discovered.

Safe to rely on: the exercised adapter behavior through this generated-CA local
HTTPX/TLS stack, with exact isolation and version limits above, plus the previous
offline validation/cache/key-verification tests. It is not safe to claim live pool
acceptance, hard DNS/OS cancellation, an authenticated `/me`, secured existing
routes, public-write readiness or Milestone #2A completion.

**Single recommended next task:** review the server-owned Cognito runtime
configuration contract and remaining deployment decisions before any separately
authorized real-pool retrieval or HTTP wiring. Do not choose real pool/client IDs,
scopes, audience mode, browser lifecycle or eleven pending numeric limits by
inference from these synthetic tests. PostgreSQL retains role/membership/action
authority; provisioning, consumer acceptance and dataset changes remain separate.
