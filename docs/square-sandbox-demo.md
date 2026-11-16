# Local Square Sandbox preview

The Square demo startup mode serves health, account context, authenticated low-stock and ingredient history, and a read-only Square orders preview. It binds to `127.0.0.1`. The existing development command still serves the regular API when the Square config option is omitted.

## Run the preview

Create a private JSON file outside Git, owned by the account running the server, with mode `0600`. Add one entry for each enrolled demo restaurant. Use the restaurant ID returned by that manager's `/api/v1/auth/me` and the Square Sandbox location assigned to that restaurant. The examples are placeholders. Use a Sandbox OAuth token with `ORDERS_READ` plus any mandatory Square permission. Keep it server-side.

```json
[
  {
    "restaurant_id": 2,
    "location_id": "VerifiedSandboxLocation",
    "access_token": "replace-with-private-sandbox-token",
    "timezone": "UTC",
    "currency": "USD"
  }
]
```

Each restaurant and location may appear only once. Currency must match the verified restaurant record. The configured Square timezone determines the local calendar day for order closing timestamps and is returned with the preview. It may differ from the restaurant's display timezone.

From `backend/`, use the existing private Cognito and database files for the isolated demo database.

```bash
CORS_ALLOWED_ORIGINS='["http://127.0.0.1:5173"]' \
CORS_AUTH_CONTEXT_ENABLED=true CORS_LOW_STOCK_ENABLED=true \
CORS_MOVEMENT_HISTORY_ENABLED=true \
  .venv/bin/python -B -m app.dev_auth \
  --auth-config /absolute/private/cognito-profile.json \
  --database-env /absolute/private/database.env \
  --square-sandbox-config /absolute/private/square.json
```

Request `GET /api/v1/pos/square-sandbox/preview?date=2026-11-14` with the signed-in manager's Cognito access token. The server resolves current PostgreSQL membership on each request. Active owners and managers can use their restaurant's configured preview. The date is the only request input. Restaurant/location overrides are rejected. A restaurant with no configured connection gets `404`.

The summary returns the restaurant ID, Square local date, timezone, currency, completed-order count and Square order total as a string in minor units. For the Harbor Kitchen test order, the expected count is `1` and amount is `"1200"` in `USD`. That is Square's reported order total. The preview makes no Square writes and imports no data into operational tables.

The reader was verified directly against Harbor Kitchen on November 14, 2026. Automated API tests use two simulated accounts and Square responses. Live acceptance of the authenticated route still requires a privately configured demo restaurant and its linked manager. To verify both accounts live, map two different Sandbox locations, sign in as each manager, and compare the preview with the test orders from the corresponding location. The restricted API exposes neither the legacy restaurant routes nor the live sales dashboard, and the React POS screen remains pending.

## Enroll a second demo manager

Use a newly created local PostgreSQL database with a name of the form
`restropilot_square_demo_<12 lowercase hex characters>`. Use an isolated
copy of the synthetic demo with the first manager and identity link
already present. Keep the usual development database separate. Add a separate
synthetic restaurant and an active manager in the isolated copy. Use their actual
database IDs in the private enrollment policy.

Have the second manager complete Cognito first sign-in in the existing development
pool. Verify their exact Cognito subject differs from the first manager's subject
before preparing either policy. Use the existing local audited runner and its
[private enrollment workflow](development-identity-create-contract.md).
For the second manager, use the following policy kinds.

- `restropilot-square-demo-identity-create` creates a disabled link. The private
  policy binds the provider username and subject to the exact second user and
  restaurant in the isolated database. Both IDs must be greater than 1.
- `restropilot-square-demo-identity-activate` requires a separate private policy
  and command reference. Use the actual link ID returned by the create receipt
  and expected version 1. The link ID must be greater than 1.

The runner checks the exact local PostgreSQL database and verifies the Cognito user
is enabled and confirmed. Linking and activation use the same audited services
as the first manager. The account-to-restaurant assignment is verified end to end
when each manager signs in and `/api/v1/auth/me` returns the expected restaurant.
