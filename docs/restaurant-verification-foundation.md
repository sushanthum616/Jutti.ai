# Restaurant verification backend foundation

Status: backend intake, own-status and development review implemented. This is
**not completed signup-to-access onboarding** and does not grant operational access.
Development reviewer selected by the user: Sushant, through the private local
review runner. No production administrator is appointed.

## Boundary and API

`POST /api/v1/onboarding/restaurant-verification`

A verified Cognito access token is required. An unlinked identity may submit;
existing active restaurant membership is not a prerequisite. The backend derives
issuer/subject exclusively from its injected verifier. `/auth/me` and operational
route authorization remain unchanged. Verification intake never creates Users,
Restaurants or identity links, changes roles, or activates/re-enables accounts.

Example body (synthetic claims, not independently verified facts):

```json
{
  "command_ref": "00000000-0000-4000-8000-000000000001",
  "restaurant_name": "Synthetic Cafe",
  "restaurant_address": "1 Example Street",
  "contact_name": "Example Applicant",
  "contact_email": "applicant@example.test",
  "relationship": "Authorized restaurant manager"
}
```

Only these fields are accepted. Names, addresses, contact-email syntax and claimed
relationship establish no ownership, membership or role. No documents, POS tokens,
identity IDs, authoritative role, or approval flag may be submitted. There are no
business-record lookup, POS connection or ownership-verification network calls.

Authentication precedes body processing. JSON media type is required; the UTF-8
body is bounded to 8 KiB, duplicate JSON keys and nonfinite constants are rejected.
Queries are unsupported. Fresh Engine-backed Sessions are created only after
valid input; applicant operations never resolve or borrow operational membership.

The 201 response is original submission evidence: `request_id`, `command_ref`,
`submitted_at`, `status_at_submission: "pending_review"`. A matching authorized
retry returns that original evidence even after review, without another request
or review record. Reused commands with changed input or another applicant conflict.
One immutable application per exact issuer/subject is supported in this first
stage; amendments, appeals and resubmission after rejection are not implemented.
A new command for the same applicant conflicts rather than replacing the claims.

`GET /api/v1/onboarding/restaurant-verification`

Returns only the verified caller's own current request: request ID, claimed
restaurant name/address, state, version and submitted/reviewed timestamps. A
missing own request is generic 404. There is no public list, foreign-ID lookup,
review endpoint, reviewer detail or private evidence in the response. A single
joined snapshot avoids mixing request and decision states across concurrent commits.

States:

| State | Meaning | Operational access granted? |
| --- | --- | --- |
| `pending_review` (version 1) | Claims submitted, no decision | No |
| `verified_pending_provisioning` (version 2) | Manual review recorded; account association/setup still required | No |
| `rejected` (version 2) | Requested verification was rejected | No |

These states describe this request, not an existing user's unrelated membership.
Even a verified applicant still fails protected reads until separately provisioned.
Disabled accounts cannot restore operational access through this intake.

Handler responses are no-store. Missing/invalid credentials are 401; unavailable
authentication/configuration or Session factories, retryable write failures and
uncertain commits are 503. Unsupported inputs are 422, oversized bodies 413 and
submission conflicts 409. Other database/operation failures and internal
inconsistencies are 500. Errors contain fixed safe text.
Framework/CORS responses retain their own policy. No claimed name, token or private
review evidence is echoed in validation errors/logged exception messages.

The route is available in normal/configured and explicit legacy factories. It
adds only a nongranting applicant write; legacy operational writes remain absent
from the normal app. Independent `CORS_RESTAURANT_VERIFICATION_ENABLED=true`, with
an explicit allowed origin, enables GET/POST Bearer preflight at this exact path.
The flag defaults off and authorizes no caller.

## Durable evidence and review

Migration `c82d9f1a640e` follows `54e79c2ab610` and adds only
`restaurant_verification_requests` and `restaurant_verification_reviews`. Existing
operational/identity tables are unchanged. The downgrade locks both new tables and
refuses if any verification history exists, rather than discarding it.

Submission facts and their canonical fingerprint are retained. Service operations
do not amend them. Each request has at most one terminal review; decision and
current version/state commit atomically. Schema checks and a composite foreign key
bind review evidence to the exact request identity/fingerprint. Review records are
append-only through the owned service; this is not tamperproof database storage
against a privileged database administrator.

`review_verification_request` is internal only and requires an independently
trusted authorizer over the locked immutable snapshot and intended decision. An
owner/manager role, function argument, reviewer string or evidence reference alone
does not prove reviewer authority. Replays reauthorize before returning an original
receipt. Changed-input command reuse and competing terminal decisions are refused.
Read/write transactions have local statement and lock limits, not a total HTTP
latency guarantee. A lost commit confirmation reports uncertain outcome; reuse
the original command and inspect durable evidence rather than assume rollback.

## Private development review runner

From backend, in the enrolled WSL Ubuntu environment:

```sh
python -B -m app.restaurant_verification_admin \
  --enrollment /absolute/private/review.json \
  --database-env /absolute/private/database.env \
  --apply
```

This command is provided for separately deliberate review; implementation/testing
has not run it on a development database or reviewed/activated a real applicant.

The runner verifies real/effective UID 1000 and Linux user `sushant10`. Its new
policy kind is `restropilot-development-restaurant-verification-review`; it rejects
identity-create/activation policies and those runners reject review enrollment.
The policy directory/file must belong to the enrolled user and have modes 0700 /
0600, with no final-component symlinks. Duplicate keys and oversized files fail.

Policy fields: version 1, kind, linux_user, uid, exact issuer/subject,
submission_fingerprint, database_host/port/name, and a `request` object containing
command_ref, request_id, expected_version 1, decision, business_evidence_ref,
authority_evidence_ref and reason. Use only the selected private local database
file; host, port, name, prohibited libpq overrides and actual loopback peer are
checked. No credentials belong in command arguments or repository files.

The exact applicant snapshot, command, version, decision and evidence are pinned
and rechecked against locked persisted facts on every execution/replay. The two
evidence references point to independently reviewed business-existence and
applicant-authority records kept outside public code/logs. A reference is not proof
that a lookup succeeded; the enrolled reviewer performs that review. Names alone
never establish ownership. This policy is trusted local configuration, not
protection against the same authorized OS user editing their own policy.

This runner records verification only. It does not broaden the existing demo
identity activation runner, choose an operational restaurant/User, grant an owner
role, call Cognito administration or create cloud resources.

## Remaining signup-to-access work

The frontend currently retains a usable session only after `/auth/me` succeeds;
it discards credentials for unlinked applicants. It therefore needs a separately
reviewed candidate-session/onboarding-form integration, without treating a pending
applicant as an active operational account. No frontend implementation is included.
Google/Apple federation and Cognito self-registration settings are not changed.

For the first access-granting stage, prefer an explicitly selected existing
restaurant/User pair. This avoids automatic duplicate restaurant creation and
keeps each access grant deliberate. Creating new restaurant/owner records remains
a later onboarding stage. Neither grant is implemented here.

After verification, a trusted provisioning step must verify the exact approved
identity and current selected target facts, then use the existing disabled-link
and separate activation lifecycle.
Current architecture is one restaurant per User; organization/multi-location
membership redesign and delegated invitations remain separate decisions. Review
and activation are not one atomic transaction and must not be presented that way.

For the expo, keep the established demo path intact while these stages are tested.
No migration/seed, real review, provisioning or activation is applied to existing
local data by this implementation. Database acceptance runs in isolated CI.
