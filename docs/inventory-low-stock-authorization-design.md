# Inventory low-stock read authorization — first resource slice

Status: **Policy and bounded feature-branch implementation approved November 2, 2026.**
The private boundary is implemented on `feature/low-stock-read-authorization` from
main `c4ba3d2`. Consumer/runtime cutover, live configuration and any browser CORS
extension remain separately gated; do not merge/deploy the replacement before
that coordination is recorded.
Prepared **November 2, 2026**, America/Los_Angeles, against main `6fd350f`.
Original design branch: `docs/low-stock-read-authorization` (PR #152).
Owner: Sushant Humagain — Backend / Database.
Milestone **#2A — Inventory Intelligence**, existing project-plan stage **Week 5**.
The owner explicitly approved the proposal after PR #152. Merging a design alone
was not that approval, and this implementation does not approve live cutover.

## 1. Purpose and legacy baseline

Implement the approved restaurant-aware resource authorization boundary for the
existing read-only route:

`GET /api/v1/restaurants/{restaurant_id}/inventory/low-stock`

At the original `6fd350f` proposal baseline, the route had this legacy behavior.
The updated [producer contract](inventory-low-stock-api-contract.md) describes the
approved private implementation and identifies the changes:

- The route has no authentication dependency. It accepts the existing bounded
  integer restaurant ID and uses ordinary `get_db` to call the low-stock service.
- Any query key returns a standard validation-list 422 before database access.
  GET bodies, including malformed JSON, are ignored rather than parsed.
- The service/repository already scopes and validates report facts. Its one
  scalar SELECT is a coherent report snapshot; no stock or threshold is changed.
- The existing `/api/v1/auth/me` boundary verifies credentials and resolves
  PostgreSQL context. Its `owner`/`manager`/`staff` eligibility is **not** a grant
  to read this resource or perform other actions.
- The merged CORS switch permits Bearer preflight only at exact `/api/v1/auth/me`
  when enabled. It does not authenticate or extend permission to low-stock reads.

This design adds no route, model, schema, migration, new identity role or service
calculation. It does not expose writes, change data, activate CORS or alter the
milestone sequence. Authentication browser work can proceed independently.

## 2. Approved permission policy — this read only

| Caller/context | Approved outcome for this read only |
| --- | --- |
| Valid accepted credential, active linked User, exact `owner` or `manager`, matching restaurant | Allow the existing report read |
| Valid `staff` context | Generic 403; staff access is not approved by `/me` eligibility |
| Unmapped/disabled identity, inactive User or valid unsupported role | Generic 403 under current context checks |
| Requested restaurant differs from current PostgreSQL membership | Generic 403 before a requested-target existence or report query |
| Missing/malformed/rejected credential | 401; no identity or report database Session for rejected verification |
| Agent/machine caller or client-supplied actor/role/membership | No new permission; do not introduce alternate identity or service credentials |

The approved first manager-facing report allows exact `owner`/`manager` roles.
This is an explicit resource permission, not a grant inherited from internal
writers or `/me`. Staff remains denied for this resource; broadening eligibility
later requires separate review and approval.

Use only a verified end-user access credential and current PostgreSQL linkage,
activity, role and membership. Never accept the path ID, body fields, query keys,
custom identity headers, ID token, provider role/email claim, restaurant picker
or cached `/me` response as authorization. Do not automatically provision a User.
All controlled denials use a generic response; do not reveal whether a foreign
restaurant exists, its name, counts or inventory.

## 3. Approved request order and errors

For GET requests matching this route template, the implementation follows this order:

1. Require exactly one strict Bearer credential using the existing syntax and
   16 KiB limit. Missing/malformed input returns 401 before Session creation.
2. Verify through the explicitly injected trusted runtime. No runtime/factory,
   unavailable verification or rejected credentials retain the distinctions below.
3. Obtain a new dedicated Session, resolve/revalidate database context and apply
   the approved resource-role allowlist. No report query occurs on denial.
4. Parse the restaurant ID using the existing integer conversion and
   `1..2147483647` bounds. Do not invent a stricter textual/canonical-ID rule.
5. Compare with the resolved membership. A mismatch returns 403 without probing
   the requested restaurant, whether it exists or not. The actor-context query
   already joins the actor's own Restaurant; it is not a requested-target probe.
6. Reject any query keys, including repeats/overrides, with a sanitized 422.
7. Call the existing report service for the authorized matching restaurant;
   validate/serialize its unchanged DTO, then finish cleanup before returning.

Preserve **ignored GET bodies**. Do not add body-422 behavior, JSON parsing,
authentication inputs from the body, or buffering merely to imitate `/me`.
Unknown routes, other methods, trailing-slash redirects and framework-generated
404/405 are outside this matched-GET precedence guarantee. Add no route aliases.

| HTTP | Condition | Generic detail |
| --- | --- | --- |
| 401 | Missing/malformed credential or verifier rejection | `Authentication required.` |
| 403 | Unusable local identity, denied role or restaurant mismatch | `Access denied.` |
| 422 | Invalid bounded path or any query after successful admission | `Unsupported request input.` |
| 404 | Authorized matching report returns None, e.g. restaurant disappears after admission | `Restaurant not found.` |
| 503 | Missing trusted runtime/factory, provider/key or identity-store outage, factory creation or ordinary cleanup failure | `Authentication service unavailable.` |
| 500 | Corrupt/ambiguous context, invalid factory/result, unexpected internal failure, report database/consistency/serialization failure | `Unable to assess inventory low stock.` |

Use the existing `{"detail": ...}` envelope with no reflected request values.
All controlled success/error responses get `Cache-Control: no-store`; a final
401 also gets `WWW-Authenticate: Bearer`. Keep application-controlled error logs
to sanitized failure categories, without tokens, headers, raw IDs/row dumps,
connection strings or tracebacks containing submitted values. This does not certify
all proxy/access logging; that remains a deployment review. No per-read persistent
audit is added.

**Explicit approved HTTP changes:** credential/context/role denials outrank
path/query validation; identity SQL may run before authenticated validation, while
report SQL must not. This supersedes the old contract's blanket “before database
access” rule for the private implementation. The generic 422 also changes the legacy
FastAPI validation-list shape. Existing consumers/tests must be reviewed for both.
The ignored body, successful DTO, report 404 and report failure 500 stay intact.

## 4. Minimal composition and transaction boundary

Reuse the current verifier, `resolve_current_user`, strict `CurrentUserRead`, and
`get_inventory_low_stock`; do not call the `/me` HTTP endpoint or parse its JSON
as a principal. The current private `/me` `_resolve` returns a Response and is not
a reusable resource dependency. The shared `run_context_read` helper in [auth.py](../backend/app/api/auth.py)
extracts the existing read lifecycle; `/me` keeps its own post-cleanup input checks.
The low-stock router factory captures the same trusted runtime/factory through
`create_app`, with no duplicate credential/lifecycle implementation or permission
framework.

Use one new dedicated, conventional Engine-backed Session for the request:

- Verify credentials before acquiring it. Require observable freshness and no
  pending writes, external Connection or caller-owned transaction. Leave invalid
  borrowed factory results untouched; the trusted factory must create anew.
- The trusted factory binds **one approved Engine** for all involved tables,
  without per-table routing or alternate/external binds. The context repository
  checks an effective bind, while the report repository uses normal Session
  routing; one Session alone does not prove one database. Verify the composed
  factory/bind contract and reject unsupported bindings before report access.
- Resolve context first: that resolver requires an initially fresh Session. The
  existing low-stock reader permits the resulting already-started read transaction.
- Run verification, Session creation, both reads, validation/serialization and
  cleanup on one worker thread. Reuse `no_autoflush`; never commit, flush, seed,
  provision, update thresholds or change stock.
- Always attempt rollback and close on owned Sessions. Ordinary cleanup failure
  supersedes a prepared success/denial/error with 503. Preserve process-control
  exceptions while still attempting cleanup, as the existing auth boundary does.

Under ordinary READ COMMITTED, context and report are **two statement snapshots**,
not one atomic identity/report snapshot. The report remains internally coherent.
An admitted request may finish after concurrent deactivation or reassignment;
subsequent requests must verify credentials and resolve local context again.
Do not cache a principal across requests, promise immediate provider logout/JWT
revocation, add read locks, change isolation or weaken internal writer guards.
A missing joined Restaurant during context resolution is inconsistent context;
a disappearance after successful admission can instead yield the report 404.

## 5. Preserve the business report and privacy scope

Keep `InventoryLowStockRead` and its exact wire fields, decimal strings, UTC saved
timestamps, ingredient ordering and statuses. Include all selected restaurant
ingredients, including inactive/missing-fact rows; add no filters or pagination.
Keep the inclusive threshold comparison and distinct unknown/unconfigured states.
No unit conversions, forecasting, finance/cost fields, new response metadata,
threshold edits or stock movements are proposed. An empty authorized restaurant
still returns `ingredients: []`; corrupt facts never become partial success.

The proposal protects this route only. Existing saved-stock, usage, shortage,
history, waste and restaurant mutations retain their current access behavior
until individually reviewed. Protecting low-stock does not prevent disclosure
through another unprotected API, close overall read privacy or approve deployment.

## 6. Compatibility and coordinated cutover

At the pre-cutover main `c4ba3d2` baseline, the route is public within its
trusted-local-development convention.
In the source review, current main had no literal `inventory/low-stock` consumer
in frontend/agents. This is a source-search observation, not proof of every
possible indirect/external caller.

Samir's **unmerged** PR #143 at `a5059e8570ba97dd1c9f60c480fb43aa1ca9b2ae`
adds `reportApi.getLowStock` using `request(..., {signal})`, without a credential.
Its separate current-user adapter explicitly sends Bearer only to `/auth/me`.
PR #144 builds on that work. These are compatibility dependencies, not permission
to edit teammate code or statements that the PRs are accepted/integrated.

The approved feature-branch implementation and remaining cutover gates are:

1. Build/test the bounded backend change on its feature branch with synthetic
   identities and guarded dependencies, as implemented here. Preserve calculation tests; adapt HTTP
   fixtures to prove both authorized reporting and denied access without weakening
   the existing business assertions. Follow existing PostgreSQL test permissions.
2. Coordinate intended consumers and the configured runtime before merging or
   deploying an access-breaking cutover. Samir must handle credentials, denied/
   expired/unavailable states and stale scoped data. Any future agent access needs
   its own approved identity/scope contract; no automatic access is granted.
3. Review a **separate exact low-stock GET CORS permission** if cross-origin browser
   access is needed. Current `CORS_AUTH_CONTEXT_ENABLED` means `/me` only: do not
   silently redefine it or globally allow Authorization. Agree bounded route
   matching/origins, test it and obtain real-configuration approval. Until then,
   backend/in-process or same-origin evidence is not cross-origin acceptance.
4. At the approved cutover the existing route becomes **mandatory private**, with
   no new privacy toggle, duplicate legacy endpoint or configuration/token-driven
   fallback. Missing configuration must fail closed, never return the public report.
   The legacy default app's unconfigured runtime must not bypass authorization.
5. Record real authorized and rejected requests against an approved target, with
   data-preservation and consumer evidence. Do not silently enable origins, touch
   AWS, change data or deploy simply because code/tests or this design are merged.

This implementation changes no live configuration or local data. Internal Milestone #2A work
and Samir's separately approved login implementation can continue independently.

## 7. Verification requirements

- Accepted owner/manager reads: exact existing DTO, boundary/zero/unknown/
  unconfigured/inactive states, empty restaurant and corrupt facts.
- Missing/duplicate/malformed/invalid/expired/wrong-issuer/client/purpose tokens:
  correct denial and no context/report Session for failed verification.
- Unmapped/disabled/inactive/unsupported context, approved staff denial and corrupt
  context: correct generic status with **zero report queries**.
- Two restaurants with independent fixtures: valid owner/manager of A cannot read
  existing or nonexistent B; no requested-target existence probe or details leaked.
- Authentication/role denial precedes invalid IDs/query; permitted callers get
  bounded-path or query 422 before report SQL. Foreign valid ID outranks query
  errors. Preserve ignored malformed/nonempty bodies for authorized reads.
- Each request resolves role, link state, activity and membership anew. Use a
  controlled deactivation/reassignment between context and report SELECTs to show
  the admitted request may finish; pair it with next-request denial or newly
  enforced membership. Do not imply immediate cancellation or an atomic snapshot.
- Combine malformed IDs/query with provider outage (503), corrupt context (500)
  and disabled/staff context (403); assert the approved precedence and zero report
  calls rather than only checking each failure in isolation.
- One approved Engine, fresh Session, one worker lifecycle, no commit/autoflush;
  invalid/borrowed/cross-bound factory results fail safely. Test report outages,
  validation/serialization faults, rollback/close failures and process controls.
- All controlled responses no-store; 401 Bearer challenge; generic errors/logging
  contain no submitted credentials or foreign-target facts. Unconfigured runtime
  with valid-looking Bearer gives 503 and no legacy report fallback.
- Any later CORS extension has its own exact-path/default/negative tests; approved
  preflight invokes no verifier/Session/report. Separately demonstrate actual
  browser use; intercepted responses do not prove live authorization.
- Isolated PostgreSQL tests preserve their existing destination/migration/snapshot
  boundaries; obtain approval before new local databases or development access.

## 8. Approval and remaining release gate

The owner explicitly approved this policy and the bounded implementation. Astra
reviewed its exact plan and source. The owner/manager allowlist, staff denial,
tenant-mismatch 403, authenticated validation/generic 422, no-store/errors and
snapshot admission are implemented on the feature branch.

**Consumer/runtime transition must still be agreed before merge/deployment.**
Any cross-origin low-stock GET policy or real configuration requires separate
approval; the existing `/me` CORS switch is unchanged. No schema/migration change
is needed. Public writes, broader reads, new agent authority and milestone closure
remain unapproved by this slice.

## 9. Historical design review evidence

Explorer inspected the actual route, resolver, repositories, schemas, tests and
handoffs. Primary inspected the exact unmerged frontend request code. Astra
reviewed the plan before drafting and recommended a single owned read Session,
preserved ignored bodies, mandatory coordinated cutover without fallback, and
explicit validation/CORS/consumer approval boundaries. These are source/design
reviews, not newly executed backend or integration tests. Astra final documentation
review found no blockers; its explicit in-flight identity-change and combined
error-precedence test suggestions were incorporated. Local Markdown links, privacy
and whitespace checks are the verification for this documentation-only change.

## 10. Implementation verification checkpoint

November 2, 2026, branch `feature/low-stock-read-authorization`, base `c4ba3d2`.

- **220 targeted tests passed** across the low-stock HTTP/authorization, existing
  `/me` and legacy CORS modules. A separate overlapping **424-test regression**
  selection passed for authentication, scoped/legacy CORS, composition, runtime
  configuration, launcher and health.
- **4,681 broader offline tests passed**, zero failures/errors/skips, across 84
  modules. Thirty-nine database or real-transport modules were excluded rather
  than counted as skips. Guards blocked Engine/driver connections and TCP/DNS;
  no external connection attempts were observed. Two existing dependency warnings.
- Tests preserve the actual report's golden assertions and exercise real synthetic
  RS256 credentials, owner/manager admission, staff/cross-restaurant denial,
  refreshed context, in-flight admission, all involved mapper/table binds,
  lifecycle/cleanup failures and ignored bodies. `/me` behavior is unchanged.
- The existing isolated PostgreSQL HTTP fixture now adds synthetic linked actors
  and real signed credentials while preserving report payload, query-count,
  read-only snapshot and pool-cleanup assertions. It covers changing role/activity/
  link/membership and admission during concurrent account changes.
- **6,103 full backend tests passed**, zero failures/errors/skips, one existing
  dependency warning, in the [hosted PostgreSQL run](https://github.com/sushanthum616/RestroPilot/actions/runs/41547294652)
  for exact code head `ee47a1783b15530e54c828d35ac74cdb315f7a24`.
  The existing disposable workflow applied migrations, verified head/model-table
  parity and required a complete no-skips report. All **33** low-stock HTTP/
  PostgreSQL cases passed, including real SQL failure/cleanup/recovery.
- Initial head `2771ebb` had one test-instrumentation failure: a deliberately
  rewritten error query lost its report-name substring in the capture listener.
  The correction attributes attempts using original compiled SQL while preserving
  actual statement count/type, error/sanitization, snapshots, cleanup and recovery
  assertions. An offline listener-order reproduction and the full rerun passed.
- Astra found no source/documentation blockers after corrections and reviewed the
  test-only instrumentation fix. Neither the hosted run nor offline checks used
  the local development database or a real provider/account credential.

Counts overlap and must not be added. Offline tests do not establish live Cognito,
PostgreSQL, browser or deployment acceptance. No local database, AWS setting,
frontend/ML/agent source, real configuration or consumer was changed.

## References

- [Existing producer contract](inventory-low-stock-api-contract.md)
- [Existing consumer handoff](inventory-low-stock-handoff.md)
- [Current-user contract](current-user-api-contract.md)
- [Current-user handoff](current-user-api-handoff.md)
- [Scoped context CORS](authenticated-browser-cors-design.md)
- [Broader write boundary](order-inventory-write-authorization.md)
- [Low-stock route](../backend/app/api/inventory_low_stock.py)
- [Read service](../backend/app/services/inventory_low_stock.py)
- [Report repository](../backend/app/repositories/inventory_low_stock.py)
- [Context resolver](../backend/app/services/current_user.py)
- [Context repository](../backend/app/repositories/current_user.py)
- [Samir PR #143](https://github.com/sushanthum616/RestroPilot/pull/143)
