# Configured account-context startup for local development

## Status and scope

The source adapter `python -m app.dev_auth` joins the private-file Cognito runtime
configuration to the authenticated operational read pilot in a fresh process.
The normal exported app, `create_app()` and configured startup now share the
bounded surface documented in [the read pilot](authenticated-read-pilot.md):

- Public liveness: `GET /health`.
- Signed-in account: `GET /api/v1/auth/me`.
- Same-restaurant owner/manager low-stock and ingredient-history reads.

Legacy operational reads and writes are absent from these entry points, including
HTTP documentation/schema routes. Calling `app.openapi()` still supports offline
contract inspection. Browser CORS flags remain separately selected. The explicit
`create_legacy_development_app()` factory retains old unauthenticated routes for
controlled development and regression tests; it does not enforce loopback or
network isolation. It must not be used as a protected service.

This boundary change does not install a real profile, start a standing server,
query Cognito/PostgreSQL, change AWS settings, migrate/seed data, activate identities
or authorize public writes. It preserves the existing identity verification and
PostgreSQL membership checks. Live two-account acceptance remains pending.

## Explicit invocation

After separately reviewing the selected private provider policy and local database
settings, run from the backend directory in a **new process**:

```bash
python -B -m app.dev_auth \
  --auth-config /absolute/private/cognito-profile.json \
  --database-env /absolute/private/database.env \
  --port 8000
```

Both file arguments are required absolute paths. There is no default/discovered
auth profile or database file, no token/credential URL argument, and no host/reload/
worker-count override. HTTP port defaults to 8000 and must be 1–65535. Uvicorn uses
literal `127.0.0.1`, one worker, no reload, no access log and no proxy-header trust.
The original source-only task did **not** run that service command. A later
[controlled launcher acceptance](live-configured-startup-verification.md) exercised
it with private diagnostic settings; no standing profile was installed.

Keep filled settings outside Git and restrict local access. File selection is
trusted server-side operator input, not request data or proof of administrator
permission. The adapter does not copy or alter the selected files or parent shell.
Authentication JSON keeps the existing exact `profile`, `token_policy` and `limits`
contract; provider scopes/audience/limits must be deliberately selected. Diagnostic
values from an earlier live check do not become deployment defaults.

## One selected database for the authenticated reads

The explicit UTF-8 database dotenv file is bounded to 64 KiB and contributes only
its exact `DATABASE_URL` key. Interpolation is disabled, inherited `DATABASE_URL`
is not a fallback, and other dotenv keys are not exported into the process.

Accepted URLs require:

- Driver `postgresql+psycopg`, literal host `127.0.0.1`, no URL query overrides.
- Explicit port 1–65535 and nonblank database, username and password without null
  characters. Missing connection fields cannot choose ambient libpq defaults.
- No nonempty `PGHOSTADDR`, `PGSERVICE`, `PGSERVICEFILE` or `PGOPTIONS` process
  overrides. These are rejected rather than silently cleared.
- No lower-case/mixed-case environment aliases of `DATABASE_URL`, even empty ones.
  Settings is case-insensitive; ambiguous alias insertion order must not override
  the selected uppercase value.

Libpq can use `hostaddr` in addition to `host` and accepts separate connection
and session defaults. The explicit fields and override guard keep the selected
connection unambiguous. See the official [PostgreSQL 16 environment-variable
reference](https://www.postgresql.org/docs/16/libpq-envars.html) and
[connection-parameter reference](https://www.postgresql.org/docs/16/libpq-connect.html).
Other supported local transport settings are not represented as a new deployment
policy by this adapter. It does not test credentials or database availability.

The adapter sets only the selected `DATABASE_URL` in its own process before
importing settings, database or application modules. It rejects a process where
`app.core.config`, `app.core.database` or `app.main` is already initialized; it
never clears caches, replaces an existing Engine or mutates a running app to hide
that conflict. TLS key-log inheritance is disabled in the new process.

The existing `core.database.SessionLocal` is passed directly to
`create_app_from_auth_config`. Authenticated account and report requests therefore
use the same existing Engine/database selection.
The private low-stock factory receives the same runtime/factory and checks bindings
for its context/report tables; default unconfigured startup cannot fall back to
an unauthenticated low-stock report after the approved cutover.
The factory remains lazy: each verified request receives a new dedicated Session.
The caller owns the Engine; the launcher disposes it after server exit/failure.
A cleanup failure must not replace an existing startup error or interrupt.

## Configuration assembly is not readiness

Construction reads the selected files, creates the existing Engine/pool object and
assembles the configured app. It does not connect to PostgreSQL, fetch keys,
create/probe a Session, sign in, activate accounts or sample the supplied clocks.
The existing constructors validate policy and the endpoint verifies at request time.

Only the returned configured app is passed to Uvicorn. Malformed/missing profiles,
invalid selected database settings, ambiguous environment, initialized process or
ordinary assembly failure terminate startup with a fixed error code. The launcher
never catches failure and serves the unconfigured global app instead.

The normal `app = create_app()` and usual `app.main:app` startup expose the same
bounded read routes with no injected auth runtime/factory. Protected routes return
401 without a credential and 503 for a syntactically valid credential when the
runtime/store is unconfigured; no legacy route is a fallback. `/health` still means
liveness only; a 200 is not proof of provider/store readiness or User eligibility.

Existing CORS configuration sources and allowed headers are unchanged. In
particular, this adapter does not add `Authorization` to allowed browser headers.
Configured `/me` does not authorize other actions; each selected report resolves
membership and enforces its own restaurant/role boundary.
Sanitization applies to launcher startup diagnostics; existing endpoint/runtime
error logging is not redesigned or represented as universally secret-free here.

## Verification and next acceptance

Offline fresh-process tests use synthetic files/URLs, mocked Uvicorn serving and
blocked provider/database/network calls. They exercise actual configured app
assembly, health/missing-or-malformed credential behavior, the exact shared
SessionLocal, selected settings precedence, no construction-time probes, environment
alias/override rejection, bounded input, no fallback and cleanup/error precedence.
These tests are not a real launch of this new entry point.

The earlier [live `/me` record](live-current-user-verification.md) establishes a
separate real-credential loopback diagnostic through the existing app factory.
It must not be relabeled as execution of this later launcher. A subsequent
[controlled exact-launcher acceptance](live-configured-startup-verification.md)
now records liveness, missing/malformed-credential and real-token `/me` checks,
confirmed shutdown and unchanged compared database evidence. At that earlier
revision the full API was briefly reachable on loopback;
launcher Sessions were not enforced read-only. The current read-pilot surface
supersedes that historical route exposure, not the recorded historical evidence.
This does not install a standing service or accept browser/resource authorization.
Preserve the same source/target and data boundaries; do not seed, activate or
migrate merely to make startup succeed.

Browser consumer acceptance with Samir, authorization for additional operations,
agent identity propagation and public deployment remain independent work.
The operational dataset stays unchanged.

## Offline verification checkpoint — November 1, 2026

- **48** fresh-process startup cases passed within the related regression run.
- **359** related tests passed, zero failures/skips, across startup, app composition,
  runtime config, current-user HTTP, CORS and health. Two existing dependency
  deprecation warnings were reported.
- Astra final source/test/documentation review found no remaining blockers after
  the database environment-alias correction and cleanup-precedence coverage.
- Syntax, Markdown links, whitespace and task-only diff checks passed.

No full PostgreSQL backend suite or real launch was run for this source-only slice.
Subsequent PR #148 hosted CI reported **5,957 passed**, with one existing warning;
the [later live acceptance record](live-configured-startup-verification.md) keeps
that implementation result separate from the documentation-only handoff and
actual launcher check. No real credential/configuration or provider/database
resource was used by the offline acceptance cases above.

## Repository references

- [Source-only startup adapter](../backend/app/dev_auth.py)
- [Offline startup tests](../backend/tests/test_dev_auth.py)
- [Existing configured app factory](../backend/app/main.py)
- [Shared database factory](../backend/app/core/database.py)
- [Current-user handoff](current-user-api-handoff.md)
- [Live backend verification](live-current-user-verification.md)
