# Live configured development startup verification

Verified **November 1, 2026**, America/Los_Angeles
(`2026-11-02T06:14:25.080796+00:00` in the private receipt; 22:14 PST locally).
Application source: main `b6793c212cd02774c2e88616040797ffa2227e5f`, after
[PR #148](https://github.com/sushanthum616/RestroPilot/pull/148).
Verification branch: `test/live-configured-startup`.
Milestone **#2A — Inventory Intelligence**, project-plan stage **Week 5**.

## Result and exact scope

**Passed:** the actual `python -B -m app.dev_auth` entry point started the existing
configured FastAPI application in a fresh subprocess. Over real loopback HTTP,
a real development Cognito access credential resolved the intended PostgreSQL
account: **User 1 / Restaurant 1 / manager**. The response matched the expected
demo names, currency and timezone as well as these identifiers.

This closes the bounded launcher-acceptance gate in the
[startup guide](authenticated-development-startup.md). The earlier
[live current-user check](live-current-user-verification.md) used a separate app
factory diagnostic; it remains distinct historical evidence. This run exercised
the new entry point without replacing its app, Session factory or HTTP responses.
No standing development service or deployment profile was installed.

The restaurant remains the existing synthetic demo. A real credential does not
turn its operational data into observations from a real restaurant or complete
the team milestone.

## Observed results

| Check | Observed result |
| --- | --- |
| Exact launcher subprocess | Started with explicit private auth and database files |
| Owned listener | Child ownership of the exact IPv4 loopback listener checked before every request |
| GET `/health` | HTTP 200; liveness only |
| GET `/api/v1/auth/me`, no credential | HTTP 401, no-store, Bearer challenge |
| GET `/api/v1/auth/me`, malformed credential | HTTP 401, no-store, Bearer challenge |
| GET `/api/v1/auth/me`, real Cognito credential | HTTP 200, exact intended demo account context, no-store |
| Shutdown | Owned child stopped and was reaped before the final database comparison |
| Compared database evidence | Unchanged before/after |
| Source/private-file integrity | Manifest checks passed before authentication, before launch and after execution; rechecked on receipt inspection |

The user ran the private helper in their Ubuntu terminal and supplied the current
password there. The primary session inspected the resulting receipt and matched
its source/configuration manifest. The success screenshot alone was not used as
the full verification record. The receipt retains statuses, target IDs/role,
coverage categories and verification flags; it does not retain the password,
bearer credential, email, provider subject, connection URL or full response body.

## Test conditions and evidence limits

- The private bundle reused the previously reviewed development issuer, public
  client and existing demo database selection. Files were owner-only outside Git;
  no source defaults, normal `.env`, AWS settings, link state or role were changed.
- Provider limits remained explicit diagnostic choices: connect/read 2 seconds,
  total 5, cache 300, refresh cooldown 30, failure backoff 15, absence window 5,
  wait 1, eight waiters, 64 KiB response, eight keys and maximum RSA size 4096.
  They are not installed production or standing-service defaults.
- The current-password-only helper obtained and checked the real credential
  before exposing the server. Password-replacement/enrollment prompts were not
  permitted. Passwords and tokens stayed in process memory, not arguments,
  receipts or saved output; this does not promise complete memory zeroization.
- The child ran the unmodified module command with absolute file selection and
  backend working directory, on a temporary `127.0.0.1` port. HTTP clients ignored
  inherited proxies and redirects. The helper made only the four GET checks above.
- **Unlike the older allowlisted diagnostic, the full existing API was briefly
  reachable on loopback using the existing write-capable connection.** The
  launcher's Sessions were **not database-enforced read-only**. Existing
  unauthenticated resource routes were not secured by this test; loopback is not
  authorization. No business mutation request was made by the helper.
- A separate observer Engine enforced read-only transactions and compared public
  table row counts/hashes, selected schema/catalog metadata including trigger
  state, and public sequence `last_value/is_called`. Fresh comparison transactions
  ran before launch and after confirmed child exit. Matching evidence covers
  these categories, not the complete PostgreSQL cluster or all possible effects.
  This receipt records coverage categories, not a newly verified table count.
- Startup, HTTP phases and shutdown were bounded. The helper handled terminal
  termination/cancellation, protected child acquisition and reaped the child on
  ordinary failures; forced termination could not produce an acceptance receipt.
  Shutdown was observed, but Engine disposal was not independently instrumented
  in the live process. Offline tests cover the launcher's cleanup behavior.
- The private helper disabled process core dumps and TLS key logging, discarded
  child output and suppressed diagnostic logging. This does not certify every
  legacy application's logging path as secret-free. The final source/config
  manifest matched; local hashes are integrity evidence, not independent attestation.

No application, migration, test, frontend, ML or agent source was modified for
this acceptance. No seeding, migration, provisioning, activation, role change or
provider administration was performed. The compared database evidence remained
unchanged, and the temporary server is no longer running.

## Supporting verification, kept separate

| Evidence | Result | Boundary |
| --- | --- | --- |
| Actual launcher with synthetic settings | Health 200; missing/malformed credential 401; child exited and stopped | No valid token or real database/provider configuration |
| Actual launcher, reviewed demo settings, no credential | Same three statuses; shutdown and unchanged compared database evidence | Separate password-free preflight, not authenticated acceptance |
| Private helper regression checks | **84 passed; 42 subtests passed** | Startup helper plus reused diagnostic/sign-in checks; synthetic fixtures, separate from backend product tests |
| Latest hosted backend implementation suite | **5,957 passed**, one existing dependency warning | [PR #148 PostgreSQL job](https://github.com/sushanthum616/RestroPilot/actions/runs/41286890494/job/124789898472), implementation head `66b8a9a3199ff4ec76efadb6405ce42eb9da3257` |
| Astra helper review | No remaining preflight blockers after cancellation/cleanup corrections | Source/test review, not independent live execution |
| Astra final documentation review | No blockers in the verification record and two handoff updates | Cross-checked code/tests and supplied receipt/CI facts; no independent live execution |

Counts overlap and must not be added. The hosted backend summary was read from
the exact implementation job; it is not a fresh full-suite run for this
documentation-only handoff. No full backend suite was rerun for the documentation.
The live receipt is the execution evidence for real-token launcher acceptance.

## Team handoff and remaining gates

Safe to rely on: the explicit launcher, configured credential verification and
PostgreSQL account-context resolver have worked together for the selected active
development account through real HTTP. The account context is a lookup snapshot,
not a permission grant for future requests or other restaurant actions.

The next bounded backend dependency is to coordinate the authenticated browser
contract with Samir, including the exact development origin, callback/sign-out,
PKCE/session handling, Bearer requests and a scoped Authorization-header CORS
policy. Review that policy before implementation; this record changes no CORS
settings and does not establish that frontend integration is missing or complete.
The current discussion status of [issue #134](https://github.com/sushanthum616/RestroPilot/issues/134)
was not rechecked for this record.

Remain separate and unaccepted here:

- Browser sign-in, redirects, logout/session behavior and authenticated CORS.
- Per-action/restaurant authorization, read privacy and agent identity propagation.
- Public-write rollout; existing unauthenticated restaurant mutations remain present.
- Standing-service/profile installation, public exposure and deployment readiness.
- Provider revocation/rotation acceptance, new operational endpoints and dataset replacement.

The legacy `app.main:app` remains unconfigured. Launching the explicit configured
entry point does not automatically protect other routes or change this default.
Keep the existing milestone plan and deferred dataset decisions unchanged.

## Repository references

- [Development startup guide](authenticated-development-startup.md)
- [Current-user handoff](current-user-api-handoff.md)
- [Earlier live current-user diagnostic](live-current-user-verification.md)
- [Exact launcher](../backend/app/dev_auth.py)
- [Configured app factory](../backend/app/main.py)
- [Account-context HTTP boundary](../backend/app/api/auth.py)
- [Offline launcher tests](../backend/tests/test_dev_auth.py)
