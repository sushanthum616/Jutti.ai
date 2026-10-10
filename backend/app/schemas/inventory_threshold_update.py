"""Strict internal update representations; no public HTTP route."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_serializer, model_validator

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_threshold_configuration import (
    InventoryThresholdConfigurationRequest, InventoryThresholdConfigurationResult,
    ThresholdQuantity, ThresholdUnit, canonical_quantity,
)


class InventoryThresholdUpdateRequest(InventoryThresholdConfigurationRequest):
    expected_threshold_id: IngredientIdentifier
    expected_revision: IngredientIdentifier


class InventoryThresholdUpdateResult(InventoryThresholdConfigurationResult):
    expected_threshold_id: IngredientIdentifier
    expected_revision: IngredientIdentifier
    previous_quantity: ThresholdQuantity
    previous_revision: IngredientIdentifier
    new_revision: IngredientIdentifier
    outcome: Literal["updated", "unchanged"]

    @model_validator(mode="after")
    def consistent_original_result(self):
        if self.threshold_id != self.expected_threshold_id:
            raise ValueError("Result policy must match the reviewed identity")
        if self.previous_revision != self.expected_revision:
            raise ValueError("Result revision must match the reviewed revision")
        if self.outcome == "updated":
            if (self.previous_quantity == self.threshold_quantity
                    or self.new_revision != self.previous_revision + 1):
                raise ValueError("Changed results require changed quantity and one revision increment")
        elif (self.previous_quantity != self.threshold_quantity
                or self.new_revision != self.previous_revision):
            raise ValueError("Unchanged results must preserve quantity and revision")
        return self

    @field_serializer("previous_quantity", when_used="json")
    def serialize_previous_quantity(self, value):
        return canonical_quantity(value)


class InventoryThresholdUpdateReview(BaseModel):
    """Short-lived authorized snapshot, not a reservation or write authorization."""
    model_config = ConfigDict(extra="forbid", frozen=True)

    restaurant_id: IngredientIdentifier
    ingredient_id: IngredientIdentifier
    threshold_id: IngredientIdentifier
    revision: IngredientIdentifier
    threshold_quantity: ThresholdQuantity
    unit: ThresholdUnit

    @field_serializer("threshold_quantity", when_used="json")
    def serialize_quantity(self, value):
        return canonical_quantity(value)
