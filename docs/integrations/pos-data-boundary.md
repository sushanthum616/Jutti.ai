# POS data boundary

Status: Phase A executable validation plus proposed operating controls. No real
provider is admitted. `app.contracts.pos` is the normalized field allowlist.
Pure validation does not prove upstream filtering, network privacy or encryption.

## Allowed operational data

- Identity: local restaurant, provider/environment, merchant/location, typed remote
  object ID, required parent/subtype namespace; explicit source version/update time.
- Location: business name, IANA timezone, supported currency.
- Catalog: category/item/variant/modifier IDs, product labels, active status and
  required relationships. Product labels are not customer names or order notes.
- Orders: state, created/closed times, item/variant references and exact quantity.
- Sync: safe run/query/checkpoint references, coverage window, timing, counters and
  allowlisted error codes. A checkpoint reference is not the raw provider cursor.

## Optional only for the enabled feature

Executable Feature gates:
- catalog_prices: price for variants/modifiers.
- catalog_hierarchy: parent category.
- modifiers: modifier entities and per-line selected IDs/quantities.
- sales_amounts: order amount components, unit prices, line totals and modifier amount.
- transaction_status: order/check reference, transaction state/amount/currency/time.
- refunds_voids: correction identity/subtype, order/transaction reference, state,
  amount where applicable and occurrence time.

All optional fields reject nonempty values when their feature is disabled. Omitted
money is unknown, not zero. Amount components must be explicit and reconcile.
Full field names are listed in normalized-pos-contracts.md. Each provider projection
must map those names to an exact source-field selection and scope set.

## Prohibited: do not request, retrieve, persist, cache, log or expose

Bank account/routing numbers, banking usernames/passwords/credentials; card numbers,
CVV/CVC/PIN/magnetic stripe/raw card credentials; unnecessary payment tokens/card
identifiers/fingerprints/fragments; customer names/phones/emails/addresses and
unnecessary personal data; employee salary/bank/tax/personal details; government IDs
and SSNs; unrelated financial information; raw provider archives, arbitrary metadata,
receipt URLs, customer instructions and free-form provider notes.

Provider API authentication secrets are a necessary separate server-side secret,
never a normalized operational field. Extra fields are recursively rejected, not
silently dropped. The safe parser emits only a machine code, never the rejected
value. Do not log ValidationError.errors(), provider error bodies or GraphQL errors
that can echo submitted values. Never capture raw network traffic for diagnostics.

## Upstream gate

A trusted reviewed projection must establish endpoint/query, feature, environment,
exact required read scopes, field selection, response shape and evidence reference.
`admit_capability` fails if support/review is unverified, mismatched, or relies on
downstream exclusion. A manufactured review object is not approval; later runtime
must load immutable approved configuration server-side, not accept it from clients.

Square GraphQL is a candidate, not a verified adapter. Toast guest scopes suppress
some personal fields, but full order/payment shapes are not admitted under the
strict card-field boundary. Unsafe webhook subscription is also retrieval; do not
subscribe and then claim filtering satisfies the rule.

Only explicitly reviewed operation-specific scopes may be requested. The executable
read-scope candidate registry is a ceiling, not a default requested set. In v1
orders work, do not add PAYMENTS_READ simply because it is a known read scope.

## Access, logging, retention and deletion

Apply authenticated restaurant scope and current grant checks. Background jobs,
source mappings, checkpoints, caches and inbox actions carry the same scope.
Logs contain only safe codes/counters/durations and approved opaque correlation
references. No raw request/provider body, key, authorization code, token or PII.
Retain no raw provider archive. Operational retention, legal holds, backup expiry
and deletion approvals require a named policy before real ingestion; see privacy/
for draft policy boundaries. Disconnect does not silently delete business history.

Inventory capability can be declared as a provider fact, but Phase A admission
always refuses inventory ingestion: no normalized raw-ingredient import contract
has been approved. INVENTORY_READ is only a future scope candidate. POS sellable
counts must not enter ingredient balances through an unrelated order schema.
