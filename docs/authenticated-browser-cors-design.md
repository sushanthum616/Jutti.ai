# Authenticated browser CORS — design and offline foundation

Status: **Policy approved for bounded offline backend implementation on November 1, 2026.**
Real origins, live configuration and browser acceptance remain separately pending.
Prepared **November 1, 2026**, America/Los_Angeles, against main `d4e7a2b`.
Owner: Sushant Humagain — Backend / Database, coordinating with Samir Khadka.
Milestone **#2A — Inventory Intelligence**, existing project-plan stage **Week 5**.
The owner explicitly approved the proposal after PR #150. That approval covers
the default-off backend slice and synthetic tests, not activation of real origins
or AWS/frontend changes. Merging a document alone is not rollout approval.

## 1. Purpose and current evidence

The [actual configured launcher](live-configured-startup-verification.md) has
accepted one real development credential and resolved its PostgreSQL account
context. The next integration dependency is browser access to that same
`GET /api/v1/auth/me` contract; browser sign-in has not been accepted by that check.

At the proposal baseline, main `d4e7a2b` used one global CORS policy: explicit origins from
`CORS_ALLOWED_ORIGINS`, GET/POST/PATCH/DELETE, Content-Type and normal safelisted
headers, with credentials disabled. Origins default to an empty list.
Authorization-header preflight was rejected. Existing configured origins already
receive CORS headers on actual `/me` responses; this proposal does not invent a
new HTTP admission boundary.

The [approved current-user contract, section 7](current-user-api-contract.md#7-browser-agent-and-revocation-boundaries)
requires agreement on browser/session choices and authenticated CORS before
implementation. [Issue #134](https://github.com/sushanthum616/RestroPilot/issues/134)
was open without comments when checked for this proposal. Samir's PRs #143 and
#144 remained unmerged; their work must be reviewed before any later integration.
This proposal changes none of their files or interfaces.

## 2. Approved offline backend policy

| Decision | Approved bounded behavior |
| --- | --- |
| Configuration | Add `cors_auth_context_enabled: bool = False`, exposed as `CORS_AUTH_CONTEXT_ENABLED`; reuse existing validated `CORS_ALLOWED_ORIGINS` |
| Default/disabled | Entire existing CORS behavior remains unchanged, including rejected Authorization preflight |
| Origin trust | Explicitly review every configured origin before enabling: all become eligible for authenticated context; empty origins still grant nothing |
| Expanded preflight | GET, at the exact application path `/api/v1/auth/me`, may request Authorization alongside Content-Type and normal CORS safelisted headers |
| Methods | Do not add HTTP methods; this context policy grants GET preflight only |
| Cookies | Keep `allow_credentials=False`; preserve the current browser client's credentials-omit behavior |
| Response headers | No new exposed response headers without a demonstrated frontend requirement |
| Other API paths | Keep existing legacy origin/method/header behavior; do not globally add Authorization |

If the team needs different legacy and authenticated origin trust sets, revisit
an explicit separate origin list before implementation. Do not silently union
lists, approve inherited origins, or infer a local origin from a development port.
No wildcard, origin regex, credentials in origins, automatic localhost default,
new private-network permission or alternate cookie/BFF design is proposed.

An origin is scheme + host + port, not a callback URL with a path. The frontend
origin and API destination must be confirmed separately; the Cognito managed-login
domain is not automatically a frontend origin. `localhost` and `127.0.0.1`, different
ports and HTTP/HTTPS are separate origins. Existing origin validation is preserved.
The existing config sources/caching remain unchanged; no hot reload or new auth
profile JSON fields are introduced.

## 3. Path and request semantics

Use the application's effective canonical path for policy selection, not a prefix
or the entire URL. Query strings do not select another policy; the existing
credential/context checks still precede unsupported query/body 422 rejection.
Do not add aliases or alter routing to make CORS pass. Trailing-slash redirects,
child/sibling paths and preflight requests for HEAD/other methods receive no new
Authorization permission.

A valid Origin + OPTIONS + Access-Control-Request-Method preflight is answered by
CORS without token verification, key fetching, Session creation or database access.
It proves only browser policy agreement. A configured CORS policy with an
unconfigured authentication runtime still produces the existing 503 for a
syntactically valid Bearer context request; no fallback user or demo success.

For an allowed-origin actual GET, preserve the existing endpoint's controlled
200/401/403/422/500/503 responses, CORS origin header, `Vary: Origin` and
`Cache-Control: no-store`. A 401 retains its Bearer challenge. Do not extend this
claim to all router-generated 404/405/redirects, preflight caching or uncontrolled
server exceptions. Do not expose tokens or request values through errors.

CORS controls browser preflight and access to responses. It does not authenticate
callers, enforce allowed methods on arbitrary HTTP clients, strip Authorization
from other requests, or protect the existing operational routes. The frontend
must attach the access token only to the agreed backend context request, not to
arbitrary API/agent URLs. PostgreSQL remains authoritative for role/membership;
`/me` returns a snapshot, not reusable action authorization.

## 4. Bounded implementation

Reuse standard CORSMiddleware with mutually exclusive selection between legacy
and scoped context policies. Avoid nested policies in which the broader layer
could approve a request rejected by the narrow one. Keep existing routers,
services and dependency injection; no remounted auth service or new dependency.
Astra reviewed the implementation plan. The small pure-ASGI
[selector](../backend/app/core/cors.py) uses Starlette's routing-effective
`get_route_path`, so mounted/root-path behavior follows actual routing. Selection
is by exact path independently of method, keeping POST/HEAD preflight from
falling through to a broader policy at `/me`.

[CorsSettings](../backend/app/core/config.py) adds only the default-false flag;
[create_app](../backend/app/main.py) keeps the same middleware position, routers
and auth dependencies. The template remains `CORS_ALLOWED_ORIGINS=[]` and
`CORS_AUTH_CONTEXT_ENABLED=false`; no filled private setting is changed.
No route, model, migration, dependency, database, frontend, ML or agent change is
part of this slice.

## 5. Offline verification requirements

- Default/disabled and enabled-with-empty-origins retain denial; existing legacy
  CORS tests continue passing without weakening assertions.
- Enabled allowed-origin GET preflight at exact `/me` succeeds with Authorization,
  explicit origin, GET-only policy, Vary and no credentials header. Spies prove
  authentication, provider and database dependencies are untouched by preflight.
- Reject unconfigured/null/lookalike origins, scheme/host/port mismatches,
  unsupported requested headers/methods and wrong paths. Adding a disallowed
  method/header can return 400 while still echoing an otherwise allowed origin;
  do not incorrectly require its origin header to be absent in every denial.
- Authorization preflight remains rejected on operational routes and path aliases;
  ordinary legacy preflights on other paths and no-Origin requests remain compatible.
- Synthetic authenticated GET and each controlled error retain the stated CORS
  and no-store behavior. Keep input-error precedence and the unconfigured-runtime
  503. No-Origin requests retain existing HTTP behavior; a disallowed Origin is
  not assumed to prevent server-side request processing.
- Preserve no credentials and no new exposed headers. Run targeted CORS/current-user
  regression first, then the appropriate broader offline/backend checks under
  their existing database boundaries; Astra reviews the substantial implementation.

The tests and exact verification results for this implementation are recorded
in the implementation checkpoint below. They do not establish real-browser acceptance.

## 6. Decisions and acceptance still required

The owner approved the backend policy and bounded offline first slice. The
applicable browser/session contract still requires agreement before live
integration. This implementation does not choose or enable a real origin/profile
as a side effect; all inherited origins require review before anyone enables it.

Samir and backend need to agree the actual frontend and API origins, implemented
callback and sign-out routes, PKCE/state/OIDC checks, token storage, expiry/refresh,
restoration, logout and stale-data/request cleanup. Existing CloudFront callback
ownership/purpose is not approved by this document. No callback/sign-out URL,
provider scope, AWS setting, account or active identity is changed here.

After approved offline implementation and separate live configuration review,
record a real browser -> Cognito -> configured FastAPI `/me` -> PostgreSQL ->
rendered React account-context demonstration. Distinguish mocked browser tests
from that live acceptance. Callback registration alone does not configure CORS;
passing preflight or `/health` alone does not verify login.

Per-action/restaurant authorization, read privacy, agent identity propagation,
public writes and deployment remain separate. This design does not change the
milestone plan or make pending browser decisions a blocker for independently
approved internal Milestone #2A work.

## 7. Historical proposal verification

Explorer cross-checked current code, tests and existing design boundaries.
Astra reviewed the plan before drafting and recommended default-off opt-in,
existing origin-list reuse, exact-path scope and separation from authorization.
Final Astra documentation review found no blockers after clarifying that legacy
preflight compatibility applies on other paths; enabled `/me` is intentionally
GET-only for preflight. Local link/privacy/whitespace checks passed. This is a
documentation-only proposal checkpoint; no application/backend suite, browser,
provider or database test was run then. Review and merging were not policy
approval; the owner's later explicit approval authorized the bounded implementation.


## 8. Offline implementation checkpoint — November 1, 2026

Branch: `feature/auth-context-cors`, based on main `c8fc9f2`.

- **65** new offline cases in [test_auth_cors.py](../backend/tests/test_auth_cors.py),
  including real synthetic RS256 verification with controlled resolver rows,
  mounted/root-path routing, direct ASGI paths, setting precedence, no-I/O
  preflight, controlled errors and compatibility. HTTP responses are in-process;
  no real browser or Cognito/database service is used by these cases.
- **182** targeted tests passed across scoped CORS, legacy CORS and current-user
  HTTP. A separate existing startup/composition/configuration regression run
  passed **359** tests. Both runs reported two existing dependency warnings.
- **4,608** broader offline tests passed across **83** selected modules, zero
  failures/errors/skips and two existing warnings. **39** PostgreSQL/seed/API
  fixture or real local-transport modules were excluded explicitly. Process guards
  blocked Engine/driver connections and TCP/DNS I/O; they observed no attempts.
- The initial URL-encoding test assumed different TestClient decoding behavior.
  Its correction now checks agreement with actual routing and separately verifies
  direct ASGI paths receive no extra middleware decoding. No production fix or
  alias normalization was needed.
- Initial hosted run `41406850784` on `d9daab4` reported eight new no-Origin test
  failures and 6,014 passes. CI resolved Starlette 1.10.0; local tests used 1.6.0.
  The newer middleware legitimately adds `Vary: Origin` without an Origin input.
  Tests now compare enabled versus legacy status/body/full headers, retain explicit
  no cross-origin/credentials/exposed-header assertions and check both Sessions
  are closed. No production behavior or dependency was changed for this correction;
  Astra confirmed the approved contract is parity with legacy, not header absence.
- Astra final source/test review found no code blockers. Its stale handoff wording
  corrections were applied. Link/privacy/whitespace and task-only diff checks are
  part of final verification; no dependency or migration was added.

Counts overlap and must not be added. No full local PostgreSQL suite ran and no
local database was queried or changed for this slice. The full suite uses the
existing disposable hosted CI workflow; inspect the exact implementation commit's
run for its result. This checkpoint does not reuse an older hosted count as a
fresh implementation result.

Only the public template is updated; it stays empty-origin/default-off. Real
settings, identities, AWS resources, browser login, frontend/ML/agent code and
public resource permissions are unchanged. Passing synthetic CORS checks is not
live browser acceptance or permission to expose operational routes.

## References

- [Current-user contract](current-user-api-contract.md)
- [Current-user handoff](current-user-api-handoff.md)
- [Verified configured launcher](live-configured-startup-verification.md)
- [Current CORS configuration](../backend/app/core/config.py)
- [Current application middleware](../backend/app/main.py)
- [Existing CORS tests](../backend/tests/test_cors.py)
- [Account-context HTTP tests](../backend/tests/test_current_user_api.py)
- [Frontend client, inspection only](../frontend/src/services/apiClient.ts)
