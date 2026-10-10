# Public landing page and sign-in foundation

Checkpoint: 2026-10-10. Branch: `feature/frontend-sign-in`, based on `f817bd7`.

The requested first slice is a public landing page explaining what RestroPilot
is, what it does and how it helps, with a login entry point. This is separate
from PR #88 and does not complete authentication or Milestone #2A acceptance.

## Delivered UI

- `/`: public introduction, sales/inventory/Assistant feature descriptions,
  benefits, clearly illustrative workspace graphic, preview limitations and demo
  and sign-in links. No API calls are needed to view this page.
- `/login`: responsive sign-in entry page with light/dark/system appearance.
  Sign-in is explicitly unavailable pending integration. No password field,
  invented session, identity cookie, token storage or fake successful login.
- `/dashboard/demo`: existing overview moved from `/`; its data and interactions
  are unchanged. Overview navigation and the live dashboard's demo link follow
  the new route. Workspace branding links back to the public homepage.
- Existing live routes remain available. A public page and a disabled sign-in
  button do **not** secure the application or API.

## What real individual workspaces still need

The agreed provider is Amazon Cognito. PostgreSQL owns user roles and restaurant
membership. Read [the current architecture](identity-admin-invocation-design.md)
alongside [the historical linkage proposal](cognito-user-linkage-design.md);
the proposal's old "not implemented" persistence statement predates the current
identity-link models and create-only helper. Those foundations do not yet provide
HTTP authentication.

| Owner | Next deliverable |
| --- | --- |
| Backend/database with team AWS owner | Confirm the Cognito environment, public client configuration, registered frontend callback/logout URLs, intended credential/session mechanism, API verification and browser CORS requirements. No client secret belongs in frontend configuration. |
| Backend/database | Provide an authenticated current-user contract, resolving the verified identity to an active linked PostgreSQL User and its restaurant/role. Contract path and response shape are still to be agreed, not assumed implemented. |
| Backend/database | Enforce restaurant scope on **every** applicable read and write, including list/detail endpoints and existing unauthenticated mutations. Reject forged IDs, missing/expired credentials and disabled or unlinked users. A restaurant picker is not authorization. |
| Backend/database | Establish trusted account provisioning and link activation. Do not infer restaurant membership from email, source dataset keys or client input. No automatic signup/role promotion is introduced by this UI. |
| Frontend | Connect the approved sign-in flow, session restoration/expiry, sign-out, protected routes, user/restaurant header and loading/access-denied/unavailable states after the contract is agreed. Clear scoped data and cancel stale requests on logout or identity change. |
| AI/agents | Agree authenticated identity and restaurant propagation to the separate agent service. Its existing server-configured restaurant is not a per-user access boundary. Verify evidence destinations retain authorized scope. |

Current `User.restaurant_id` represents one restaurant membership per user.
Multiple staff can share a restaurant workspace with different database roles;
separate personal UI does not require duplicating the dashboard for each user.
If one login must manage multiple restaurants, agree a membership model first.

Relevant code: `frontend/src/app/App.tsx`,
`frontend/src/app/RestaurantProvider.tsx`, `frontend/src/services/apiClient.ts`,
`backend/app/main.py`, `backend/app/models/user.py`,
`backend/app/models/user_identity_link.py` and
`backend/app/services/user_identity_create.py`.

## Acceptance before calling sign-in complete

1. Provision two approved test users in different restaurants; each sees only
   the restaurant and data authorized by the backend, including direct API calls.
2. Altering URL/body restaurant or object IDs cannot expose another restaurant's
   records. Roles and active state are checked server-side.
3. Refresh, expiry, logout, cancelled login, unmapped/disabled identity, backend
   unavailability and timeouts have clear behavior. Old data never appears under
   the next signed-in identity.
4. Dashboard and Assistant return facts and evidence for the same authorized
   restaurant. Record the real configuration and results without credentials.
5. Distinguish visual/browser-fixture evidence from live identity/database/model
   evidence. The current public-page checks establish only UI behavior.

## Verification for this slice

Passed locally: frontend typecheck, lint, formatting, **319 unit tests**, production
build and **44 desktop/mobile browser checks**. Browser checks used installed
Chrome through a temporary local Playwright configuration; repository CI retains
its existing bundled Chromium configuration. No browser or package was installed.
New coverage checks public navigation, no service requests on public pages,
disabled sign-in, existing demo entry, theme persistence, accessibility and
horizontal fit at 320px and 820px. Existing reporting-period and CSV-export checks
pass at the new demo route. Light/dark desktop and phone screenshots were also
visually inspected locally; these are UI previews, not live authentication evidence.

No dependencies, AWS resources, accounts, databases, migrations or datasets are
created or changed by this slice. The dataset hold and separate operational
migration approval remain in effect. PR #88's paired live check remains separate.
