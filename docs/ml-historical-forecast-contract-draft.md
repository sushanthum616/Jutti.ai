# Historical takeaway forecast contract — draft for backend review

Status: **Proposal only; not an implemented or finally agreed HTTP contract.**
Prepared October 17, 2026; revised October 19, 2026. ML owner: Swagat Neupane.
Backend owner: Sushant Humagain.

## 1. Authority and scope

[Review approval in issue #78](https://github.com/sushanthum616/RestroPilot/issues/78#issuecomment-6237861487)
authorizes contract drafting for the current takeaway model. Dataset inspection,
mapping execution, imports, replacement, retraining, database changes and artifact
transfer remain on hold. No endpoint or backend/frontend/agent behavior changes
are included. This draft does not complete Milestone #2A.

Proposed first slice: one read-only historical next-day recorded-item-quantity
prediction using a server-approved immutable model/history generation. Preserve
research labeling. No current-demand, completed-sales, revenue, ingredient need,
preparation-plan or inventory-write output is supported.

The retired synthetic numeric-ID ForecastService and its endpoint proposal are
not resumed. This document takes precedence only as a new proposal, not as an
approval overriding existing decisions.

## 2. Existing interface and identity

Current source: `ml/src/takeaway_inference.py`.

```python
service = TakeawayExperimentService(trusted_model_path, restaurant_key, history)
result = service.forecast(target_date, menu_item_key)
```

| Item | Source restaurant | Source item key | Existing inference eligibility |
| --- | --- | --- | --- |
| Pilau Rice | `takeaway_r2` | `takeaway_r2:item:1bc816b892e21700` | Requires eligible history and target |
| Naan | `takeaway_r2` | `takeaway_r2:item:f697045c1c2d88a7` | Requires eligible history and target |
| Plain Papadum | `takeaway_r2` | `takeaway_r2:item:bc946896778f01f9` | Refused: no eligible validation examples |

These three documented `takeaway_r2` keys are the proposed initial
**server-owned exposed-source-item allowlist**. Once approved, it would be the
trusted source inventory independent of the model's selected/validated item sets;
model selection does not
create source identity or grant exposure. The allowlist and its availability would
be backend configuration, not a check the current Python service performs. Plain
Papadum is therefore a known exposed source item even though it lacks usable
model capability. An item absent from this allowlist is treated as not found.

These are documented source identities, not new mapping results or database IDs.
No application restaurant/menu IDs are assigned by this draft. Proposed initial
transport uses source keys; any later numeric-ID interface requires an explicit
reviewed mapping bound to its environment, source manifest and generation.
Matching names or old synthetic IDs never establish identity equivalence.

## 3. Data meaning and required history

- Target: `recorded_order_quantity_on_observed_days`, in recorded item units.
  Source records do not establish order completion or unmet customer demand.
- Dates are source calendar dates. Timezone remains JSON `null`; do not substitute
  UTC, the development restaurant timezone or the server timezone.
- Internal history fields: `restaurant_key`, `menu_item_key`, `date`,
  `quantity_observed`. The current validator accepts positive finite integer
  observed quantities and rejects duplicate restaurant/item/date keys. It does
  not implement a confirmed-zero-sales or completed-sales contract.
- Missing item-days remain unknown. Do not forward-fill, interpolate or insert
  zero values. Repeated upstream transaction records remain included when
  preparing the primary model's daily quantity aggregates; deduplicated
  sensitivity output cannot be substituted. The resulting inference history has
  one positive integer aggregate per restaurant/item/date. Duplicate rows at
  that inference grain are invalid, not additional transactions to sum at request
  time.
- The current service requires records for the requested item on every date
  T−28 through T−1, its latest record exactly T−1, and no target/future records
  for that item; T must follow the model's selection cutoff. The proposed backend
  first validates the approved snapshot independently of T, then checks whether
  T is the single date that snapshot supports.
- The first scope accepts only T equal to the day after the approved snapshot's
  requested-item end. A later date is not a multi-day forecast, and an earlier
  date is not replayed against full untrimmed history. Additional historical
  replay dates require separately approved snapshots.
- Record presence does not establish authoritative availability or completeness.
  Keep `completed_sales_verified=false` and `completeness_verified=false`.
- No current-date inference, recursive multi-day forecasts, prediction intervals
  or automatic rounding into preparation quantities are proposed.

## 4. Proposed transport and access rules

Route for discussion, **not allocated or implemented**:

```text
GET /api/v1/research/forecasts/recorded-quantity
    ?restaurant_key=takeaway_r2
    &menu_item_key=takeaway_r2:item:1bc816b892e21700
    &date=2019-07-30
```

Backend owner must confirm route placement and access mechanism before coding.
Proposal: the first environment is a restricted internal research environment
with explicit server-configured permitted source restaurants and a separately
approved caller-access mechanism. Network locality or URL keys alone do not
provide authorization. Public exposure and new authentication implementation are
outside this review. No application access to a numeric restaurant implicitly
permits access to a source restaurant.

Require exactly the three query parameters above, once each. Validate strict
nonempty source-key strings (proposed maximum 128 characters) and exact valid
`YYYY-MM-DD` dates. Reject missing, repeated, unknown, extra or invalid query
parameters, including `days`, model paths, history uploads, generation overrides
and client-supplied mapping. Case-sensitive source keys must match trusted
configured identities. The backend must explicitly validate query cardinality,
names and values before framework parsing or validation can emit a response;
FastAPI's default error shape and dependency ordering must not be assumed to
satisfy this contract. Future implementation needs route-scoped validation and
error rendering so existing APIs keep their current responses. Every such query
refusal uses the sanitized Section 6
`detail: {code, message}` envelope with `invalid_forecast_request` and 422.

Proposed refusal order, implemented explicitly by the future backend:

1. Establish caller authentication and research access. Credential rejection is
   401 or 403 as applicable; an unavailable verifier or identity store is 503.
2. Validate all query syntax, names, cardinality and values; reject defects with
   422 before any source or generation lookup.
3. Load the server-owned exposed-source-item allowlist and resolve permitted
   source restaurant/item scope. An unavailable allowlist is 503. An unknown or
   caller-disallowed source identity is the same sanitized 404, without revealing
   which condition applied.
4. Capture one configured generation and validate its usability, including the
   selected/validated capability for this known item, history schema, one
   requested-item aggregate on every date E−27 through E for its approved
   snapshot end E, no later requested-item records, and model/runtime
   compatibility. Invalid or gapped snapshot history is 503 independently of the
   requested T.
5. Evaluate the captured generation's supported target-date predicate. For a
   usable item, T must equal E plus one calendar day and follow the artifact
   selection cutoff. A well-formed date outside those bounds is 422, including
   when valid snapshot records would be target/future records relative to that
   unsupported T.
6. Perform inference and validate the result. No status is inferred by parsing
   `TakeawayForecastError` text.

Thus an unusable generation or gapped history yields 503 even when the date is
also unsupported; unsupported dates reach 422 only after generation readiness is
established. Neither result is a fabricated zero forecast.

Proposed response header: `Cache-Control: no-store`. Backend must bound request
admission and inference work using approved configuration; no numerical runtime
limits are asserted here.

## 5. Proposed success response

Retain the current service result fields, with an additional backend-owned
`integration` context. The existing Python service does not emit that extra block.
Example below is **illustrative**: quantity and dates use an existing documented
historical replay, not a new execution or an approved HTTP reference.

```json
{
  "restaurant_key": "takeaway_r2",
  "menu_item_key": "takeaway_r2:item:1bc816b892e21700",
  "date": "2019-07-30",
  "predicted_recorded_quantity": 5.786962471658667,
  "method": "model",
  "model_version": "takeaway-observed-rf-v1",
  "context": {
    "research_only": true,
    "production_ready": false,
    "target": "recorded_order_quantity_on_observed_days",
    "completed_sales_verified": false,
    "completeness_verified": false,
    "history_through": "2019-07-29",
    "training_label_end": "2018-12-24",
    "selection_cutoff": "2019-03-31",
    "timezone": null
  },
  "integration": {
    "generation_id": "illustrative-generation-not-configured",
    "model_sha256": "064e963432d6fbbff4ba42879fedf78fc97128268bf8f017c6196d136d1e3312",
    "input_manifest_sha256": "15822eb1ea28a1d01d255fc6d15cf0925996c646e3ecd215b542442e9d78a1fc",
    "history_sha256": "<64-lowercase-hex-characters-to-be-approved>",
    "generation_manifest_sha256": "<64-lowercase-hex-characters-to-be-approved>",
    "history_from": "2019-07-02",
    "history_through": "2019-07-29"
  }
}
```

`history_from/through` illustrate the 28-day requested-item replay window, not
other items' global bounds or a newly verified serving snapshot. The two numeric
digests copied from `ml/active-model.json` identify the registered model artifact
and its **training input manifest**; they do not bind a serving history. Hash the
complete actual serving snapshot bytes and specify serialization, item scope,
bounds, model/runtime compatibility and the related digests in a separate approved
generation manifest. `history_sha256` and `generation_manifest_sha256` above are
conspicuous placeholders, not verified digests; the generation ID is illustrative
too. No history/artifact bytes were read for this review. Backend must validate
finite, nonnegative output and preserve its unrounded fractional value. Do not attach
historical pooled MAE as an individual prediction's confidence interval.

## 6. Proposed stable refusal contract

Envelope:

```json
{
  "detail": {
    "code": "forecast_unavailable",
    "message": "Historical research forecasting is unavailable for this request."
  }
}
```

| Status | Proposed code | Condition |
| --- | --- | --- |
| 401 | `authentication_required` | Missing/invalid caller credentials under the separately agreed access mechanism |
| 403 | `research_access_denied` | Authenticated caller lacks research capability |
| 404 | `research_scope_not_found` | Syntactically valid source identity is absent from the available exposed-source-item allowlist or outside the caller's permitted scope; use the same sanitized response |
| 422 | `invalid_forecast_request` | Missing, invalid, repeated or extra query parameters; or a valid date that fails a usable generation's explicit target predicate |
| 503 | `forecast_unavailable` | Caller verifier/identity store or source allowlist unavailable; no usable generation; a known permitted source item lacks selected/validated model capability; approved history is invalid/gapped; or configuration is incompatible |
| 500 | `forecast_internal_error` | Unexpected failure with no safe approved result |

These codes and precedence need backend agreement. All errors from this proposed
forecast route, including framework-level missing/repeated/extra/invalid query
errors, must emit only the sanitized `detail: {code, message}` shape; no raw
validation details or unhandled framework response should escape. Existing API
response formats are outside this proposal. The source allowlist cannot be
inferred from matching names or model selection alone. A known permitted source
item absent from model capability, including selected-but-unvalidated Plain
Papadum, is 503, not a claim that a database record is missing. A source item
absent from the approved allowlist is 404. Verifier or identity-store outages
never become 401/403. If admission limits later require 429, agree its envelope
and retry behavior separately.

| Simultaneous condition after any earlier checks pass | Winning result | Reason |
| --- | --- | --- |
| Authentication/access service unavailable and malformed query | 503 `forecast_unavailable` | Access readiness precedes query syntax; outage is not bad credentials |
| Malformed query and unknown or out-of-scope source identity | 422 `invalid_forecast_request` | Syntax precedes source disclosure checks |
| Malformed query and unavailable source allowlist or generation | 422 `invalid_forecast_request` | Syntax is resolved before those lookups |
| Valid syntax, unavailable source allowlist and otherwise unknown/disallowed source | 503 `forecast_unavailable` | Source membership cannot be established |
| Valid syntax, unknown or out-of-scope source and unavailable generation | 404 `research_scope_not_found` | Source scope precedes generation lookup |
| Known permitted Plain Papadum and unsupported date | 503 `forecast_unavailable` | Known item lacks validated capability before date evaluation |
| Known permitted item with unavailable generation and unsupported date | 503 `forecast_unavailable` | Generation readiness precedes supported-date evaluation |
| Supported item with gapped/invalid history and unsupported date | 503 `forecast_unavailable` | History readiness precedes supported-date evaluation |
| Usable generation and unsupported date | 422 `invalid_forecast_request` | Date predicate now has a trusted basis |

The current `TakeawayForecastError` has no typed subcodes. **Never parse its
message text** to infer HTTP status. Backend can classify independent request,
access and configuration validation. Residual known service refusals use generic
503; finer classifications require an agreed typed interface in a later approved
implementation task. Unexpected exceptions use sanitized 500. Responses must not
expose stack traces, paths, credentials, raw history or internal artifact content.

## 7. Proposed transfer and provenance procedure

No transfer is approved or performed. Proposal for later owner approval:

1. Confirm redistribution rights, named recipients and a private authenticated
   transfer channel. The owner must name the channel; public GitHub assets,
   repository commits and issue attachments are not approved channels.
2. Transfer only the agreed trusted model, minimal approved snapshot, manifest
   and checksum inventory. Never accept a caller-uploaded joblib model or a
   caller-selected path through the forecasting request.
3. Obtain expected digests from trusted owner-approved configuration, not solely
   from a checksum file accompanying untrusted payloads. Keep the existing
   training-input-manifest digest distinct from the new serving-generation
   manifest digest. Verify actual model, history and generation-manifest bytes,
   their relationship, schema, source scope, feature and runtime compatibility
   before publishing a generation.
4. Deserialize only a trusted verified artifact. Use the same verified immutable
   bytes for loading/parsing, with protection against replacement between check
   and use. Current `active_model_path()` checks then returns a path; it does not
   by itself provide this backend binding guarantee or verify history bytes.
5. Record hashes and decisions without publishing data or model binaries.

Checksum agreement establishes identity/integrity against a trusted reference,
not licensing, safety of arbitrary serialized objects or real-world validity.

## 8. Compatible refresh and per-request consistency

Server-owned configuration selects one immutable generation: loaded service,
metadata/context, item scope, snapshot bounds and verified digests. The caller's
effective research scope is checked at admission against server-owned policy.
A request captures one generation after that check and uses its history, model,
target predicate and provenance for both prediction and response context.

Build and validate a candidate generation off the serving path, then publish it
atomically. An in-flight request retains its original generation. A failed refresh
must never publish partial state or relabel the old result with new provenance.
The previously valid generation may serve only requests still valid for its own
snapshot and access policy; otherwise return unavailable. No stale prediction is
silently represented as a new target date.

A refreshed snapshot may reuse the existing model only when explicitly approved
as compatible with source meaning, feature/runtime contract, item scope and model
metadata. Refresh does not imply retraining. Construct a new service because the
current service copies its history. Scope or semantic changes require a new joint
review; this contract does not promote the model to production.

## 9. Future acceptance evidence — not executed API tests

| Case | Required result |
| --- | --- |
| Historical success | Approved item/snapshot returns the same quantity and context as direct Python |
| Numerical parity | Record unrounded values and absolute difference; proposed tolerance ≤1e-9 units for identical artifact/runtime, pending agreement |
| Input/access | Reject malformed/repeated/extra inputs and unauthorized source scope without cross-scope disclosure |
| Query envelope | Missing, repeated, extra and invalid parameters each return sanitized 422 `detail: {code, message}`, including when default framework validation would differ |
| Access overlap | Unauthorized caller plus malformed query returns the appropriate 401/403; verifier/identity-store outage plus malformed query returns 503, never 401/403 |
| Syntax/source overlap | Malformed query plus unknown/out-of-scope source returns 422; valid query plus unknown/out-of-scope source returns indistinguishable 404 |
| Source inventory overlap | Unavailable allowlist plus valid syntax returns 503; an absent item returns 404 when the allowlist is available |
| Generation/date overlap | Unavailable generation, Plain Papadum capability refusal or gapped history plus unsupported date returns 503; usable generation plus unsupported date returns 422 |
| Validation order | Instrument the forecast route to prove no inference starts before caller access, query syntax, source scope, generation readiness and date checks all pass |
| History | Gapped/invalid approved snapshot returns 503 without zero filling or synthetic fallback; a valid snapshot with T other than E+1 returns 422 even if its records are target/future relative to T |
| Capability | Unknown item and Plain Papadum refuse under agreed precedence |
| Provenance | Changed/missing model, snapshot or manifest fails generation validation; mismatched source/mapping never serves |
| Refresh | In-flight result/context stays on one generation; failed refresh does not corrupt serving state |
| Side effects | No training, imports or order/stock/threshold writes during requests; backend supplies implementation evidence |
| Consumer | Historical dates and research limits remain explicit; errors do not become zero quantities |

Backend owner supplies the approved revision, environment, access mechanism and
configured generation. Swagat records ML revision, runtime, hashes, exact requests,
sanitized responses, Python references and pass/fail results. Both owners review
acceptance. Historical API parity does not validate current demand or inventory
planning. Broader frontend/agent adoption remains separately scoped.

## 10. Existing software evidence and review decisions

- Earlier local software check on October 17, at
  `f817bd725a4f6e689dea9c098682c4de65c59175`: **69 ML tests passed**, Ruff
  lint passed, **26 files** passed formatting. These used temporary fixtures, not
  new inspection/retraining of supplied datasets.
- [Sushant's follow-up review in issue #78](https://github.com/sushanthum616/RestroPilot/issues/78#issuecomment-6246300181)
  prompted this document-only revision on branch
  `feature/ml-forecast-contract-clarifications` at
  `0eabcc440935e621c8ef36052b6d77fa567ad6f6`. It adds proposed refusal
  precedence and acceptance cases without new model runs, dataset inspection or
  runtime implementation.
- On October 19, software verification at this revision's base again
  passed **69 ML software tests**, Ruff lint and Ruff formatting for **26
  files**. These checks used temporary fixtures; they do not establish new
  forecasting accuracy or serving parity.
- [Passing ML CI on the draft base](https://github.com/sushanthum616/RestroPilot/actions/runs/39055049533):
  historical software evidence for the draft base. It does not establish HTTP
  implementation or serving parity.
- [Merged integration checklist, PR #107](https://github.com/sushanthum616/RestroPilot/pull/107).
- [ML handoff at the referenced main revision](https://github.com/sushanthum616/RestroPilot/blob/ce96e4c6af1622753dc51acb35b2b5e7e3fb0e00/docs/ml-takeaway-backend-handoff.md).

Backend review should confirm or amend: source-key route versus mapped-ID route;
caller access and scope policy; response additions and error precedence;
serialization and trusted digest binding; private transfer rights and channel;
approved snapshot/generation and runtime budgets; refresh rules; parity
tolerance. Mapping values, transfer authorization and an implementation/test
environment remain unresolved. No implementation should be inferred from approval
of this draft's direction alone.
