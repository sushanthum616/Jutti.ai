# Data collection policy - product draft

Status: NOT legally approved. Phase A has no provider connection or data collection.
Before a commercial pilot, the operator and legal reviewer must approve the actual
collection, purpose, processor and deployment configuration.

The proposed POS collection is limited to the operational fields in
../integrations/pos-data-boundary.md and normalized-pos-contracts.md. Each optional
feature needs its field selection, minimum scopes, purpose and consent explanation.
Do not collect customer contact data, employee financial data, banking/card data or
raw provider payload archives. New data uses require a separate review.

Cognito identity data and independently reviewed restaurant applications are separate
from POS orders. Their existing access controls are preserved; matching a business
name/email does not prove restaurant authority. Do not silently reuse data for shared
model training, advertising or unrelated purposes.

A future setup screen must show what will be accessed, what will not be accessed,
the connected location and missing information. Imported data is not automatically
current, complete or permission for stock deduction. Provide source/cutoff/status.
