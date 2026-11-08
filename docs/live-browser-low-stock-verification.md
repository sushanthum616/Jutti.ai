# Live browser account and low-stock verification

November 8, 2026 · Backend verification with the existing synthetic demo manager

Application revision: `edf8f9b`, which includes the
[Cognito session integration](https://github.com/sushanthum616/RestroPilot/pull/158)
and the [token transport fix](https://github.com/sushanthum616/RestroPilot/pull/159).

## Development setup

The React app ran on `http://127.0.0.1:5173` and the configured FastAPI
development launcher ran on `http://127.0.0.1:8000`. The existing development
Cognito app client accepted `/auth/callback` and `/login` on the frontend
origin as the callback and sign-out return, respectively. The browser used
managed sign-in with the existing Demo Manager identity. The API used the
existing local PostgreSQL synthetic dataset for RestroPilot Demo (Synthetic),
restaurant 1. The two scoped CORS policies and the authenticated report were
enabled for the temporary run.

## Observed results

| Check | Observed result |
| --- | --- |
| API and browser startup | `GET /health` and the React login page returned `200`. |
| CORS preflight probes | Explicit OPTIONS requests confirmed the API allowed the frontend origin and the `Authorization` header for `GET /api/v1/auth/me` and `GET /api/v1/restaurants/1/inventory/low-stock`. |
| Signed-out API requests | Both protected reads returned `401` without credentials. |
| Live sign-in and account | Cognito returned to the React app. The account page displayed Demo Manager, role `manager`, and verified membership at RestroPilot Demo (Synthetic), restaurant 1. |
| Live inventory report | The account report displayed the verified restaurant context and ingredient rows with both `Low stock` and `Threshold not configured` statuses. |
| Sign-out and report gate | Sign-out returned to `/login`. Reopening the report displayed a sign-in prompt in place of the account report. |
| Cleanup and preservation | Both temporary processes stopped. The before-and-after read-only database snapshots matched for public table rows, selected schema metadata, and sequence state. The source checkout was clean at the end of the run. |

The first callback arrived after the temporary servers stopped. The successful
verification used a fresh sign-in after restarting them.

## Evidence boundary and handoff

This run verifies the loopback browser flow for one development manager and
their own restaurant report. The recorded evidence is the rendered account and
report state, the startup and signed-out HTTP checks, and the database snapshot
comparison. This narrative record contains no shared screenshot or request/response
trace. Independent ingredient quantity reconciliation, cross-restaurant denial,
expired-session behavior, and token revocation were outside these checks.

The team can use this result as live frontend/backend evidence in the
[low-stock handoff](inventory-low-stock-handoff.md#9-pending-acceptance-and-evidence-ownership).
The agent/tool trace and team milestone sign-off are separate acceptance items.
Any broader authorization or public deployment still follows the
[existing rollout boundaries](low-stock-browser-cors.md#4-remaining-integration-and-release-gate).
