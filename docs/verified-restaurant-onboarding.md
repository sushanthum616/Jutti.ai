# Verified restaurant onboarding: selected existing accounts

This implements the supported flow for a deliberately selected, already-existing
restaurant and an unlinked active owner/manager User. It does not create restaurant
or User records, change roles, adopt an occupied account, or enable Cognito signup.
Sushant remains the private development reviewer/operator. Production review
administration, new restaurant creation, invitations and multi-location membership
remain outside this slice.

## Product flow and access boundary

1. Applicant signs in through the configured Cognito authorization-code/PKCE flow.
2. A successful `/auth/me` opens the existing workspace. With onboarding enabled,
   a 403 retains a distinct, expiring applicant credential in memory and opens
   `/onboarding`. This includes accounts whose access is disabled: 403 does not
   establish that a person is a new customer. Other authentication/service failures
   do not become successful applicant sessions.
3. Applicant supplies restaurant name/address, contact name/email and claimed
   relationship. `POST /api/v1/onboarding/restaurant-verification` records the
   original application; GET reads only that caller's status.
4. Sushant independently checks both business existence and authority to represent
   it, then deliberately records a decision through the existing private review
   runner. Matching names, email syntax, an audit reference or an uploaded claim
   alone is not authority. For example, corroborate business records with a contact
   through an independently established restaurant channel. Keep supporting
   evidence outside public code/logs; record non-secret evidence references.
5. Sushant explicitly selects the existing restaurant/User pair. The target must
   be active, have its intended owner/manager role, and have no existing identity
   link. Neither business-name nor email matching chooses the target.
6. A separate private create policy creates only a disabled version-1 identity
   link and its audit event. Restaurant reads remain denied.
7. A separate activation policy pins that exact applied create event, command and
   link. First activation is disabled v1 to active v2. It never reactivates later
   lifecycle versions through a new command.
8. Applicant selects **Check restaurant access**. Only a successful fresh
   `/auth/me` promotes the session to operational access and opens `/account`.
   Review status, applicant fields and CLI receipts cannot promote the session.

Applicant routes have no workspace Shell; direct navigation to workspace routes,
assistant and account demo redirects an applicant to onboarding. Existing signed-out
public/demo behavior remains unchanged. Operational token access requires a real
account; applicant requests use a different credential accessor. Both credentials
remain memory-only and are cleared on expiry, sign-out and page reload. Existing
backend restaurant authorization remains authoritative.

## Submission recovery

The browser creates one UUID before submitting and retains the exact immutable
payload and UUID for retries after uncertain responses. It freezes the fields
while that outcome is unresolved. **Check application status** recovers a committed
application without submitting another one. Definite 413/422 input rejection allows
editing; a conflict requires checking existing status. Credentials and contact
claims are not persisted to browser storage. Reload discards local unsubmitted
claims and requires sign-in, after which GET recovers durable server status.
An acknowledged submission is distinct from the current review stage.

## Private association and activation

Run from `backend` using the existing environment, not the old User-1-only runner:

```sh
python -B -m app.verified_restaurant_onboarding_admin \
  --enrollment /absolute/private/create.json \
  --database-env /absolute/private/database.env \
  --apply
```

Creation and activation use this same entry point but **different exact policy
kinds**, commands and private files. There is no combined approve/create/activate
command and no public reviewer/provisioning endpoint. The old `identity_admin`
policy scope is unchanged.

Common private JSON fields (no real values belong in Git):

| Field | Required value/source |
| --- | --- |
| `version`, `linux_user`, `uid` | `1`, `sushant10`, `1000` |
| `kind` | `restropilot-development-verified-identity-create` or `restropilot-development-verified-identity-activate` |
| `request_id`, `review_id` | Exact persisted application/review; the applicant can share their application reference |
| `issuer`, `subject` | Exact verified application identity, not email matching |
| `submission_fingerprint`, `review_fingerprint` | Exact validated persisted evidence |
| `user_id`, `restaurant_id`, `role`, `is_active` | Independently selected existing target; owner/manager; true |
| `database_host`, `database_port`, `database_name` | Explicit selected local target; host `127.0.0.1` |
| `command_ref`, `reason` | Stable action UUID and non-secret deliberate audit reason |

An activation policy additionally requires `create_command_ref`, `create_event_id`,
`link_id` from the durable applied create evidence and `expected_version: 1`.
Do not fabricate IDs from examples. Use the private read-only inspector before
filling these policies (the applicant can share their application reference):

```sh
python -B -m app.verified_restaurant_onboarding_inspect \
  --request-id <exact-application-uuid> \
  --user-id <deliberately-selected-existing-user-id> \
  --database-env /absolute/private/database.env \
  --output /absolute/private/observations.json
```

It uses a READ ONLY REPEATABLE READ transaction and writes a new 0600 file in the
operator's private 0700 directory, never overwriting an existing file. It reports
request/review fingerprints, selected User/restaurant facts, conflicting links and
validated original-create anchors. These are **observations only**, including any
conflicts; the inspector does not approve the applicant or select the right target
for you. It prints no private claims or secrets. Keep its output outside Git.
Run it again to a new private filename after creation to obtain the persisted
create event/command/link for a separately prepared activation policy. A
caller-supplied receipt is not accepted as original create evidence.

The runner requires the enrolled real/effective WSL Ubuntu 24.04 principal, private
owner-1000 0700 directory / 0600 regular file, bounded duplicate-free strict JSON and
an explicit restricted database file. It checks host/port/database, prohibited libpq
overrides and actual loopback peer. Principal, policy, intended command, locked
review evidence and target facts are rechecked on each execution and retry. This
is local development authority, not a production administrator assignment or
protection against that same authorized OS user editing trusted policy/source.
It makes no Cognito administrative call or claim of fresh provider-account status.

The identity event's generated `approval_ref` is versioned `rv1` and includes
application UUID, review ID, selected restaurant ID, role and a canonical context
digest. The existing event also stores exact User, issuer/subject, link, operator,
command and canonical request fingerprint. The original applied create evidence
is reconstructed and validated again before activation. This ties review to the
chosen operational account without a new table or migration.

The existing identity service owns the sole transaction. Lock order is identity
command, User, verification request, identity links. Review lookup uses the same
conventional Engine-bound Session as identity writes; split model/table binds and
borrowed transactions are refused. No User, role, restaurant or operational rows
are changed. Audit insert failure rolls the identity change back. Lost commit
confirmation is uncertain: retain the original command and inspect/retry it.
Same-command recovery reauthorizes and returns historical evidence plus current
state. An old activation retry after a later disable never reactivates access.

## Coordinated runtime enablement

Defaults remain off. Test the configured app and browser together before enabling:

- Backend: the existing verification migration `c82d9f1a640e`, explicitly configured
  Cognito runtime and selected database; allowed browser origin and
  `CORS_AUTH_CONTEXT_ENABLED=true`, `CORS_RESTAURANT_VERIFICATION_ENABLED=true`.
  Other protected views retain their own separate CORS switches.
- Frontend: existing public Cognito settings and API address, plus
  `VITE_RESTAURANT_ONBOARDING_ENABLED=true`. The approved callback origin remains
  `http://127.0.0.1:5173`; this change does not approve a public deployment URL.
- Signup remains invitation-only unless both the selected Cognito pool actually
  permits self-registration with email confirmation **and**
  `VITE_COGNITO_SELF_REGISTRATION_ENABLED=true` is deliberately configured. The UI
  flag does not enable AWS settings. Credentials are entered only at the provider.
  Google/Apple federation is not configured by this implementation.

The signup entry reuses the generated state, nonce and PKCE challenge at Cognito's
`/signup` page. AWS documents `/signup` as accepting the authorization endpoint's
parameters: [official managed-login endpoints](https://docs.aws.amazon.com/cognito/latest/developerguide/managed-login-endpoints.html).

No live applicant is reviewed, linked or activated by code implementation/testing.
Existing local databases and AWS settings remain unchanged. A real rehearsal needs
selected applicant/review/target facts and deliberate private commands; it must not
be described as complete based only on synthetic tests.

## Verification

Backend tests cover strict policy/action separation, unchanged old runner scopes,
review and target tampering, occupied targets, split bindings, locking, replay,
concurrent commands, rollback and lost confirmation. Guarded PostgreSQL tests cover
signed HTTP application to review to disabled denial to activation to own-restaurant
reads, cross-restaurant denial and unchanged operational rows/sequences.
Frontend tests cover isolated applicant credentials, cancellation/expiry/sign-out,
strict API responses and fixed errors, current status, exact-payload recovery and
route guards. `npm run test:e2e:onboarding` exercises real browser PKCE/JWT validation
with synthetic provider/backend responses on desktop and phone. Those browser
simulations complement PostgreSQL tests; they do not establish live Cognito or
live database-to-browser acceptance for a real restaurant.
