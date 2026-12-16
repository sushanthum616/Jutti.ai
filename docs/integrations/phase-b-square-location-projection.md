# Phase B: offline Square location diagnostic projection

Status: **pure diagnostic projection only; no live admission or Square capability
activation.** This increment implements the user-approved parser and focused tests
following the operator-assisted field-selection check recorded in PR #238.
It is not full Phase B completion or Phase C.

## API and exact input

[project_square_location_response](../../backend/app/integrations/pos/square_location_projection.py)
accepts JSON text or UTF-8 bytes plus an exact `SourceScope` instance. It returns
`SquareLocationDiagnostic`, containing a neutral
[LocationObservation](../../backend/app/contracts/pos_snapshots.py).
It does not accept an already-decoded dictionary, an evidence flag, credentials,
request options or a provider endpoint.

The selected response shape is exactly:

```text
data
  currentMerchant
    id
    mainLocation
      id
      name
      timezone
      currency
```

Every object must have exactly those fields. No errors member is permitted,
including an empty errors collection. Unknown keys at any level fail closed;
missing/null values, malformed JSON, duplicate keys, nonfinite constants, invalid
UTF-8, unpaired escaped surrogates and non-string leaves are rejected.

The 256 KiB bound counts UTF-8 bytes for both text and byte inputs before JSON
parsing. Empty IDs fail; nonempty IDs must exactly match the expected scope.
The existing label, timezone and supported-currency rules validate destination
values. Nothing is defaulted. The parser does not select or enumerate locations.

## Scope and identity

Scope must be an exact `SourceScope`, not a dictionary or subclass. The parser
checks its retained field set and Pydantic extras before revalidating a plain
copy; contaminated model copies and invalid constructed models are rejected.
Provider must be Square and environment Sandbox.

All five existing scope dimensions are preserved: restaurant, provider,
environment, external merchant and external location. The returned
`SourceIdentity` uses the existing location object kind and the same external
location ID as its external object ID. Merchant and location IDs in the response
must both match the supplied scope; display names are not identity keys.

A caller's restaurant ID is not tenant authorization. A successful parse proves
neither ownership nor that a token had permission to read the response. No data
is stored, linked to an account or sent to a service by this function.

## Diagnostic provenance and isolation

The frozen wrapper has fixed non-init fields `origin="UNVERIFIED"` and
`evidence="DIAGNOSTIC_ONLY"`. Its representation excludes the observation values.
It is not an admission token, provider receipt, `PosFact`, `AdapterPage`, or
observation accepted by the existing offline preview. Passing the wrapper to
that preview fails without consuming a pending read.

The nested observation is deliberately extractable and contains only normalized
allowlisted values. Python callers can construct wrappers or deliberately extract
and relabel values. This wrapper is an accidental-misuse guard, not a technical
security boundary against hostile code. Do not label operator/live input as
OFFLINE_FIXTURE or SIMULATED to feed it into a preview. No evidence-mode union or
existing preview/query semantics are changed.

There are no source timestamps or versions. The
[source-revision incompatibility](phase-b-square-schema-incompatibility.md) remains;
no collection time, creation time or hash is substituted. The existing
[offline observation coordinator](phase-b-location-observations.md) still owns its
separate same-process replay/read-slot semantics. This stateless parser adds no
replay authority, durable checkpoint, freshness or completeness claim.

The module is not registered at application startup or wired to SquarePosAdapter,
read_page, HTTP routes, capability declarations or the observation coordinator.
The Square adapter continues to refuse reads. No transport, credential handling,
database/migration, account activation, inventory, finance or order effect exists.

## Safe failure surface

| Failure | Existing finite AdapterError code |
| --- | --- |
| Invalid scope, input encoding/JSON/shape/required value | INVALID_RESPONSE |
| Over the UTF-8 byte limit | CAPACITY_EXCEEDED |
| Any root errors member | PARTIAL_RESPONSE |
| Unselected extra object fields | PRIVACY_BOUNDARY_REJECTED |
| Nonempty merchant/location ID differs from expected scope | SOURCE_CONFLICT |

Errors are raised outside the rejected parse exception context after clearing
payload and scope references in the public parser frame. No raw provider error
message, body, rejected validation dump or credential is returned. This does not
erase the caller's own variables or prevent unrelated caller-side logging.

## Verification scope

Focused tests use explicitly synthetic identifiers and values, not captured
Harbor Kitchen responses or real merchant/location IDs. Coverage includes valid
projection, all scope dimensions, contaminated copies, exact fields, unknown and
prohibited fields, missing/null/malformed values, duplicate keys, Unicode byte
bounds, safe error surfaces, immutable provenance and preview rejection.

The existing Phase A/B regressions and POS isolation tests remain authoritative.
The isolation test scans new POS modules for forbidden network/database/domain
imports and confirms application startup does not import integration modules.
Verification executed for this increment:

- New focused projection tests: **89 passed**.
- Focused projection plus existing startup/import isolation: **91 passed**.
- Combined unchanged Phase A/B regressions and new tests: **1,101 passed**.
- Both test runs treated warnings as errors; no test was weakened to admit Square.
- Syntax, four local documentation links, privacy-pattern and whitespace checks
  passed.
- Astra 6.3 High final source review: **GO**, with no unresolved critical/high
  findings. Its independent test rerun was blocked by WSL access; the primary
  executed the combined suite and the worker executed the focused run above.

No authenticated provider request, database test or migration run is needed for
this pure increment. Any later trusted transport/observation admission, projection
profile activation, account binding or runtime integration needs separate approval.
