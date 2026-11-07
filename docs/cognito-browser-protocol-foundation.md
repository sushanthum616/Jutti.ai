# Cognito browser protocol foundation

Status: offline protocol foundation only. Connecting this adapter to the existing
React session owner and verifying live sign-in remain separate slices. No AWS
setting, account, database or runtime flag is changed by this implementation.

## Integration after PR #156

Latest main adds Samir's login/callback UI and `session.ts`, which owns a separate
OIDC implementation. This foundation's `CognitoProtocol` is not wired into that
session owner. Resolving the package conflicts preserves main's dependency files
and UI unchanged; it does not consolidate or enable either authentication flow.
Review and agree one protocol owner before replacing or connecting the existing
session implementation. The offline results below apply to this adapter only.

## Delivered boundary

The adapter uses exact dependencies `oidc-client-ts@3.5.0` and `jose@6.2.15`.
The application must keep one protocol instance per tab session and pass that
tab's sessionStorage explicitly. Cancellation generations are instance-local;
recreating the adapter cannot cancel an older instance's in-flight result.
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
- A usable Bearer access token and finite safe future normalized expiry are
  required; the library's seconds-based expiry becomes milliseconds. This is
  not strict validation of raw `expires_in`: the library coerces numeric strings
  and can accept a provider-supplied `expires_at`. Refresh tokens and ID-token
  profiles are not exposed through the session contract.
- Failures produce fixed sanitized errors. Raw provider responses, callback
  codes and tokens are never logged by the adapter.

The installed OIDC library follows token-endpoint redirects by default. Its
15-second request timer bounds waiting for headers, not the entire response body.
This slice does not claim redirect rejection or a whole-response deadline.
Transport behavior must be reviewed and accepted or hardened before live UI
rollout; offline mocked responses do not verify browser/provider CORS.

These checks validate the browser protocol, not restaurant access. The backend
must independently verify the access token and resolve the active PostgreSQL
identity link and membership.

## Verification and next handoff

Tests use generated test keys and intercepted provider responses, not live
Cognito or development data. They cover claims/signatures, one-use storage,
malformed/expired state, code replay, duplicate callbacks, cancellation and
replacement races, endpoint restrictions and token/expiry handling.

Pre-merge local verification: **125 targeted tests passed** and **560 frontend
unit tests passed across 20 files** with two workers. ESLint, TypeScript, source/config
formatting and the production build passed. The repository-wide formatting
command separately flags a pre-existing ignored browser-results JSON artifact;
it was left untouched. These results do not establish live Cognito integration.

After synchronizing with main `f54ee11`, **210 targeted authentication/account
tests passed** and **594 frontend unit tests passed across 23 files**. These
are merged-tree offline results, not a live sign-in acceptance result. ESLint,
TypeScript, PR-file formatting and the production build also passed after sync.

The follow-up integration must consolidate the existing UI protocol owner
before wiring this adapter deliberately. Capture callback values
in memory and scrub the callback address on every outcome. Keep the session in
memory, clear scoped data and cancel pending requests on logout/identity change,
and distinguish backend 401 from authorization denial. Reload/expiry requires a
new sign-in. Managed logout must clear local credentials before redirecting.
Do not expose the current login button as working merely because this primitive
exists.

React routes/provider wiring, live provider verification, callback/logout
registration changes, deployment configuration, token revocation behavior,
public write endpoints and authentication rollout are not completed here.

## Official references

- [oidc-client-ts v3.5.0](https://github.com/authts/oidc-client-ts/tree/v3.5.0)
- [OpenID Connect ID-token validation](https://openid.net/specs/openid-connect-core-1_0.html#IDTokenValidation)
- [jose JWT verification](https://github.com/panva/jose/blob/main/docs/jwt/verify/functions/jwtVerify.md)
- [Cognito authorization endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html)
