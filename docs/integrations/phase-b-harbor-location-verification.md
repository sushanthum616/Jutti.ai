# Phase B: operator-assisted Harbor Kitchen location verification

Status: **minimal Sandbox field-selection diagnostic completed; no Square
operational mapper or live capability enabled.** Full Phase B remains incomplete.
This follows PR #237 and the [pure schema probe](phase-b-location-schema-probe.md)
on main `e203872d7a8dbc5745e98bbb449bc7c7dfeb40f9`.

## Scope and provenance

The operator ran the named-type and business queries documented below manually
in Square GraphQL Explorer and supplied results in chat or attachments. The primary
validated those results locally without independently verifying the credential,
HTTP transport origin or environment used for them. No transport receipt was
captured for those responses. Record this as **operator-reported Sandbox evidence,
locally validated, with UNVERIFIED origin**. Do not relabel it
as authenticated provider evidence, SIMULATED or OFFLINE_FIXTURE in an adapter.

The intended merchant and location were compared with earlier operator-supplied
identities. An initial result belonged to the default test account and was
rejected for this restaurant. A subsequent merchant-only result matched. After
correcting a mistaken location selection, the operator confirmed the intended
location was the only location listed for Harbor Kitchen in the Developer Console.
The final supplied response matched both expected identities.

Private identifiers, credentials, authorization headers, screenshots of headers
and raw provider response archives are not included in this document or fixtures.
Local validation summaries are diagnostic aids, not a production audit log.

## Schema metadata checked locally

Attachments containing Query and Location metadata passed the existing strict
`parse_named_type` helper. Merchant and LocationConnection chat responses were
transcribed without formatting escapes, then passed through the same helper.

| Type | Relevant returned shape |
| --- | --- |
| Query (36 fields) | currentMerchant: Merchant, no arguments |
| Merchant (9 fields) | id: ID!; mainLocation: Location; locations: LocationConnection; no arguments on these fields |
| LocationConnection (3 fields) | nodes: [Location!]!; pageInfo: PageInfo!; totalEdgeCount: JsonSafeLong!; no arguments |
| Location (25 fields) | id: ID!; name: String; timezone: TimeZone; currency: Currency; createdAt: DateTime |

The inspected path exposes no per-location selector or pagination arguments.
No location list was queried. The one-object mainLocation projection was reviewed
only after the operator confirmed the intended account's sole listed location.
If that account/selection changes, recheck it before reusing this projection.
Never assume mainLocation always identifies a caller's selected restaurant.

Default introspection can omit deprecated fields. These are properties of the
supplied responses, not a universal proof of absence or a schema-wide inventory.

## Exact approved business projections

First confirm only the credential's merchant identity:

```graphql
query JuttiMerchantIdentity {
  currentMerchant {
    id
  }
}
```

After separate review and operator approval, inspect one location:

```graphql
query JuttiHarborLocation {
  currentMerchant {
    id
    mainLocation {
      id
      name
      timezone
      currency
    }
  }
}
```

Variables are `{}` for both. Intended endpoint:
`https://connect.squareupsandbox.com/public/graphql`.
The final single-line spelling differs only in whitespace from the document above.

No address, phone, email, coordinates, customer, employee, order, payment, bank,
card, arbitrary metadata or sibling location values were requested. This is not
permission to read additional fields or enumerate another account's locations.

## Result and acceptance limits

The final operator-supplied response passed local checks for:

- Exactly data.currentMerchant, containing only id and mainLocation; the location
  contained only id, name, timezone and currency, with no errors or extra fields.
- Merchant and location identities exactly matching the intended test account
  and the independently selected location.
- Nonempty string values; the returned name was Harbor Kitchen, timezone was
  UTC and currency was USD. UTC was checked as a recognized timezone, not inferred
  from a street address or silently converted to another zone.

These were one-off diagnostic checks, not a newly implemented runtime parser,
normalizer, provider admission check or import. Null/error/incomplete/mismatched
responses were not accepted as successful evidence for the intended restaurant.
No current-merchant mismatch was used to overwrite the intended identity.

The result establishes that the supplied minimal response has the expected shape
and values. It does not independently establish effective token scopes, transport
origin, source freshness, real-restaurant ownership, product tenant authorization,
complete location coverage, pagination behavior or availability of other records.
The sole-location count remains operator-reported. A matching name is never identity.

## Credential-selection investigation

Square documents that GraphQL Explorer's access-token selector lists personal
application tokens. An OAuth token for a specific Sandbox test account is entered
in Request Headers. An application display name is not a restaurant identity.

The session produced both matching and mismatching operator-supplied identities.
The evidence does not prove Explorer header precedence, a caching defect, or
which credential was sent on every earlier request. Avoid asserting an Explorer
bug or treating an application label as proof of the selected merchant.
The operator ultimately supplied the matching merchant/location response; no
additional standalone token diagnostic was implemented or executed.

Earlier browser accessibility output exposed a token in the tool transcript;
the operator reported replacing it before continuing. No token value is included
in the committed evidence.

Never copy a credential into chat, Git, screenshots, logs or application models.
No credential store, automatic request runner or broader permission grant was
created by this documentation step. Query success does not verify the credential's
entire scope set. Required scopes and future live access remain separate gates.

## Remaining engineering gate

The [source-revision incompatibility](phase-b-square-schema-incompatibility.md)
remains. The returned Location metadata contains no updatedAt/version field,
and this business response establishes no authoritative source update time.
It cannot be mapped directly into the existing revisioned Phase A PosFact.
Do not substitute fetch time, creation time, a content hash or a guessed value.

The existing [location observation](phase-b-location-observations.md) implementation
remains offline-only. Do not pass this live/operator-reported response through it
by changing its evidence label. A runtime observation-admission/projection design
needs separate review and approval before implementation. Order aggregate work
remains deferred; catalog/order revision, completeness and lifecycle semantics
are not verified by this location response.

SquarePosAdapter remains unavailable. No database model, migration, tenant link,
account activation, credential persistence, synchronization, inventory movement,
order completion, finance update, API route or frontend behavior was changed.
No Phase C work is started and no Phase B completion claim is made.

## Verification for this documentation increment

- Local metadata/response checks described above completed successfully.
- The exact field selection received Astra privacy/design review before the
  operator's read. No location collection was selected.
- Seven relative documentation links, approved query/example alignment, whitespace
  and secret/private-identifier pattern checks passed.
- Astra final review: GO for documentation only, with no unresolved critical/high
  findings. Its provenance-wording clarification was applied.
- No application/database/migration suite is rerun for this documentation-only
  increment. Existing test totals belong to their earlier code changes.

## Official references

- [Square GraphQL Explorer](https://developer.squareup.com/docs/devtools/graphqlexplorer):
  personal token selector, direct OAuth header input and currentMerchant examples.
- [Square Sandbox](https://developer.squareup.com/docs/devtools/sandbox/overview):
  test accounts and per-account authorization.
- [Square GraphQL](https://developer.squareup.com/docs/devtools/graphql):
  field selection, permissions and current-schema limitations.
