# Development-only audited identity creation

## Scope and approved administrative boundary

This slice implements one internal create-disabled transaction and an explicit
local development runner. It creates neither a public endpoint nor a production
administrator role. It does not activate a link, change User activity/membership/
role, perform order/inventory writes, or change AWS resources.

For this development environment the selected operator is the actual WSL Linux
principal `sushant10`, real and effective UID `1000`, under Ubuntu 24.04 on WSL.
The user delegated the concrete choice after reviewing this restricted mechanism.
The runner checks OS facts, never request-supplied operator identity. An enrolled
OS principal is the trust boundary: it is not proof of the human's personal
identity and cannot prevent that same authorized user from editing local policy
or source. No SSH host, two-person workflow or production recovery system is added.

The runner is restricted to the approved original Cognito issuer in `us-west-1`,
its development app-client metadata, and existing PostgreSQL User 1 / Restaurant 1
with the unchanged active `manager` role. It verifies those local facts again
under the User lock on every attempt, including successful-command replay. An
owner/manager role by itself grants no identity-administration authority.

## Trusted local policy and provider evidence

The enrollment is an explicit private JSON file outside the repository. It must
be a regular, non-symlink file owned by UID 1000 with mode `0600`, inside a
non-symlink private parent directory owned by UID 1000 with mode `0700`. Unknown
or duplicate fields, invalid bounds and mismatched fixed scope are rejected.
No credentials, passwords or tokens belong in this policy.

Required fields are: `version`, `kind`, `linux_user`, `uid`, `user_id`,
`restaurant_id`, `role`, `is_active`, `region`, `pool_id`, `client_id`, `issuer`,
`subject`, `provider_username`, `database_host`, `database_port`, `database_name`.
The version is 1 and kind is `restropilot-development-identity-create`. Exact
provider subject/username and the selected database name remain private local
values; never commit a filled enrollment file.

The association combines the user-approved local target with the provider-created
exact subject. Before invoking the transaction, the runner reads that existing
Cognito user using the fixed regional HTTPS endpoint and requires the same `sub`,
`Enabled=true` and `UserStatus=CONFIRMED`. Email/name matching is never used.
This provider readback is not app-client token authentication, email verification,
a fresh interactive credential check, or proof of application administrator status.
The pinned client ID is enrollment metadata; `AdminGetUser` does not validate it.

The runner reads `DATABASE_URL` only from an explicitly selected dotenv file,
without inherited environment fallback or interpolation. It permits only
`postgresql+psycopg`, `127.0.0.1:5432`, the exact enrolled database name and no URL
query overrides, and checks the actual PostgreSQL peer is `127.0.0.1`. URLs and
provider responses are not printed. Existing secret files are not modified.

## Internal transaction and evidence

`create_user_identity_link(session, request, *, authorize)` requires a fresh,
dedicated Engine-bound PostgreSQL READ COMMITTED Session and an independently
trusted authorizer with no default. The authorizer receives the validated request
and frozen, locked User facts; it receives no Session. It must independently
verify operator permission, exact identity association and approved local scope.
Merely constructing a callback or providing an audit string proves no authority.
The local runner supplies the scoped administrative boundary described above.

The service owns begin/commit/rollback and returns only after commit succeeds.
Lock order is **global command advisory lock -> User -> identity link(s)**.
Future compatible lifecycle writers must retain that namespace/order. Unique
constraints reserve User and exact `(issuer, subject)` across disabled/active links.

- New exact association: create disabled lifecycle version 1 and one `create /
  applied` event atomically. Preserve the existing User and all operational data.
- New command for the same immutable association: preserve the link, state,
  version and timestamps; add a `create / no_change` event.
- Matching command/operator/input retry: return the original receipt plus a fresh
  current snapshot without another event or transition. Recheck authorization.
- Changed input/operator under a used command, or collision with another lifecycle
  action: conflict. Command UUIDs are global across lifecycle actions.
- User already associated with another identity, or identity already associated
  with another User: conflict, including disabled links. Never overwrite/remap.

Existing canonical create fingerprint/evidence helpers are reused. The service
checks create/activation fingerprints and link/history agreement. Disable/offboard
records are checked structurally; their action-specific fingerprint algorithms
belong to their future executors. The separate activation executor is described in
[the activation contract](development-identity-activation-contract.md); history
fixtures do not implement disable or offboarding. A historical create receipt is not a current access grant.
User activity may change independently of link version.

Successful state/evidence commits are atomic. The service never updates/deletes
existing identity events; this is a service guarantee, not database-wide protection
against arbitrary direct SQL or other privileged writers.

## Failures and recovery

Errors contain code-only categories, never loaded identities, credentials, raw
provider messages or SQL parameters. The CLI prints only a sanitized failure, or
successful event/link IDs, outcome, current state and version.

Missing/ineligible target and authorization denial fail before target/evidence
results are disclosed. Invalid input, corrupt evidence/current state, immutable
claim conflicts and reused command input are separate internal rejection codes.
Already-started/pending-write Sessions are rejected without rolling back caller work.

Known uniqueness/deadlock/serialization/lock-timeout races return
`identity_transaction_retry_required` after rollback. There is no automatic retry
loop. Reinvoke with the same command through a fresh Session: authorization and
committed winner facts are read again. Unrelated constraint errors are database
errors, never a duplicate-success result. Do not blindly UPSERT.

Commit/transport failure returns `identity_commit_outcome_unknown`. Success may
already be durable; inspect/retry the **same command UUID**. Do not recreate the
provider account, erase evidence, assume rollback, or use a new key to recover a
lost response. Incorrectly associated links remain disabled and reserved; identity
replacement/remapping needs a separately approved recovery design.

## Verified checkpoint — October 31, 2026

- Targeted identity/runner/schema/persistence checks: **515 passed**, no failures
  or skips, against the isolated migrated PostgreSQL database.
- Full local backend suite: **5,734 passed, 16 skipped, zero failures**, two
  existing dependency deprecation warnings. The 16 skips are the existing
  `test_current_user_api_postgres.py` checks restricted to GitHub Actions; no CI
  environment was spoofed. This local result does not establish those 16 passes.
- Astra final source/documentation review found no blockers.
- Scratch database `restropilot_seed_test_identity_816895cf2946` was deleted.
  Development rows, schema and sequence fingerprints matched before/after testing.
- Separately, after verification, the approved local runner created the real
  development association: **link 1, event 1, disabled version 1**. An identical
  command retry returned the same result with no additional record or sequence
  change. All nonidentity rows/sequences and schema remained unchanged; only the
  expected identity link/event and their sequence advancement were introduced.
- The real account was **not activated**. Enrollment, stable command and private
  connection copy were retained outside Git; the original secret file was unchanged.

## Explicit invocation

From the backend directory, use the existing backend Python interpreter:

```text
python -B -m app.identity_admin \
  --enrollment /absolute/private/enrollment.json \
  --database-env /absolute/private/development.env \
  --command-ref <one-stable-command-uuid> \
  --approval-ref <non-secret-approval-reference> \
  --reason <non-secret-audit-reason> \
  --apply
```

No default enrollment/credential path, startup auto-provisioning, implicit
activation, app import side effect or environment-derived operator exists. Keep
secrets out of audit arguments because command-line arguments are visible locally.
Keep the command UUID/reference outside Git for safe replay.

## Verification and remaining work

- Offline runner tests cover local principal/private-file controls, strict scope,
  fixed provider lookup, dotenv/URL restrictions and sanitized CLI results.
- Service tests cover admission, immutable facts, retry/no-change, command/action
  conflicts, history consistency, rollback and ambiguous commit outcomes.
- Isolated PostgreSQL tests cover actual durable records, races, fresh locked
  authorization, all nonidentity rows unchanged and lost-response recovery.
- Full backend verification uses a uniquely owned migrated scratch database and
  compares development row/schema/sequence fingerprints before and after.

Account activation is a separate audited command with its own expected version,
permission and verification. The later [activation slice](development-identity-activation-contract.md)
adds an explicit executor and action-bound policy. Create inserts new links disabled
and never activates an existing link.
Browser callback/session/CORS integration, live `/me` acceptance and public
operational authorization remain separate tasks. This work does not authorize
public write rollout or make the website's sign-in flow complete.

The historical [linkage proposal](cognito-user-linkage-design.md) still contains
pre-persistence wording. Current models/migrations and this verified execution
contract supersede those implementation-status statements without changing the
approved immutable-link policy or project milestones.

## Sources in this repository

- [MVP administrative boundary](identity-admin-invocation-design.md)
- [Current-user handoff](current-user-api-handoff.md)
- [Local development runner](../backend/app/identity_admin.py)
- [Owned create service](../backend/app/services/user_identity_provisioning.py)
- [Create SQL](../backend/app/repositories/user_identity_provisioning.py)
- [Canonical create evidence helper](../backend/app/services/user_identity_create.py)
- [Local runner tests](../backend/tests/test_identity_admin.py)
- [Service boundary tests](../backend/tests/test_user_identity_provisioning.py)
- [PostgreSQL execution tests](../backend/tests/test_user_identity_provisioning_postgres.py)
