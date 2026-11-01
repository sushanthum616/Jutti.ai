# Development-only audited identity activation

## Scope

This slice adds an explicit internal activation transaction and a first-development-
activation path in the existing local runner. It uses existing identity tables and
migration head `54e79c2ab610`; no migration or AWS resource change is required.
It never creates/remaps a link, changes User activity/role/restaurant membership,
writes stock/orders, exposes a lifecycle HTTP endpoint, or configures browser login.

The user separately approved account activation/database access, selected their
provider identity for the existing demo manager, and delegated the scoped local
administrative mechanism. The operator boundary remains the actual WSL principal
`sushant10`, real/effective UID 1000, under Ubuntu 24.04 on WSL. No production
administrator role, dedicated administrative host, or new authentication scheme is
introduced. Local OS enrollment is not personal-identity proof or protection from
that same authorized user's edits to local policy/source.

## Separate action-bound development authority

Create remains the CLI default. Activation requires **both** explicit
`--action activate` and a private activation policy with kind
`restropilot-development-identity-activate`, `link_id=1`, `expected_version=1`.
The approved first-development activation is therefore disabled v1 -> active v2.
The runner does not authorize arbitrary later reactivation through an edited CLI
version argument. Broader recovery/reactivation policy remains separate.

All existing private-policy fields and controls remain in force: exact approved
provider issuer/subject and User 1 / Restaurant 1 / active manager scope, owner/mode
checks (`0600` file in `0700` private parent), no symlink leaf/parent, bounded strict
JSON, actual OS principal checks, and explicit restricted local PostgreSQL target.
The runner rechecks principal and approved scope using locked User facts on every
attempt, including replay. Role or an audit-reference string alone is not authority.

An activation policy cannot create, a create policy cannot activate, and a create
authorizer rejects activation representations. Activation policy binds the exact
link ID and expected version, not just the provider identity or User.

The existing fixed-endpoint `AdminGetUser` readback checks exact provider subject,
enabled status and confirmation before DB invocation. It is not email matching,
fresh interactive token authentication, app-client token validation or immediate
provider revocation enforcement. No provider account/settings are modified.
Credentials, real subjects and filled policies stay outside Git and terminal output.

## Request, evidence and current state

`UserIdentityActivateRequest` binds command UUID, link ID, expected version, existing
User ID, exact issuer/subject, approval reference and reason. Audit operator identity
comes from independently trusted administrative composition, never client input.
Strict representations preserve exact identity/audit text and reject extra fields.

The canonical activation fingerprint includes all bound input plus operator and
fixed action/version/kind, excluding only the separately looked-up command UUID.
Saved evidence is validated against its own reconstructed request and canonical
fingerprint before an incoming retry is compared. Global UUIDs cover create and
activation and remain reserved by successful no-change commands too.

The historical activation receipt records action/outcome, exact target, command,
expected/previous/result versions and states, User-active snapshots, operator,
approval, reason and database occurrence time. The result also returns a fresh
current snapshot. An old successful receipt is not proof of current active access.

## Transaction, eligibility and locking

`activate_user_identity_link(session, request, *, authorize)` owns a fresh dedicated
Engine-bound PostgreSQL READ COMMITTED transaction. The caller owns Session lifetime;
auth lookup/writer Sessions must not be reused. Existing pending work is rejected
without rolling back the caller's transaction.

Shared lock order remains **global command advisory lock -> User -> link(s)**.
The service passes frozen, locked User facts to the required trusted authorizer and
independently requires `User.is_active=true`, even if the callback accepts an
inactive User. This applies on every execution and matching retry. The development
policy additionally requires the unchanged manager role and restaurant membership.

The existing exact immutable link must match User, issuer, subject **and link ID**.
Missing/conflicting links fail without provisioning or remapping. The service checks
committed history against the locked link. Create and activation history now have
canonical fingerprint validation. Disable/offboard records remain structurally
validated; no canonical hash or executor for those actions is invented here.

## Outcomes and retry rules

| Situation | Outcome |
| --- | --- |
| New command, disabled link, matching current version | Update only link state to active, increment version once, update `updated_at` using database clock, insert applied activation event atomically. |
| New command, already active, matching current version | Insert a no-change receipt, preserve version/state/timestamps/User. |
| New command, stale expected version | `identity_version_conflict`, including when already active. |
| Same command with identical operator/input | Reauthorize; return original receipt plus current snapshot; no event, version or timestamp change. |
| Same UUID with changed bound input/operator or another lifecycle action | `identity_command_conflict`. |
| Old matching activation retry after a later disable | Return original receipt and current disabled snapshot; never reactivate. |
| Inactive User or revoked administrative eligibility | Deny before returning replay/current-state information; no writes. |
| Missing/wrong immutable link or inconsistent history | Fail closed; no repair, remap or activation. |

Matching successful evidence is handled **before** comparing request expected version
to the current link version. Otherwise lost-response retries would become stale,
or old retries might incorrectly reverse a newer decision. Fresh commands always
need the current version. Two different commands competing for disabled version 1
produce one applied v2 activation and one stale-version conflict, not two successes.

The conditional update rechecks link ID, disabled state and expected version. Audit
insert failure rolls back link state, version and timestamp with the event. The
service never mutates existing receipts, User or operational data. Those are service
guarantees, not database-wide protection against arbitrary privileged SQL.

## Recovery and errors

Errors are code-only and omit identities, provider responses, credentials and SQL
parameters. CLI failures do not assert that rollback necessarily occurred.

Known retryable database conflicts return `identity_transaction_retry_required`
after rollback; retry through a fresh authorized invocation using the original
command UUID. There is no automatic retry-count loop. Unrelated database errors
remain failures. Commit failure is `identity_commit_outcome_unknown`: success may
already be durable, so retain the same UUID and inspect/retry. Never erase evidence,
replace a provider account or choose a new key to recover an uncertain response.

## Explicit invocation

Use the existing backend Python from the backend directory:

```text
python -B -m app.identity_admin \
  --action activate \
  --enrollment /absolute/private/activation-enrollment.json \
  --database-env /absolute/private/development.env \
  --command-ref <new-stable-activation-uuid> \
  --approval-ref <non-secret-activation-approval-reference> \
  --reason <non-secret-audit-reason> \
  --apply
```

Use a distinct activation command from the successful create command. Persist it
before execution outside Git. Never place passwords/tokens in command arguments,
audit fields or enrollment. The runner owns no extra commit/rollback and returns
only sanitized event/link IDs, outcome, current state and version.

## Verification handoff

Targeted tests cover strict schema/evidence input, each fingerprint-bound field,
missing/wrong link, inactive User and authorization loss, stale versions, no-change
replay, cross-action UUID collision, create regression, concurrent matching and
competing commands, actual User-lock waits, audit rollback, ambiguous-commit replay,
old activation replay after a later disable, and nonidentity data preservation.
Later disable records used in tests are synthetic fixtures, not a disable service.

The full backend run uses one uniquely owned migrated scratch database. Before and
after it, development row/schema/sequence fingerprints are compared and only the
owned temporary database is removed. Real development activation, if applied after
verification, is recorded separately from unchanged-development testing evidence.

A locally active association makes that account eligible for later verified context
lookup while its User/policy remain eligible. It does **not** prove real-token
`GET /api/v1/auth/me`, chosen runtime startup configuration, browser callback/session/
CORS integration, or safe public operational writes. Those require their own
integration acceptance; this task does not open public write rollout.

## Verified checkpoint — October 31, 2026

- Targeted activation/create/schema/model/migration/resolver checks: **714 passed**,
  no failures or skips, against the isolated migrated PostgreSQL database.
- After adding the reviewed no-change replay check, all **24 activation PostgreSQL
  tests passed** again.
- Full local backend regression: **5,893 passed, 16 skipped, zero failures**, with
  two existing dependency deprecation warnings. The 16 skips are existing
  `test_current_user_api_postgres.py` cases restricted to GitHub Actions; they are
  not claimed as local passes and no CI environment was spoofed.
- Astra final source/documentation review found no blockers. Its create-status
  wording correction and no-change replay coverage were incorporated.
- Scratch database `restropilot_seed_test_activation_798c97765aa5` was deleted.
  Development row/schema/sequence fingerprints matched before/after testing.
- Separately, after verification, the approved local runner applied the first real
  development activation: **link 1, activation event 2, active version 2**. Matching
  retry returned the same event/link result and changed no rows or sequence values.
- Original create event 1 and immutable link fields/creation timestamp were
  preserved. All nonidentity rows/sequences and schema stayed unchanged. Only the
  approved link state/version/update timestamp and new activation audit event
  changed; only the identity-event sequence advanced.
- Private activation policy, connection copy and stable command remain outside
  Git. The original secret file and AWS resources/settings were unchanged.

This establishes audited local link activation. It does not establish a working
browser login or observed live-token HTTP `/me` flow.

## Repository references

- [Create contract and historical checkpoint](development-identity-create-contract.md)
- [MVP administrative boundary](identity-admin-invocation-design.md)
- [Activation representations](../backend/app/schemas/user_identity.py)
- [Canonical activation evidence](../backend/app/services/user_identity_activation_evidence.py)
- [Owned create/activation transactions](../backend/app/services/user_identity_provisioning.py)
- [Conditional activation SQL](../backend/app/repositories/user_identity_provisioning.py)
- [Scoped local runner](../backend/app/identity_admin.py)
- [Activation service tests](../backend/tests/test_user_identity_activation.py)
- [Activation PostgreSQL tests](../backend/tests/test_user_identity_activation_postgres.py)
- [Activation runner tests](../backend/tests/test_identity_admin_activation.py)
