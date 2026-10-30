# Cognito application composition and readiness — proposed plan

Status: **Proposed for team review. Documentation only.**
Prepared **October 29, 2026**, against main `504e6d1`.
Milestone **#2A — Inventory Intelligence**, project-plan stage **Week 5**.

The helper and tests proposed here are not implemented. Merging this plan does
not approve implementation, live configuration, deployment, AWS/database access,
provisioning or public rollout.

## 1. Purpose and existing foundations

Join the existing explicit JSON loader to the existing app injection points,
without changing the approved credential, context or operational contracts.

| Existing source | Current behavior |
| --- | --- |
| [App factory](../backend/app/main.py) | `create_app` accepts trusted `auth_runtime` and `auth_session_factory`. Exported `app = create_app()` supplies neither. |
| [HTTP boundary](../backend/app/api/auth.py) | Verifies before creating a dedicated Session; resolves/serializes, rolls back and closes accepted Sessions on one worker thread. |
| [JSON loader](../backend/app/core/cognito_runtime_config.py) | Reads one explicit local file, bounded to 64 KiB; exact complete objects, existing validators and sanitized errors. No auth environment discovery or path expansion. |
| [Runtime factory](../backend/app/core/cognito_runtime.py) | Constructs the issuer-pinned provider/fetcher/policy without network/database I/O or clock sampling. |
| [Database dependency](../backend/app/api/dependencies.py) | Imports `SessionLocal` lazily. Importing [the database module](../backend/app/core/database.py) itself loads settings and creates an Engine/pool object, not a connection. |
| [HTTP fetcher](../backend/app/core/cognito_jwks_http.py) | Creates a client per fetch and attempts response/client cleanup in `finally`; no retained shared client. |

The [current-user handoff](current-user-api-handoff.md) records the verified HTTP
path. There is no helper joining file loading to configured app construction.
Default startup does not load an authentication profile.

Cognito remains the approved identity provider. PostgreSQL remains authoritative
for linkage, activity, roles, membership and authorization. `/me` is read-only
context, not authorization for other resources. Internal inventory/order work
may continue independently; the milestone plan and dataset remain unchanged.

## 2. Proposed smallest composition interface

Add one thin helper to existing `backend/app/main.py`, tentatively
`create_app_from_auth_config`, with explicit keyword inputs:

- `config_path`: one trusted caller-selected local authentication JSON path.
- `auth_session_factory`: a trusted callable returning a new dedicated conventional
  Engine-backed SQLAlchemy Session.
- `monotonic_clock` and `wall_clock`: trusted callables passed through unchanged.
- Optional existing `cors_settings`, preserving its current behavior.

Proposed sequence:

1. Reject a supplied `None` or non-callable Session factory without invoking it
   or opening the auth file. Callability is the only construction-time factory
   check. Omitted required keywords retain ordinary Python `TypeError` behavior.
2. Call `load_cognito_runtime` once with the selected path and clock callables.
   Reuse all existing profile, policy and limit validation.
3. Pass the runtime/factory to existing `create_app`. Retain them through the
   existing router closure, without a mutable global auth registry.
4. Return the app only after successful assembly. Preserve the existing
   `create_app` signature and exported default `app`.

For ordinary errors inside configured assembly, propose reusing existing
`TokenPolicyInvalid` with its generic message and suppressed cause. Do not log
raw paths, settings, file contents, tokens or underlying exception details.
Preserve process-control exceptions. Never return a default or partially
configured app after failure.

The alternative is leaving `load_cognito_runtime → create_app` composition to
each trusted caller. The thin helper is recommended to centralize the failure
contract. No new service/repository, configuration framework, CLI launcher,
environment-variable name, default path or JSON schema is proposed.

## 3. Configuration and no-I/O boundaries

Only a trusted server caller chooses the auth file. Tokens, request headers,
cookies, query/body values and client-selected identities/restaurants cannot
choose configuration or provider endpoints.

Reuse the existing exact `profile`, `token_policy` and `limits` objects.
No real pool/client metadata, deployment limit values, missing-field defaults,
audience/scope policy or browser session choices are selected here.

Existing constructors check clock callability without sampling. They cannot
prove monotonic progress or a usable wall-clock result. Verification requires a
timezone-aware datetime; UTC may be a caller convention without a new stricter
validator.

Construction reads the selected JSON file but does not invoke the Session
factory, connect to a database, create an HTTP client/transport, fetch keys,
sample clocks or provision identities. A later verification may fetch keys;
using a real profile and accepting real requests therefore needs separately
approved live-operation scope.

The no-discovery guarantee concerns authentication configuration. Existing CORS
settings may already consult the existing `.env` source, including while the
default app is constructed on import. Do not claim all app imports are I/O-free,
copy auth configuration into `.env` or change existing settings behavior.

## 4. Lifetime and ownership

| Resource | Proposed ownership |
| --- | --- |
| Runtime/provider | Retain one instance per constructed app/process-local configuration. Reuse across requests; separate constructions receive independent instances. |
| Provider cache/synchronization | Existing provider; no per-request rebuild, background refresh, cross-worker shared cache, hot reload or automatic instance replacement. |
| Read Session | HTTP boundary calls the factory after verification and owns accepted Session rollback/close. Invalid factory results remain untouched. |
| Engine/factory | Trusted caller/process. The helper must not import/create/dispose an Engine or add shutdown ownership of shared resources. |
| Fetch response/client | Existing per-fetch cleanup attempts. No new shared-client shutdown hook or worker. |

A later trusted caller may explicitly supply existing `SessionLocal`.
Do not import it inside the helper to manufacture a default or force database
settings into the currently lazy path. `get_db` is a generator dependency, not
the required factory that directly returns a Session.

Freshness, conventional Engine binding, database identity and availability cannot
be proved by callability. They remain trusted-caller obligations plus existing
request-time checks. Do not probe by creating a Session during construction.

File edits after assembly do not reload policy or revoke access. Any later
reconstruction/restart policy needs its own approved launcher/deployment scope.
Preserve the approved cooperative timeout: reject late results without claiming
hard DNS/OS cancellation or replacing a blocked provider to bypass its limits.

## 5. Construction, liveness and readiness policy

Recommend **strict failure for the explicitly configured construction call**,
with the legacy default app unchanged.

| Situation | Proposed outcome / existing HTTP boundary |
| --- | --- |
| Invalid/unreadable auth config or non-callable factory | No configured app returned; sanitized construction failure, no fallback. |
| Configured assembly succeeds | Validated local configuration and retained bindings only; not provider/database readiness, mapping eligibility or browser acceptance. |
| Caller selects legacy `app = create_app()` | Missing/malformed credential 401; syntactically accepted Bearer input 503 without context lookup. |
| `/health` responds | Existing liveness 200 with `{"status":"ok"}` only. |
| Later provider/store/factory unavailability or ordinary accepted-Session cleanup failure | Existing controlled `/me` 503. |
| Invalid Session/context or unexpected ordinary internal failure | Existing controlled `/me` 500. Invalid credentials remain 401, denied context 403 and unsupported input after success 422. |

This is not process-wide startup enforcement. Importing `main.py` still
constructs the unconfigured global `app`; a launcher could select it. A later
approved entrypoint must choose the intended configured app and must not catch
construction errors and silently serve that global instead.

No new readiness endpoint/flag, key warm-up, database ping or background probe is
proposed. Deployment probe semantics remain a separate decision. Do not
reinterpret `/health` as an authenticated-readiness guarantee.

## 6. Future bounded test plan — not executed here

Initially use synthetic files/keys and in-process HTTP with network and database
connections blocked:

1. Preserve default app, `create_app` injection, `/health`, HTTP errors and CORS.
2. Load/build once per successful construction; do not call the Session factory,
   sample clocks, construct transport, fetch keys or connect during assembly.
3. Reuse one app's runtime/cache across requests; keep separate apps independent.
4. Fail invalid assembly without fallback, raw diagnostics or mutation of the
   default/previous app. Preserve process controls and selected-file cleanup.
5. Exercise configured HTTP with synthetic signatures and controlled in-process
   transport/row fixtures. Preserve verification-before-Session ordering,
   compact context and Session ownership/error precedence.

Reuse [loader coverage](../backend/tests/test_cognito_runtime_config.py),
[HTTP tests](../backend/tests/test_current_user_api.py) and existing
[CI PostgreSQL coverage](../backend/tests/test_current_user_api_postgres.py);
do not duplicate their complete validation matrices. Controlled rows/transport
do not establish live PostgreSQL or Cognito acceptance.

Likely future code scope: `backend/app/main.py` and one focused new backend test
module. Exact filename/scope should accompany implementation approval.
No model, schema, migration, dependency or workflow change is indicated.
New database fixtures/access and broader database regression execution would
need their explicitly bounded authorization; none is granted by this plan.

## 7. Decisions requested before implementation

All recommendations remain **pending explicit approval**. Merge alone does not
approve the helper or live use.

| Decision | Recommendation |
| --- | --- |
| Interface | Thin explicit keyword-only helper in existing `main.py`. |
| Construction errors | Reuse sanitized `TokenPolicyInvalid`; preserve process controls and never fall back. |
| Startup boundary | Strict configured-call failure; legacy default app unchanged; entrypoint selection separately scoped. |
| Readiness | Configuration assembly only; unchanged liveness; no new probing machinery. |
| Ownership | App-local runtime; caller-owned Engine/factory; HTTP-owned accepted Sessions. |
| Verification | Offline synthetic tests without service launch or network/database connections. |

After approval or revision, the next slice would implement and validate only
this offline composition contract. Actual deployment settings, trusted launcher/
path selection, live provider verification, restricted audited onboarding and
activation remain separate gates. A separately authorized direct HTTP `/me`
demonstration does not require frontend integration. A real-user browser
demonstration additionally needs PKCE/session/callback/CORS integration.

The older [development setup proposal](cognito-development-setup-plan.md)
contains historical absence/next-step statements superseded by the current
handoff; preserve its remaining decisions without treating them as approved.

## 8. Non-goals and evidence

No AWS changes, actual auth config files, credentials, account activation,
development database access, seed/data changes, frontend/ML/agent edits,
new public endpoints or order/inventory lifecycle changes.

Public-write rollout remains blocked by policy. Existing unauthenticated
restaurant mutations remain present and were not technically disabled by `/me`.
Read privacy, action permissions and separate agent identity propagation need
their own implementation and acceptance. Optional production provisioning
hardening remains later work, not an internal Milestone #2A gate.

Explorer inspected source; Astra reviewed the approach before finalizing the
proposal. Final source/documentation review and Markdown checks are reported
with this task.

The [prior verification handoff](current-user-api-handoff.md#4-latest-verified-evidence)
records **5,613 full hosted tests passed** at implementation head `92e7e9a`.
That is historical evidence, not verification of this unimplemented helper.
No application tests, database operations, AWS calls or service launches are
performed for this documentation-only task.
