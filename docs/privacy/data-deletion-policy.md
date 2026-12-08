# Data deletion policy - product draft

Status: NOT legally approved; design only, no deletion endpoint/job in Phase A.

A future deletion request must be authenticated, authorized for the restaurant and
reviewed against the approved retention/audit policy. Disconnect first stops new
collection; it is not proof that imported data has been deleted.

Inventory the restaurant's normalized source facts/projections, derived caches,
exports, model artifacts where applicable, notification records and credentials.
Define the effect on operational and audit references before deleting anything.
Use a bounded audited job and replay-safe progress. Do not silently delete ledger
history, another restaurant's shared reference or required reconciliation evidence.

Return clear requested/in-progress/blocked/completed status. Document exceptions,
backup expiry and how a later restore preserves approved deletion decisions. Do not
promise instant removal from every backup unless the implemented process proves it.
No destructive command or database operation is authorized by this policy draft.
