# POS milestone: Phase A architecture

Status: executable contracts and design only. Base: main `53af5a5`, December 8, 2026.
No routes, database tables, migrations, worker, credentials, provider client or real
connection are enabled. Phase B requires separate approval.

## Authorities and reuse

Cognito verifies the login credential. PostgreSQL links issuer/subject to one
active local User/restaurant and determines current role. POS consent authorizes
only the reviewed source data. These are three independent checks.

Reuse `Restaurant`, `User`, identity links/events and verification requests.
Current identity-link uniqueness binds one subject to one User; each User has one
restaurant. Create/join means a reviewed association to ONE restaurant. Current
onboarding selects existing records; new Restaurant/User creation and invitations
need a later audited setup service, not an arbitrary browser restaurant_id.

Reuse Ingredient, Inventory, InventoryOperation/Movement, thresholds and their
command/history services. Keep the ledger as stock authority with its materialized
balance. Reuse Order/OrderItem/RecipeItem only where their meaning fits. Current
order lines require integer quantities and two-decimal prices; fractional source
quantities or unsupported money must remain explicit unprojected facts, never
truncate. Saved sales summaries currently exclude tax/tips/refund accounting.

The normal `create_app` exposes selected protected reads and verification intake.
The legacy development factory and the agent's configured restaurant are NOT a
commercial write boundary. No agent receives write authority from these contracts.
Existing development invoice conversion is a preview; backend approved conversions
must eventually be authoritative. No frontend or agent implementation changed.

## Modular connector boundary

`app.contracts.pos` defines explicit capability declarations and normalized facts.
Every capability must say supported, unsupported or unverified. A declaration is
not a transport implementation, provider certification or privacy approval.
Authentication strategies may be OAuth authorization-code, client credentials or
Sandbox token. Simulator is a separate provider/environment, never fake production.
Clover/Lightspeed are names only; no support is asserted.

A future adapter must bind merchant/location server-side to one connection, prove
the exact upstream projection and scope set, and normalize only approved fields.
`admit_capability` compares a trusted source-review snapshot with the declaration;
review objects are NEVER accepted as browser-supplied permission. No real approved
review is shipped. See the provider matrix and data boundary.

## Additive schema proposal, not migrations

Add each record only in its owning phase:

| Family | Minimal responsibility / invariant |
| --- | --- |
| POS connection + service grant | Tenant/provider/environment/merchant/location, allowed categories/scopes, protected secret reference, status, generation, current consent and revocation |
| Sync run/checkpoint | Query contract/window, durable state, lease/run identity, cursor reference, coverage, safe counters/errors; page facts and checkpoint commit together |
| External mapping/revision | Unique tenant/provider/environment/merchant/location/kind/parent/subtype/object identity; accepted revision/digest and bounded allowlisted source facts |
| Category / conversion | Restaurant-owned categories and Ingredient FK; immutable approved ingredient/package versions; no historical unit rewrite |
| Entry detail | Entered amount/unit, normalized amount, factor/version and rounding policy linked to the existing ledger operation/movement |
| Incident / personal state | One condition episode per resource; per-user read/ack/snooze without changing the condition |
| Sale reconciliation / resolution | Independent activity, exact allocations/source links, provenance and immutable human decisions; no competing sales ledger |
| Durable outbox/inbox | Business-event identity, tenant, aggregate/version and typed payload; atomic publication and deduplicated processing |

All child references need tenant-aware constraints. Imported source revisions are
evidence/staging, not a second editable operational order truth. A projection
references its source mapping and existing local order; reports declare which facts
and adjustments they include. Do not combine source totals with local projections
as additional sales. Recipes and opening raw-ingredient stock are never inferred
from POS menu inventory. Historical import produces no stock movement.

## Write and background authorization

Verify external credentials before mutation work. A short account lookup does not
replace checks within the command transaction: re-read/lock the active identity
link/version and User/role, then validate restaurant/resource ownership. Preserve
fresh-session guards; do not share an already-started auth read Session with a
committing inventory service. Define one lock order and test disable/role-change
races. A completed authorization comparison alone does not prove locks were held.

Scheduled work uses a distinct restaurant/connection-scoped service grant, not
impersonation of the original manager. User-triggered jobs recheck their request
permission. Grant revocation/disconnect invalidate old work; a refresh response must
check the connection generation before saving or reconnecting. Runtime service-grant
storage and OAuth callback handling remain later implementation gates.

## Transactions and durable follow-up

Existing stock services own their transaction. Do not call them inside a larger
transaction or use a post-commit callback as the only publication mechanism.
Preserve current wrappers and, only when needed, extract a reviewed transaction-
scoped core. Stock change, existing evidence, entry detail and an outbox row must
commit together. A future worker claims durable rows, rechecks scope/generation,
handles duplicates, and marks completion transactionally. A crash before commit
rolls back all effects; a crash after commit leaves replayable work.

Cover receipts, waste, adjustments, opening, eligible reversals, order consumption
and threshold changes. Event ordering uses an aggregate version; workers evaluate
current locked facts. A periodic repair scan catches missed/stuck work without
spamming. No Kafka, external broker or FastAPI BackgroundTasks durability claim.

## Financial facts and stock effects

A valid manual sale must survive missing recipes/opening stock. Save the real sale
fact with inventory state PENDING_SETUP or NEEDS_REVIEW when application is blocked;
show the exception explicitly. APPLIED requires a unique saved operation reference.
When ready, apply exactly once through a reviewed shared stock core. Never feed an
already-completed imported order through the existing open-order completion path.

Historical imports are NOT_APPLICABLE for stock. A later live-stock policy needs
an explicit opening/cutoff and source mapping. Refund, complimentary and void facts
do not prove physical ingredients returned; any stock correction is separately
reviewed. Late POS/manual links prevent duplicate revenue without deleting source
facts. There is no promise of detecting activity absent from both systems.

## Acceptance and limits

Pure tests prove contract behavior only. No database uniqueness, encryption,
transactional outbox, provider signature verifier or production authorization is
implemented here. Later phases must prove them with isolated PostgreSQL and real
adapter contract tests. Existing milestones remain unchanged; this is a new
commercial workstream. Readiness is a measured checklist, not an asserted 80-90%.
