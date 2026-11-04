# Browser account and Assistant checkpoint — November 4, 2026

## Delivered source changes

Branch: `feature/frontend-product-redesign`, stacked PR #144 over #143.

- Assistant: centered empty-state prompt, New chat and selectable recent conversations.
  History is memory-only for this page; it is not a persistent chat service and
  previous turns are not sent as model context. Evidence, recommendation review,
  cancellation, retained failed input and separate agent base URL remain intact.
- `/login`: provider sign-in entry activates only when all public configuration is
  supplied on the approved origin. Passwords and verification remain at Cognito.
- `/auth/callback`: authorization code + PKCE S256 using `oidc-client-ts` **3.5.0**;
  nonce/state correlation and one-use, ten-minute bounded session-storage transaction.
  `jose` **6.2.15** additionally checks RS256 identity-token signature, issuer,
  audience, expiry and required identity claims against the configured issuer JWKS.
  Callback query parameters are removed from browser history immediately.
- Requested scope: **openid only**, a subset of the previously reported client
  scopes. No AWS scopes or provider settings were changed. No refresh-token flow.
- Only the access token is passed to `GET /api/v1/auth/me`. PostgreSQL membership
  supplies the rendered user, role and restaurant at `/account`. Failed lookup
  cannot produce a demo or authenticated account. Credentials stay in memory.
- Expiry/logout clears account state and remounts scoped application state; pending
  account requests are cancelled and late callbacks ignored. Reload requires a new
  authorization round trip. Provider logout is used when configured; this does not
  claim immediate revocation of previously issued JWTs.
- Opt-in `VITE_AUTHENTICATED_LOW_STOCK=true` prepares the consumer for #153. It uses
  verified `/me` restaurant membership, rejects staff/foreign/signed-out access,
  sends Bearer only to the configured backend low-stock route, disables redirects
  and caching, and cancels/rejects stale reads. Existing response validation remains.
  Default remains false pending the coordinated backend/CORS rollout. Do not deploy
  this switch against an unapproved runtime; it is not a replacement for server auth.

## Exact development configuration and live gates

Frontend origin: `http://127.0.0.1:5173` (no port fallback).
Callback: `http://127.0.0.1:5173/auth/callback`.
Provider logout destination: `http://127.0.0.1:5173/login`.
Normal backend default remains port 8000; agent remains separate on port 8001.
Mocked login tests use `http://127.0.0.1:8000/api/v1`.
Confirm the real API base with Sushant before the joint run.

Public environment keys in `frontend/.env.example`:
`VITE_COGNITO_AUTHORITY` (user-pool issuer), `VITE_COGNITO_DOMAIN` (managed login
origin), `VITE_COGNITO_CLIENT_ID` (public client), `VITE_API_BASE_URL`.
No filled provider settings, tokens, passwords or database credentials are committed.

Sushant's issue #134 comment approves implementation/local tests, **not** AWS URL
registration, origin enablement or deployment. Those operations were not performed.
A real Cognito → browser → FastAPI → PostgreSQL acceptance run remains blocked by
that separate approval/configuration. Low-stock cross-origin Authorization also
needs its own backend policy/enablement; `/me` CORS alone is insufficient.
Self-registration remains disabled for the agreed MVP. Existing operational APIs
and the agent still need separate authorization boundaries. Do not describe all
operational pages as private merely because account sign-in exists.

## Verification and PR corrections

- 438 unit/component tests passed, including 17 mocked session-lifecycle cases,
  eight actual OIDC-library/cryptographic protocol tests with simulated HTTP,
  and nine protected-read tests. These are not real Cognito evidence.
- Six desktop/mobile browser auth tests passed with a simulated provider, signed
  test JWTs, simulated JWKS and `/me`: successful membership, denied membership,
  logout, invalid callbacks and signed-out report gating.
- General browser suite: 71/72 passed initially; the remaining test expected the
  removed desktop sidebar. After fixing it, all 12 targeted public-page, product
  and chat-history checks passed. Other corrected failures: exact period text
  retained and gross-waste assertion scoped to its complete summary.
- Build, TypeScript, lint and formatting checked. CI auth suite added with isolated
  test configuration. No real users, AWS resources or database data were modified.
- Inventory assertion fix is also carried to #143 (commit `8e2d471`); #144 retains
  the same change. Neither PR is merged by this work.

## Project completion still outstanding

Real sign-in acceptance and authorized own-restaurant low-stock/foreign/staff checks;
paired real dashboard/Assistant evidence; configured low-stock acceptance and
inventory history/waste team acceptance; approved finance/menu/forecast service
contracts and broader API/agent authorization. Dataset and migration holds remain.
This is a frontend integration checkpoint, not a declaration that the capstone or
Milestone #2A is complete.

Dependency audit reports 16 advisories (12 moderate, four high) in existing toolchain
and application packages, including Vite, Vitest, ESLint and Zod. Neither added auth
library appears in that report. These advisories were not automatically force-fixed;
compatibility-reviewed dependency updates remain separate unfinished work.

## Final local checkpoint and execution blocker

The final unit run passed 438 tests; build, TypeScript and lint passed. All 12
controlled live-mode Assistant browser tests passed after updating the navigation
helper for the new desktop menu. Six simulated login browser tests passed after
final session/replay cleanup. The general browser suite's previously failing
public navigation test passed in the targeted rerun, along with the new chat
history checks. The subsequent full general-suite rerun did not execute: automatic
approval review hit an account usage limit. This was a review-service failure,
not a finding that the command was unsafe. Final combined GitHub CI remains to be
verified after publishing this checkpoint. The final small CSS specificity change
still needs a refreshed visual capture; earlier preview images are not proof of
that final styling.

The #143 inventory-test fix was pushed as `8e2d471`. The new Assistant/auth work
is preserved locally on `feature/frontend-product-redesign`; no merge, force-push,
AWS registration, live CORS enablement, database or dataset changes were performed.

## Resumed verification and publication — November 4, 2026

Approval review became available again. The previously blocked full general
browser suite passed **74/74**. The actual screenshot review identified collapsed
empty-chat content; corrected its flex sizing and added an in-viewport assertion.
All six focused desktop/mobile visual/history checks then passed, and the final
light/dark conversation and empty-state captures were refreshed and inspected.
The earlier approval-service blocker is resolved.

Implementation commits `e61d94d`, `fa7dacf` and `d993e47` were pushed to #144.
Its description now includes the exact implementation handoff for Sushant.
All four checks on #143 were confirmed green after its inventory-test fix.
Final #144 GitHub checks must be read at the latest commit, not inferred from local
checks. Real provider registration/CORS and live team acceptance remain pending.

## Product workspace makeover — November 4, 2026

The earlier palette-only iteration was rejected during review. The subsequent
implementation changes page structure as well as styling:

- Dashboard/Assistant desktop shortcut rail; mobile retains the accessible drawer.
- Overview metric cards, separate sales/attention panels, channel-mix chart and menu table.
- Live reporting controls above the result area and inventory actions as cards.
- Landing split hero with an interactive Sales/Inventory/Assistant walkthrough,
  a receipt visual, relative stock bars and a conversation/evidence preview.
- Account entry split into an introduction and functional account/demo choices.
  Missing provider configuration explains the next steps instead of a dead button.
- Neutral light/charcoal dark surfaces, system sans-serif type and blue actions.

The walkthrough values are explicitly illustrative; stock bars compare displayed
quantities and do not claim capacity or threshold acceptance. The dashboard demo
uses existing fixtures. Backend, agent, account authorization and data contracts
are unchanged. Real sign-in and paired live agent acceptance retain their existing
configuration/operational blockers.

Validation: build, lint, formatting and 438 unit/component tests passed. All 18
focused browser checks passed, including light/dark accessibility, responsive
layouts, chat history and walkthrough interactions. The remaining 58 general browser regressions also passed (76 total across two
non-overlapping runs). Screenshots in
`docs/evidence/product-redesign/` were refreshed for landing, overview, Assistant
and login; these are visual/controlled-response evidence, not live model/database
evidence. The prior GitHub checkpoint at `664cd84` had all four checks green;
that result does not establish CI status for this new change.
