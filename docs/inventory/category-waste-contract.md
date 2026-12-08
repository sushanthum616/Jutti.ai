# Restaurant categories and waste-entry contract

Status: Phase A pure contracts, December 8, 2026. No category/waste endpoint,
persistence model or migration is added. Executable definitions are in
`backend/app/contracts/units.py`; tests are in `backend/tests/test_phase_a_units.py`.

## Categories extend existing ingredients

Keep existing Ingredient and Inventory IDs and the stock movement ledger. A later
category relation is additive, restaurant-owned and protected by matching
restaurant foreign keys. Defaults and custom categories use the same record
shape. `InventoryCategoryContract` defines category/restaurant IDs, name,
optional description, kind, sort order, default marker/key, active state and
creating local user. A default requires a stable default key; a custom category
must not carry one. Seed defaults once per restaurant and preserve identity if
renamed. Name uniqueness/case policy and concurrent ordering require database
constraints in their later phase; this pure model does not enforce persistence.

Starter defaults are Vegetables, Fruits, Meat, Poultry, Seafood, Dairy, Spices,
Grains, Other Dry Goods, Sauces and Condiments, Oils, Bakery, Beverages, Packaging,
Cleaning Supplies and Other. Frozen is a storage tag, not an exclusive ingredient
category. Alcohol is not enabled by this phase. Default creation is not run now.

`kind` is `food`, `beverage` or `supply`. The `recipe_eligible` Python property is
true only for active food/beverage categories and false for supplies or archived
categories. It is derived, not a serialized field or permission to change recipes.
A later ingredient/recipe writer must enforce the reviewed policy, including when
an existing ingredient's category changes. Category changes must not rewrite old
recipe or stock history.

`authorize_category_action` permits active same-restaurant owner/manager callers
for create, rename, reorder and archive. Delete, staff, foreign restaurant,
inactive and malformed contexts are denied. This function is a policy check, not
Cognito authentication or current database grant verification. The future write
transaction must recheck active identity-link state/version and current local
user permission. No frontend restaurant/user ID establishes authority.

Archive preserves category identity, stock items and history. References with
history must not be destructively deleted. Whether active ingredients must be
moved before archive is an owning-phase UX/database decision, not an automatic
rename or reassignment in Phase A.

### Frontend category states

Configured: show the selected active category. Missing category: ask the manager
to choose one without hiding the existing stock record. Archived category: show
its retained label in history and offer an active replacement for new entry.
A supply category is not eligible for food recipe expansion. Permission denied
must not fall back to a demo owner.

## Extend existing waste, do not replace it

The current internal waste transaction already checks the trusted local actor,
claims a restaurant-scoped idempotency key, reconciles the ledger, checks units
and sufficient stock, inserts a negative movement and changes the balance
atomically. It has no new public endpoint in this phase. Existing reason/history
and reversal rules remain unchanged.

`WasteEntryContract` supplements a future authenticated command with:

- Restaurant, ingredient and local actor identifiers.
- Explicit canonical UUID request/idempotency identifier.
- Time the waste occurred, independently from server recording/commit time.
- Reason code: spoilage, expired, prep_waste, overproduction, damaged,
  customer_return, quality_issue or other.
- Optional bounded note.
- Entered quantity/unit, normalized quantity, factor/version and precision policy
  through the frozen `NormalizedQuantity` evidence.

`validate_waste_entry(entry, now=...)` revalidates even constructed/copied models,
checks matching restaurant/ingredient scope, rejects future occurrence and future
package approval times, and requires an aware trusted clock. Backdated occurrence
is allowed; a newly approved explicit factor may be used to describe historical
waste after manager review. Neither the model nor the function authenticates the
actor or verifies a persisted approval. Free notes are local manager input, not
permission to store provider payloads or sensitive personal data.

### Future command transaction

One transaction must save the waste operation/detail, negative movement, balance
change, audit evidence and durable low-stock-evaluation work together. Reuse the
existing ledger and request fingerprint; do not create a second waste balance or
call a committing service inside another transaction. Current public wrappers
must remain stable while an internal transaction-scoped core is reviewed later.

Recheck the identity link and current local role inside that same transaction.
A same-command retry must be authorized again and return original evidence,
including its frozen conversion, without deducting again. Changed input or factor
under the same key conflicts. Missing/unknown/uninitialized stock or insufficient
stock remains an explicit refusal. Historical waste is immutable; corrections use
the reviewed reversal/adjustment mechanism and retain the original record.

The outbox worker later rechecks low-stock state; a crash after commit must not
lose follow-up work. A notification is not created merely by reading a report.

### Frontend waste states

| State | Required behavior |
| --- | --- |
| recording | Keep original input and command UUID; prevent accidental extra commands |
| succeeded | Show committed receipt and original/normalized quantities |
| invalid_unit | Request a valid unit or approved conversion; do not guess |
| insufficient_stock | Show refusal; do not fabricate a negative stock balance |
| duplicate/replay | Show original receipt; do not imply another deduction |
| uncertain_result | Check/retry the original command; an absent response is not proof of rollback |

These states are contract requirements for later integration, not UI components
or HTTP status mappings implemented in this phase.
