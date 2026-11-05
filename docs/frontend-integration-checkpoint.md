# Frontend integration checkpoint — October 31, 2026

Historical checkpoint preserved before the requested visual redesign. The
November 5 consumer update below records the later approved implementation.

Implemented: read-only /auth/me adapter with strict account-context validation,
Bearer access-token transport only to that endpoint, no storage/cookies/redirects,
and sanitized denied/unavailable/expired/cancelled/timeout states. It is not yet
connected to a Cognito callback or sign-in UI and grants no operational access.

Inventory reports at /inventory/reports use merged low-stock, movement-history
and gross recorded-waste contracts. Includes explicit dates, scoped IDs, cursor
paging, exact decimal display, missing versus zero values, errors/retry and stale
request cancellation. Previously saved work was recovered without dropping stashes.

Verification: 404 unit/component tests and production build passed; four controlled
browser checks passed on desktop/mobile in light/dark themes. These are not real
backend/database/model verification. Configured low-stock acceptance remains open.

## Login dependency and proposal

Issue #134 supplies the public Cognito client ID but no verified callback or
registered logout destination. Real self-registration is disabled for the MVP.
Propose development callback http://127.0.0.1:5173/auth/callback and post-logout
http://127.0.0.1:5173/login, matching the existing frontend server origin. These
routes/registrations are proposed, not implemented or registered. Confirm with
Sushant before activation. No deployed origin is assumed.

Propose authorization code + PKCE S256 and state validation; use a maintained
OIDC client after dependency/session review. Keep tokens in memory; only a bounded
one-use transaction verifier/state in session storage for redirect completion.
Reload should require a new provider authorization round trip, not imply a durable
app session. Confirm scope, refresh/expiry policy and logout cleanup with backend.
Never infer membership from provider claims or browser input; use /auth/me.

Remaining dependencies: managed-login domain, approved URLs/scopes/session policy,
backend Authorization CORS, configured auth runtime and audited activated identity
links. Operational API authorization and separate agent identity propagation are
still independent. Do not label existing open operational pages private accounts.

Other work: real dashboard/Assistant paired evidence needs the approved running
services. Finance/menu reporting and ML forecast service integration need reviewed
contracts that match their UI semantics; CRUD reads alone do not establish profit,
menu performance or forecast service outputs. Dataset/migration holds remain.

No AWS, database, migration or dataset changes were made.


## Account-scoped low-stock consumer — November 5, 2026

Branch `feature/frontend-low-stock-consumer` starts from PR #143 at
`a5059e8`. The exact waste-summary browser assertion is corrected in
`3121723`. This slice adds the report consumer that a verified sign-in
bootstrap can supply with an in-memory access token and expiry timestamp in
epoch milliseconds.

`App` accepts a `reportsAccess` value. The explicit checkpoint default keeps
the existing pre-rollout report screen available. To select the protected flow,
supply `{mode: 'account', session}`. A null session displays the sign-in
prompt. The report component itself defaults to signed-out account mode.
An account failure stays in account mode.

Account mode resolves `GET /auth/me`, uses its restaurant membership, and
allows an owner or manager to request the low-stock report. It presents a
staff-access message for staff accounts. The report request uses the same
opaque access token and verifies that the returned report matches the account's
restaurant. The backend remains authoritative for permissions on every read.

The shared account transport limits credential use to the two scoped reads.
It validates a secure configured API base, omits cookies, disables caching and
rejects redirects. Errors are sanitized. Report rendering reuses the existing
exact-quantity and status validation. History and waste retain their existing
transport behavior.

Session changes reload account context. Logout, expiry and account refresh
unmount report content, cancel requests and suppress late results. The sign-in
owner must clear its in-memory credential and other workspace caches on logout.
This consumer receives that session from its caller. Callback handling,
provider logout and global workspace-session management remain integration work.

PRs #143, #153 and #154 have since merged into main `f0abcab`. This feature
integrates that main and retains Samir's waste-summary assertion. Its frontend
production source, configuration and dependencies match the source tested below.

Before live account reports are enabled, the approved login bootstrap must pass
account mode into the running application. The current App bootstrap explicitly
selects checkpoint mode, whose anonymous low-stock request receives a denial
from the private backend. Coordinate provider/session wiring through issue #134.
Actual provider configuration and browser acceptance retain their existing
approval gates.


### Consumer verification

- All **435** frontend unit/component tests passed with two workers, including
  **31** new account-consumer cases and normal App-route wiring.
- All **68** regular browser cases and **12** agent-browser cases passed with
  one worker and zero retries. These use controlled service responses.
- After integrating main, all four report browser cases passed again using
  Samir's retained selector. These cases overlap the 68-case suite.
- Formatting, ESLint, TypeScript and production build passed.
- Earlier high-concurrency local runs hit test timeouts. The passing runs used
  bounded concurrency with the original assertions and per-test timeouts.
- Astra reviewed the consumer source and main-integration plan with no blockers
  after the expiry-timer and account-sidebar corrections.

The new tests cover the two credentialed reads, server-derived membership,
owner/manager eligibility, staff and server denial, response scope/format,
empty versus unavailable data, unsafe API targets, pre-aborted requests,
expiry and long deadlines, account refresh, token replacement, pending requests,
logout cleanup and late responses. Browser coverage exercises the existing
checkpoint UI. The account consumer is exercised through controlled React/App
tests pending the sign-in bootstrap and real browser acceptance.
