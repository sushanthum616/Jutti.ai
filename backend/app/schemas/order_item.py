"""Saved OrderItem response fields; ownership checks belong to the read service."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_serializer


OrderItemIdentifier = Annotated[StrictInt, Field(gt=0, le=2147483647)]


class OrderItemRead(BaseModel):
    """Saved quantity and captured unit sale price, not the current menu price."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: OrderItemIdentifier
    restaurant_id: OrderItemIdentifier
    order_id: OrderItemIdentifier
    menu_item_id: OrderItemIdentifier
    quantity: Annotated[StrictInt, Field(gt=0, le=2147483647)]
    sale_price: Decimal = Field(
        strict=True,
        ge=0,
        max_digits=10,
        decimal_places=2,
        allow_inf_nan=False,
        description="Unit price captured at sale time in the restaurant's currency; JSON uses a decimal string with two decimal places.",
    )

    @field_serializer("sale_price", when_used="json")
    def serialize_sale_price(self, value: Decimal) -> str:
        # Reject excess precision during validation; never round historical prices.
        return format(value if value != 0 else Decimal("0"), ".2f")
