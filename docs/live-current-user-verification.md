# Live current-user backend verification

Verified **November 1, 2026**, at `2026-11-01T07:18:19.313569+00:00`.
Application source: main `a6e589a24212d5a5f3a1d5de727cb7128cb0d8ad`, after
[PR #146](https://github.com/sushanthum616/RestroPilot/pull/146).
Verification branch: `test/live-current-user-verification`.

## Result and exact scope

**Passed:** a real development Cognito credential was accepted over actual
loopback HTTP by the existing FastAPI `GET /api/v1/auth/me` endpoint, which read
the approved account context from local PostgreSQL. This used the merged
`create_app_from_auth_config` helper, actual RS256/claim verification and public
provider signing keys. API responses, verifier results and database rows were not
intercepted or replaced with synthetic responses for this live run.

The returned context matched existing **User 1 / Restaurant 1 / manager**, including
the expected demo names, currency and timezone. The data remains the existing
synthetic restaurant dataset; a real credential does not make demo operational
data real restaurant observations.

This is one bounded development-backend verification under explicit diagnostic
settings. It does not establish browser login, PKCE/redirect/logout/session behavior,
authenticated CORS, deployed service readiness, public resource authorization,
provider revocation/rotation acceptance, or a complete team milestone.

## Observed results

| Check | Observed result |
| --- | --- |
| Loopback `GET /health` | HTTP 200 |
| `/api/v1/auth/me` without Authorization | HTTP 401 |
| `/api/v1/auth/me` with the real Cognito access credential | HTTP 200; exact intended PostgreSQL context |
| Controlled `/me` responses | `Cache-Control: no-store` |
| PostgreSQL preflight | `transaction_read_only=on`, `default_transaction_read_only=on` |
| Compared public database evidence | Unchanged before/after |
| Temporary HTTP server | Shutdown completed before final comparison |
| Local receipt | Success recorded after all gates passed; source/helper/config manifest matched |

The receipt records User ID, restaurant ID, role, statuses and verification flags.
It does not contain the password, bearer credential, provider subject, email,
connection URL or full response body. The raw receipt and private manifest remain
outside Git; this document records only the sanitized evidence.

## How the check was isolated

- The user entered their current password directly in an interactive Ubuntu
  terminal. The helper rejects password-replacement and additional challenge
  prompts; it never submits a new password or performs provider administration.
- Entered sign-in passwords and tokens remain in process memory and are never
  command arguments or receipt fields. Logging/TLS key logging and process core dumps were disabled for the
  diagnostic process; this is not a promise of complete memory zeroization.
- A private owner-only bundle was retained outside the repository: directory mode
  `0700`, files `0600`. Its manifest checks helper/config hashes and the complete
  current Python app-source set before password acquisition and after execution.
  This is local integrity evidence, not independent cryptographic attestation.
- One explicitly selected private JSON profile pinned the approved original
  `us-west-1` issuer and public client. Limits were diagnostic choices: connect/read
  2 seconds, provider total 5 seconds, cache 300 seconds, refresh cooldown 30,
  failure backoff 15, absence window 5, wait 1, eight waiters, 64 KiB response,
  eight keys and maximum RSA size 4096. These are not installed deployment defaults.
- The actual app was served by Uvicorn on a prebound random `127.0.0.1` port.
  An outer diagnostic allowlist exposed only GET `/health` and `/api/v1/auth/me`;
  business routes, other methods, query inputs and WebSockets were unavailable.
  This wrapper is private test isolation, not an application authorization change.
- A separate Engine pinned the actual loopback PostgreSQL peer, with read-only
  transaction startup options, 5-second statement and 2-second lock timeouts.
  The existing endpoint received a fresh Engine-backed Session on every verified
  request. No SQL was issued through it before the normal freshness guard.
- Separate freshly opened transactions compared all public table rows by count/hash,
  selected public-schema catalog metadata (including trigger enable states), and
  public sequence `last_value/is_called`. The separate read-only preflight observed
  **18 tables / 17 sequences**; the live receipt records coverage categories rather
  than counts. This does not cover the entire PostgreSQL cluster or every catalog.
- The helper required the complete authenticated `/me` response and confirmed server shutdown before
  its final comparison. Incomplete requests or shutdown would produce no success
  receipt and no unchanged-data claim. A larger bounded HTTP read timeout allowed
  provider verification and the database read to finish.

No application code, migrations, environment templates, AWS settings, identity
state, restaurant records or operational data were changed by this verification.
The active link was established by the earlier audited activation task; this run
performed no onboarding or activation.

## Supporting checks, kept distinct

- **27** private diagnostic offline checks passed: current-password-only challenge
  handling, source/config drift, private files, peer restrictions, HTTP allowlist,
  exact context, sanitized failures, shutdown and receipt gates.
- **26** reused sign-in helper offline checks passed. These are helper checks,
  not additional backend product tests.
- The actual read-only helper preflight produced matching public-evidence snapshots
  before the user ran the authenticated HTTP check.
- Astra reviewed the plan and corrected source with no remaining blockers. Its
  password-change restriction and narrower evidence-coverage wording were applied.
- [PR #146 backend CI](https://github.com/sushanthum616/RestroPilot/actions/runs/41282248362/job/124776356719)
  reported **5,909 passed, zero skips**, with one existing dependency warning.
  That implementation result is separate from this live check; no full backend
  suite was rerun for the documentation-only verification handoff. Counts overlap
  and must not be added to imply a larger product suite.

## What is safe to rely on next

The existing verifier, configured app-composition helper, read-only endpoint and
active local identity association have now worked together with one real Cognito
credential over loopback HTTP. PostgreSQL supplied the intended restaurant context.
This context remains a lookup snapshot, not a reusable permission grant.

The smallest next backend dependency is a reviewed, reproducible development
startup/profile handoff using the configured factory. The legacy exported
`app = create_app()` remains unconfigured, and the private diagnostic is not an
installed product launcher. Failed configured construction must not fall back to
the legacy app.

Coordinate browser callback/sign-out/PKCE/session and Bearer handling with Samir.
Current API CORS still omits Authorization; a scoped change needs its own review
and browser acceptance. Keep action/restaurant authorization and agent identity
propagation separate. Public-write rollout remains blocked by policy; existing
unauthenticated restaurant mutations were not protected by this verification.

## Repository references

- [Current-user contract](current-user-api-contract.md)
- [Current-user team handoff](current-user-api-handoff.md)
- [Audited create contract](development-identity-create-contract.md)
- [Audited activation contract](development-identity-activation-contract.md)
- [Configured app factory](../backend/app/main.py)
- [HTTP account-context boundary](../backend/app/api/auth.py)
- [Read-only context resolver](../backend/app/services/current_user.py)
