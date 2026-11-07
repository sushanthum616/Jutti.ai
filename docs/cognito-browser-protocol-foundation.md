# Cognito browser protocol foundation

Status: the offline-tested protocol is connected to the existing browser session.
Live Cognito sign-in, deployment configuration and rollout remain unverified.

## Existing browser session

`session.ts` delegates authorization and callback verification to one
`CognitoProtocol` instance per page lifetime. The existing login, callback and
account pages keep their routes and layout. The session owner publishes account
state only after `/auth/me` confirms membership and the verified credential
remains current and unexpired. Tokens stay in memory.

- Callback values are captured once and scrubbed immediately. Only an identical
  in-flight callback shares a promise; React StrictMode replay cannot exchange
  the transaction twice. A callback page can cancel only its own pending
  operation; unrelated or stale callbacks cannot clear a newer attempt.
- A fresh callback page can consume saved redirect state. Starting over, signing
  out or clearing the session invalidates earlier work, aborts account lookup and
  clears local credentials. The legacy redirect key is discarded, not migrated.
- Clearing without an initialized protocol still removes its saved redirect
  state. If the browser blocks deletion, the current page still clears credentials
  and requires a fresh start before accepting another callback. This in-memory
  guard cannot revoke a retained redirect record across a full reload; matching
  state, the five-minute TTL and provider code reuse rules still apply.
- A stale or aborted low-stock response cannot sign out a newer account. Current
  unauthorized responses retain their existing signed-out behavior.

## Delivered boundary

The adapter uses exact dependencies `oidc-client-ts@3.5.0` and `jose@6.2.15`.
The session owner passes the tab's sessionStorage explicitly. Cancellation
generations are instance-local; replacing the adapter cannot cancel a previous
instance's in-flight result.
It returns an authorization URL or an in-memory
`AccountSession { accessToken, expiresAt }`. Expiration uses epoch milliseconds.
It does not navigate, publish a React session, persist tokens, refresh tokens,
or replace PostgreSQL-backed `/auth/me` identity/restaurant/role authorization.

Only the approved local callback
`http://127.0.0.1:5173/auth/callback` is accepted. The caller must explicitly
supply a canonical Cognito issuer, public client ID and same-region managed
login domain; there is no default environment or secret. Endpoint URLs are
derived exclusively from those trusted inputs, never JWT headers or callback
parameters. A configuration URL is not independent proof of AWS ownership;
trusted deployment configuration remains an operator responsibility.

## Protocol guarantees

- Authorization-code flow with PKCE S256, explicit fresh nonce, query response
  mode and `openid` scope only. No user-info, silent renewal or refresh flow.
- One bounded protocol transaction in the tab's explicitly supplied
  sessionStorage. It contains state, PKCE verifier, nonce, bindings and creation
  time; it contains no returned access, ID or refresh token.
- Five-minute callback-time transaction TTL, including rejection of future or
  malformed timestamps. Consuming matching state precedes code exchange.
  Replays and duplicate callbacks cannot exchange a code twice for the same
  pending transaction. Code reuse across different transactions is rejected
  by the provider, not proven by the client alone.
- A newer attempt or `cancel()` invalidates older in-flight results. This does
  not promise to abort every library network request; it prevents publication
  of their eventual result. Old callbacks cannot erase a newer transaction.
- ID-token RS256 signature and claims verified with the configured issuer's
  JWKS before returning a session: issuer, client audience, subject, expiration,
  issued-at, nonce, ID-token use and authorized-party rules. JWT headers cannot
  redirect key retrieval. Required claims cannot be omitted.
- A usable Bearer access token and a finite future expiry are required. The
  exchange accepts a numeric or numeric-string `expires_in`, rounds the duration
  down to whole seconds and calculates expiry in epoch milliseconds. A provider
  `expires_at` field is ignored, and `expires_in` is required. The result exposes
  only the access token and expiry.
- Failures produce fixed sanitized errors. Raw provider responses, callback
  codes and tokens are never logged by the adapter.

The OIDC library creates the authorization request. After consuming and validating
saved state, the adapter sends the code and PKCE verifier directly to the configured
Cognito token endpoint. Fetch rejects redirects, omits cookies and bypasses caches.
A 15-second abort timer covers the request through response-body reading. The
adapter then verifies the signed ID token against the configured issuer's keys.

These checks validate the browser protocol, not restaurant access. The backend
must independently verify the access token and resolve the active PostgreSQL
identity link and membership.

## Verification and next handoff

Tests use generated test keys and intercepted provider responses, not live
Cognito or development data. They cover claims/signatures, one-use storage,
malformed/expired state, code replay, duplicate callbacks, cancellation and
replacement races, endpoint restrictions and token/expiry handling.

Foundation pre-merge verification: **125 targeted tests passed** and **560 frontend
unit tests passed across 20 files** with two workers. ESLint, TypeScript, source/config
formatting and the production build passed. The repository-wide formatting
command separately flags a pre-existing ignored browser-results JSON artifact;
it was left untouched. These results do not establish live Cognito integration.

After synchronizing with main `f54ee11`, **210 targeted authentication/account
tests passed** and **594 frontend unit tests passed across 23 files**. These
are merged-tree offline results, not a live sign-in acceptance result. ESLint,
TypeScript, PR-file formatting and the production build also passed after sync.

Session integration verification: **234 targeted tests** and **618 frontend unit
tests across 24 files** passed. All **eight mocked desktop/mobile browser cases**
passed, including one token exchange and one account lookup per attempt, denied
membership, logout, and signed-out reload. ESLint, TypeScript, the production
build and formatting of changed files passed. Earlier worker/navigation and menu
timing failures cleared on serial verification with the original timeouts.

The token transport change passed a 628-test frontend run, 39 focused session
and authentication integration tests, eight mocked browser cases, lint and the
TypeScript production build. The final 99-case protocol run includes the
additional regression for HTTP 200 carrying both tokens and an OAuth error.

Live rollout still requires verification of the real provider, exact callback and
logout registration, and approved API/CORS configuration.
The browser suite intercepts the identity provider and backend; it does not
establish live sign-in, real account access or token revocation. No AWS settings,
credentials, runtime flags, database data or public write routes are changed.

## Official references

- [oidc-client-ts v3.5.0](https://github.com/authts/oidc-client-ts/tree/v3.5.0)
- [OpenID Connect ID-token validation](https://openid.net/specs/openid-connect-core-1_0.html#IDTokenValidation)
- [jose JWT verification](https://github.com/panva/jose/blob/main/docs/jwt/verify/functions/jwtVerify.md)
- [Cognito authorization endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html)
