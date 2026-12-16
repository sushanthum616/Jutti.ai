# Phase B: location-focused schema preparation

Status: **offline preparation only**. No authenticated provider request, business
query, operational mapper or Square capability was enabled. PR #236 merged the
prior offline foundation at main c111ad6c77a8ca20c8989c576883f8de26c13db0.
The [revision incompatibility stop](phase-b-square-schema-incompatibility.md) and
[deferred order-aggregate design](phase-b-revision-amendment-proposal.md) remain.

The later [operator-assisted Harbor Kitchen diagnostic](phase-b-harbor-location-verification.md)
records locally checked metadata and one approved minimal business response. It
does not change this module's offline behavior, authenticate the supplied evidence
or enable an operational mapper.

## Why this is the next small step

The earlier metadata assessment established location field availability but did
not establish the precise root/merchant/location query path. Its original private
temporary receipt directory is no longer present locally. Rebuilding the entire
849-type inventory is unnecessary: discover only the root name, then manually
inspect the relevant named types and arguments needed for one location decision.

Public Square documentation describes currentMerchant and its merchant/location
relationships. It explicitly makes the current schema the source of truth; REST
location documentation does not prove GraphQL argument, nullability or permission
behavior. No business query is guessed from public examples.

## Fixed metadata-only requests

The pure [schema probe](../../backend/app/integrations/pos/schema_probe.py) prepares
two fixed documents. It has no HTTP client, endpoint execution, credential input,
file access, automatic traversal, CLI, application registration or persistence.

1. query_root_request() prepares this query and no variables:

```graphql
query JuttiQueryRoot {
  __schema { queryType { name } }
}
```

2. named_type_request(type_name) prepares one constant named-type introspection
query with typeName supplied as a variable, never interpolated into the document.
It selects only:

- __type(name: $typeName): kind and name;
- fields: name, type reference and arguments' names/type references;
- inputFields: name and type reference;
- type references: kind/name and at most six wrapper levels through ofType.

No descriptions, default values, directives, enum values, business-root fields or
schema-wide type list are selected. The exact request JSON can be printed locally
from the module using json.dumps(query_root_request()) or
json.dumps(named_type_request(discovered_name)); neither function sends it.

## Strict local validation

parse_query_root(payload) and parse_named_type(payload, expected_type_name) accept
UTF-8 JSON bytes or JSON text, capped at 256 KiB including UTF-8 encoding. They reject
duplicate JSON keys, nonfinite numbers, unknown response fields, malformed shapes,
nonempty/invalid GraphQL errors, wrong requested type names, null/missing types,
invalid names, duplicate field/argument/input names and truncated/invalid wrappers.
Parsing recursion errors are sanitized. Type inspection is bounded to 256 fields
or input fields, 32 arguments per field and six wrapper levels.

Legal introspection nulls remain legal: an OBJECT's inputFields and an INPUT_OBJECT's
fields are null; wrapper names are null; named terminal references have null ofType
(or omit it at the last selected depth). Results contain immutable names, type
signatures, arguments and input-field descriptions of shape, never raw provider
objects or provider error messages. Returned evidence is always labelled
LOCALLY_VALIDATED_METADATA with UNVERIFIED origin. That is a local parsing result,
not an authenticated provider or permission attestation.

Default introspection can omit deprecated fields. This is not an exhaustive schema
inventory, a proof of absence, or a generated operational-data allowlist. Schema
field names may include terms such as customer or payment; those names are metadata,
not requested business values and not permission to select those business fields.

## Manual sequence and retained gates

Before any authenticated metadata request, separately confirm the intended Sandbox
application/account, approved read permissions and private token handling, and
review the exact fixed document. Do not paste a token into chat, code, command-line
arguments, frontend settings or logs. No authenticated call is made by this change.

After that reviewed operator step, use the locally validated root name to prepare
one named-type inspection. Review the returned metadata before selecting the next
relevant type; do not automatically walk the schema or assume names such as Query,
Merchant or Location. Inspect only the root, merchant/location relationship and
necessary filter/input shapes for the deliberately selected location.

A subsequent business projection remains separately reviewed. It must request only
approved merchant identity and the selected location's ID/name/timezone/currency,
without enumerating unrelated locations or selecting address/contact/order/payment
fields. Missing types or unsupported selection/filter semantics leave that path
unavailable. No REST payload fallback is introduced.

Schema metadata alone cannot prove the token's merchant identity, its effective
scopes, the applicant's restaurant authorization, response completeness/freshness,
or source revision semantics. A successful parser result cannot activate
SquarePosAdapter, grant account access or feed operational/stock/finance services.
The existing Phase A meanings and offline observation semantics are unchanged.

## Validation and review

- New pure schema tests: **88 passed**.
- Focused schema and existing isolation checks: **90 passed**, warnings treated as errors.
- Combined unchanged Phase A/B regressions plus new tests: **1,012 passed**,
  warnings treated as errors.
- Targeted existing low-stock, waste-schema and Cognito composition tests:
  **442 passed**, with two existing dependency deprecation warnings.
- Python syntax and local documentation-link checks passed.
- Astra final result: **GO**, with no unresolved critical/high findings.

The existing phase_b_isolation test covers the new module's imports and verifies
that startup does not register POS integration modules. No local full database
suite, migration test or provider request was required/performed for this pure
increment; any subsequent full CI result is recorded in its PR. No live schema
result is claimed.

## Official sources inspected December 12, 2026

- [Square GraphQL](https://developer.squareup.com/docs/devtools/graphql): current
  schema, introspection, read permissions and Sandbox endpoint.
- [GraphQL Explorer](https://developer.squareup.com/docs/devtools/graphqlexplorer):
  root/argument navigation and currentMerchant examples; field permission checking
  remains an operator verification step.
- [GraphQL introspection](https://graphql.org/learn/introspection/): query root name,
  named types, wrapper kinds and ofType nullability.
