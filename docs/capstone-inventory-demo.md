# RestroPilot capstone inventory demo

The rehearsal baseline is `c51deb3` on main. It includes both the authenticated
movement-history API (#161) and the browser integration (#164). Record the
actual revision, rehearsal date, machine and results before submission.

## Set up on the rehearsal machine

- Use Python 3.12, Node.js 24 and an already migrated local PostgreSQL demo database. The existing demo manager needs an active identity link to that database’s synthetic restaurant. Confirm the approved Cognito client accepts `http://127.0.0.1:5173/auth/callback` and returns to `http://127.0.0.1:5173/login` on sign-out.
- Use the approved private Cognito profile and database dotenv file outside Git. The backend launcher takes absolute paths. The DB file supplies `DATABASE_URL` for the intended loopback PostgreSQL database. Prepare a second-machine database and its identity link through the team’s approved process before this rehearsal.
- On a fresh checkout, create a backend virtual environment with `python3.12 -m venv .venv` from `backend/`, then install `requirements.txt` with `.venv/bin/python -m pip install -r requirements.txt`. Run `npm ci` from `frontend/`.

Start the backend from `backend/` with the approved private paths.

```bash
CORS_ALLOWED_ORIGINS='["http://127.0.0.1:5173"]' \
CORS_AUTH_CONTEXT_ENABLED=true CORS_LOW_STOCK_ENABLED=true \
CORS_MOVEMENT_HISTORY_ENABLED=true \
  .venv/bin/python -B -m app.dev_auth \
  --auth-config /absolute/private/cognito-profile.json \
  --database-env /absolute/private/database.env --port 8000
```

Set the public browser values in the local frontend configuration. Use the issuer, hosted domain and public client ID of the approved development Cognito client.

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
VITE_AUTHENTICATED_LOW_STOCK=true
VITE_COGNITO_AUTHORITY=<approved issuer URL>
VITE_COGNITO_DOMAIN=<approved hosted domain URL>
VITE_COGNITO_CLIENT_ID=<approved public client ID>
```

Start Vite from `frontend/` with `npm run dev -- --port 5173 --strictPort`. Open `http://127.0.0.1:5173/login` for the walkthrough.

## Check the API before sign-in

Use the actual restaurant ID and Rice ingredient ID for the approved rehearsal
dataset. Both were 1 in the recorded local demonstration.

```bash
export RESTROPILOT_API_ORIGIN=http://127.0.0.1:8000
export RESTROPILOT_DEMO_RESTAURANT_ID=1
export RESTROPILOT_DEMO_RICE_ID=1
set -euo pipefail
api_origin="$RESTROPILOT_API_ORIGIN"
frontend_origin=http://127.0.0.1:5173
restaurant_id="$RESTROPILOT_DEMO_RESTAURANT_ID"
rice_id="$RESTROPILOT_DEMO_RICE_ID"

status() {
  curl --silent --show-error --max-time 5 --output /dev/null \
    --write-out '%{http_code}' "$1"
}

test "$(status "$api_origin/health")" = 200
for path in /api/v1/auth/me \
  "/api/v1/restaurants/$restaurant_id/inventory/low-stock" \
  "/api/v1/restaurants/$restaurant_id/ingredients/$rice_id/inventory/history?limit=50"; do
  test "$(status "$api_origin$path")" = 401
  headers=$(curl --fail --silent --show-error --max-time 5 \
    --dump-header - --output /dev/null --request OPTIONS \
    --header "Origin: $frontend_origin" \
    --header 'Access-Control-Request-Method: GET' \
    --header 'Access-Control-Request-Headers: authorization' \
    "$api_origin$path" | tr -d '\r')
  grep -Fixq "access-control-allow-origin: $frontend_origin" <<< "$headers"
  grep -Eiq '^access-control-allow-headers:.*\bauthorization\b' <<< "$headers"
done
printf '%s\n' 'API liveness, signed-out denial, and scoped CORS passed.'
```

## Rehearse the demo

| Step | Expected result on the recorded synthetic dataset |
| --- | --- |
| Sign in through Cognito | The account page shows Demo Manager, role manager, and verified membership at RestroPilot Demo (Synthetic). |
| Open Inventory reports | Rice is low stock at 5,000 g against a 5,000 g threshold. Chickpeas and Tomato show Threshold not configured. |
| Open the live sales dashboard and use January 15, 2026 for both dates | 1 completed order and USD 27.00 in sales revenue. |
| Sign out and revisit Inventory reports | The app returns to login on sign-out and prompts for sign-in when the report is reopened. |

Rehearse on the second machine and record the results. Capture a short offline
walkthrough after a successful run, using the synthetic account views. Start
recording after sign-in so credentials and the callback URL stay off camera.

### Movement history on a disposable ledger

Run this check separately from the baseline low-stock demonstration. The
receipt fixture increases Rice stock from 5,000 g to 5,106.2500 g, above its
original threshold. Use the [two-page acceptance fixture](inventory-movement-history-api-contract.md#two-page-acceptance-fixture)
in a disposable local database with an approved linked demo manager.

1. Sign in and open **Inventory reports → Inspect ingredient** for Rice. Verify
   that page one shows 50 receipts of 2.1250 g each.
2. Click **Older movements**. Verify that page two shows the single 5,000 g
   opening entry and that **Older movements** is disabled.
3. Check that both pages show saved and ledger balances of 5,106.2500 g and a
   difference of zero. The UI displays the balances as 5106.25 grams.
4. Sign out from **My account** and reopen **Inventory reports**. Verify that
   the sign-in prompt appears and the history controls and rows are hidden.

## Evidence

- The API preflight in this guide passed on a temporary copy of the merged backend at `2e0bff2`. It verified health, signed-out `401` responses and scoped CORS without a PostgreSQL or Cognito connection.
- Earlier live results cover the synthetic manager and restaurant on the original machine. The second-machine rehearsal and its recording are pending. [Sign-in and low-stock evidence](https://github.com/sushanthum616/RestroPilot/blob/2e0bff2/docs/live-browser-low-stock-verification.md) · [Sales evidence](https://github.com/sushanthum616/RestroPilot/blob/2e0bff2/docs/live-dashboard-verification.md)
- On November 12, 2026, the paired history browser rehearsal passed on
  Sushant's machine with real Cognito and a disposable copy of the synthetic
  PostgreSQL demo at Alembic revision 54e79c2ab610. Backend 52fa5e4 and frontend
  8a5c580 match the corresponding application trees in c51deb3. The fixture
  cursor was 2. Both history pages and the sign-out check passed. A signed-out
  API request returned 401. The temporary database was removed after the run,
  and the original database snapshot matched before and after.
  [Live rehearsal results](https://github.com/sushanthum616/RestroPilot/pull/164#issuecomment-6845119482)
- This is a loopback setup. A hosted demo requires the separate hosting and API authorization decisions in the project roadmap. [Deployment milestone](https://github.com/sushanthum616/RestroPilot/blob/2e0bff2/docs/milestone-roadmap.md#m9--deployment-documentation-and-capstone-showcase)
