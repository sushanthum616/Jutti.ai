# Square Sandbox prerequisites and where to check

Update: the owner has since run two reviewed metadata-only schema diagnostics.
See the [schema incompatibility assessment](phase-b-square-schema-incompatibility.md)
for results and the current stop gate. The setup guidance below records the
earlier offline delivery; no operational provider request or mapper is enabled.

No local Square configuration was found in the checked project environment files or
known RestroPilot private configuration directories. This is not proof that no token
exists anywhere; broad disk/history/credential-vault searches were not performed.
The Square application in Developer Console is different from a local secret file.
The earlier offline foundation did not read, create, print or commit credentials.
The later owner-run diagnostics read hidden token input privately in memory; they
did not save or print it.

## Square account setup (owner action, not executed by RestroPilot)

1. Sign in to Square Developer Console, open the approved RestroPilot application,
   and select Sandbox, then OAuth and Test account authorizations.
2. Inspect Harbor Kitchen's authorization. If an older authorization has broad
   permissions, revoke/reissue it deliberately; do not use an unrestricted personal
   access token for this check.
3. Authorize only ORDERS_READ, ITEMS_READ and MERCHANT_PROFILE_READ as required by
   the verified projection. Never add PAYMENTS_READ or customer/write scopes for
   this initial adapter. Save the selected-scope test account authorization.
4. Keep the token in the Square console or approved private local handling, never
   chat, source code, screenshots, frontend settings or terminal command arguments.

Official [Sandbox authorization instructions](https://developer.squareup.com/docs/devtools/sandbox/overview)
and [permission definitions](https://developer.squareup.com/reference/square/enums/OAuthPermission).

## Schema verification before writing the operational query

Open https://developer.squareup.com/explorer/graphql, select Sandbox, then Docs /
Documentation Explorer. Inspect the required root fields, arguments and nested
field types/nullability. Record only schema metadata, not tokens or order bodies.
A schema export button was not verified; do not invent an export workflow.

Authenticated introspection or a business query is a provider request. Before one
is executed, verify the approved application/account, environment, needed read-only
scopes, private credential handling, intended location and query privacy review.
This delivery does not execute or enable either request.

## Proposed private local configuration, not production storage

If a private file is chosen later, use a user-owned directory outside Git such as
`~/.config/restropilot/` (0700), with a new `square-sandbox.json` file (0600, no
symlinks, no overwrite). A reviewed helper should read the token using a hidden
prompt rather than echo or command-line arguments. Do not paste token values here.

The future configuration must identify Sandbox/application, merchant and location,
exact read scopes, an approved local restaurant binding and protected token source.
The current SquarePosAdapter does NOT consume such a file; creating it alone will
not connect the application. There is no production credential store in Phase B.

## Next gated work

Verify current schema and selected fields, review the smallest query, run separately
approved Sandbox verification, then implement the actual Square projection mapper
and rerun contract/privacy/pagination tests. These are outstanding Phase B tasks,
not Phase C synchronization. Phase C remains separately gated.
