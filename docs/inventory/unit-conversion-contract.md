# Inventory units and conversion contract

Status: Phase A executable foundation, December 8, 2026. Implemented in
`backend/app/contracts/units.py`; checked by `backend/tests/test_phase_a_units.py`.
No endpoint, database write, conversion approval service or migration is enabled.

## Existing behavior is preserved

The current Ingredient has a free-text canonical `unit`. Inventory and historical
movements use its exact saved label, and existing transactional services reject
unit mismatches. This phase does not rewrite those strings, move balances or
reinterpret history. A later additive registry must map existing labels only
after review. Normalized Unit codes below are new contract codes, not an
instruction to rename existing units or bypass current service checks.

Existing invoice code in `agents/invoices/units.py` already defines the mass
constants and four-place HALF_UP behavior. This contract uses the same physical
constants and rounding direction. It does not import the agent package or change
its preview. A future agent integration must call the backend-authoritative
contract; parsing a package size from invoice text is only a proposal and never
approval of a factor.

## Dimensions and exact definitions

| Dimension | Contract codes | Exact reference factor |
| --- | --- | --- |
| COUNT | `each`, `count`, `piece` | 1 count each |
| MASS | `g` | 1 gram |
| MASS | `kg` | 1000 grams |
| MASS | `oz` | 28.349523125 grams |
| MASS | `lb` | 453.59237 grams |
| VOLUME | `ml` | 1 millilitre |
| VOLUME | `l` | 1000 millilitres |
| VOLUME | `us_fl_oz` | 29.5735295625 millilitres |
| VOLUME | `us_gallon` | 3785.411784 millilitres |
| PACKAGE | `bottle`, `can`, `bag`, `box`, `case`, `tray`, `pack`, `carton` | No universal factor |

`oz` is mass. Unqualified `gallon`, `gal`, `fl_oz` and `floz` are rejected: the
contract does not guess US versus imperial volume. Count aliases convert only
within count. Mass-to-volume, count-to-mass and other cross-dimension conversions
are refused; density or piece weight is not inferred. A package cannot be the
canonical base unit in this contract, and package-to-package chains are refused.

## Precision policy

`precision_policy = inventory-four-places-half-up-v1`.

- Accept a positive finite Decimal or plain decimal string, never float or bool.
- Input has at most eight integer and twelve fractional digits and must not
  exceed `99999999.9999`. Exponent text, signs, whitespace and noncanonical leading
  zeroes are rejected. Decimal objects are also precision/range checked.
- Convert with exact rational factors, not binary floats or the caller's Decimal
  arithmetic context. Round the complete entered quantity once to four decimal
  places using ROUND_HALF_UP. Do not round a factor before multiplying.
- Reject positive quantities that round to zero and normalized amounts exceeding
  `99999999.9999`. No ledger columns are widened and no implicit SQL rounding is
  permitted.
- One pound in grams is explicitly recorded as `453.5924`, not claimed to be
  physically exact. The entered value, exact factor ratio and policy identify
  the rounding applied. Existing ledger services receive an already normalized
  four-place amount in the reviewed ingredient's exact canonical label.

This is a declared precision decision, not permission to alter historical values.
A conversion result can be recomputed from its stored numerator/denominator and
source quantity. Independently rounded entries can differ from a single bulk
entry; historical entries are never recalculated to hide that difference.

## Approved packages and repeat safety

`PackageConversion` carries a conversion ID, immutable version, restaurant,
ingredient, package unit, content quantity/unit, approving local user and approval
time. Example records are sanitized, not real approvals:

- Chicken: one box contains 10 lb. Entering three boxes with base lb gives 30.0000 lb.
- Coke: one case contains 24 count. Entering four cases gives 96.0000 count.

`normalize_quantity` requires matching restaurant, ingredient and package unit.
Package content and base unit must have the same physical dimension. It rejects
an irrelevant package factor supplied for a fixed-unit conversion. Source version
and the full frozen package snapshot are retained in `NormalizedQuantity`, along
with the exact conversion ratio, entered quantity/unit, base unit and normalized
amount. Revalidating the result recomputes its evidence and rejects tampering.

A supplied `approved_by_user_id` is not proof of permission. The future authenticated
writer must load the exact approved version server-side, check current account and
restaurant permission in its command transaction, and verify approval existed by
recording time. The UI cannot create an approved conversion by posting these
fields. An approval version is never edited; changing a factor creates a new
version. A replay uses the original command's frozen version and evidence rather
than a newly selected factor. The pure function does not implement a durable
idempotency registry or prove that a package is physically correct.

## Frontend contract states

| State | User meaning / action |
| --- | --- |
| configured | A reviewed base unit and any required conversion are available |
| missing_conversion | Show entered package; ask for an explicit approved factor |
| invalid_unit | Do not submit a different dimension or ambiguous volume unit |
| precision_refused | Explain zero-after-rounding or overflow; keep the original entry |
| normalized_preview | Show original entry, factor/version and four-place result before confirmation |

A configured conversion does not prove stock is initialized, recipes are ready or
an account is authorized. The later UI must show those conditions separately.

## Test coverage

Tests cover exact constants, aliases, dimensions, ambiguous units, strict input,
rounding ties, hostile Decimal contexts, overflow, zero-after-rounding, package
scope/version evidence, forged/copied model revalidation and serialization.
