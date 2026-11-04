# Frontend integration checkpoint — October 31, 2026

Work preserved before the requested visual redesign.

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
