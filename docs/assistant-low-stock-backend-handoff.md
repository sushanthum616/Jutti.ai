# Backend handoff for restaurant-specific low-stock answers

Prepared November 15, 2026 from main `29346fb`. The backend account and
low-stock reads are implemented. The assistant integration below is a proposal
for Sushant, Ronish and Samir to review together. The current agent still uses
server-configured restaurant scope.

## First demo question

**What ingredients are running low at my restaurant?**

Answer from saved stock and configured thresholds. Report only facts from the
signed-in manager's restaurant and link to its protected Inventory Reports
screen. This first answer covers current inventory; forecasts have a separate
data and API handoff.

## Existing backend sequence

Use the explicitly configured authenticated development launcher and the
approved backend origin. Use the signed-in user's Cognito **access token** as
one `Authorization: Bearer` header on both requests.

| Step | Existing API | What the consumer uses |
| --- | --- | --- |
| Resolve the account | `GET /api/v1/auth/me` | `restaurant.id` from verified PostgreSQL membership. Owners and managers may continue to the report. |
| Load the assessment | `GET /api/v1/restaurants/{restaurant_id}/inventory/low-stock` | Supply the resolved ID in the path. Send no query or body. Check that the response `restaurant_id` matches the account. The backend checks membership again for this request. |
| Prepare answer evidence | Successful low-stock response | Keep exact quantities as strings and retain units and timestamp. Use `low_stock` for alerts. Explicitly distinguish unrecorded stock, missing thresholds and an empty ingredient list. |

A rejected or expired credential returns 401. Unusable membership, staff report
access and a foreign restaurant path return 403. Treat these as access failures.
Other non-success or inconsistent responses mean the assessment is unavailable.
A successful assessment can contain no low-stock ingredients while still having
ingredients with unknown stock or missing thresholds. Use the detailed
[account contract](current-user-api-contract.md) and
[low-stock contract](inventory-low-stock-api-contract.md) for payloads and errors.

## Integration decisions and ownership

- **Sushant:** Keep the backend as the source of membership and report
  authorization. Provide the configured backend origin and these two existing
  reads for the paired rehearsal.
- **Ronish:** Restrict the signed-in assistant mode to the protected low-stock
  tool for this slice. Resolve account context per question, before invoking the
  graph, and use a request-local tool with that scope. The question and model
  output cannot supply a restaurant ID. Keep the access token in the trusted
  HTTP client layer and out of prompts, tool arguments, evidence, logs and traces.
  Fail closed on access or scope failures. The signed-in mode must never fall
  back to the existing environment-scoped tools.
- **Samir:** Connect the signed-in browser flow after the team reviews the agent
  credential path and exact trusted origin. Ensure the result is discarded on
  logout or account change. The current evidence allowlist omits `/inventory/reports`.
  Coordinate adding support with Ronish and verify that the link opens the
  protected report for the same signed-in account.

The backend's existing browser credential contract does not cover the standalone
agent origin. Agree on ingress and server-to-server transport before attaching
a real token to an assistant request. Keep the configured backend origin fixed,
block redirects for credentialed reads, and keep the existing unauthenticated
agent endpoint local.

## Verification

The backend regression test runs the two-read flow for two concurrent synthetic
managers using signed test credentials, the actual HTTP handlers and controlled
repository facts. It checks distinct report contents, 403 for both cross-scope
requests before report lookup, and 401 for signed-out and expired requests.

For final acceptance, run the Assistant UI with both linked demo managers. Ask
the same low-stock question simultaneously and compare each answer and evidence
link with its protected report. Ask for the other restaurant explicitly and
confirm its facts cannot appear. Verify expired or signed-out requests never
reach the graph and that an unavailable report produces an unavailable answer.
That paired browser and agent check is still pending.
