"""Deterministic opening-request identity; no database access or mutation."""

import hashlib
import json

from pydantic import TypeAdapter

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_opening import InventoryOpeningRequest


def opening_request_fingerprint(
    restaurant_id: int,
    recorded_by_user_id: int,
    request: InventoryOpeningRequest,
) -> str:
    """Bind exact review inputs to trusted restaurant/actor context.

    The idempotency key locates the operation and is not part of its content hash.
    Same key/different hash must later be rejected by the transaction service.
    This function validates IDs, not identity, roles or database ownership.
    """
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    recorded_by_user_id = identifier.validate_python(recorded_by_user_id)
    # model_construct/model_copy can bypass Pydantic validation; do not trust them.
    fields = {
        name: getattr(request, name)
        for name in InventoryOpeningRequest.model_fields if hasattr(request, name)
    }
    validated = InventoryOpeningRequest.model_validate(fields)
    payload = {
        "version": 1,
        "kind": "opening",
        "restaurant_id": restaurant_id,
        "recorded_by_user_id": recorded_by_user_id,
        **validated.model_dump(mode="json", exclude={"idempotency_key"}),
    }
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
