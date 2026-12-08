"""Pure Phase A quantity, category and waste-entry contracts; no persistence.

Normalization is rational arithmetic followed by explicit four-place HALF_UP.
These contracts do not authenticate callers or modify the existing ledger.
"""
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from fractions import Fraction
import re
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BeforeValidator, Field, StrictBool, StrictInt, StrictStr, TypeAdapter, field_validator, model_validator

from app.contracts.common import ContractModel, ContractViolation, Label, OpaqueId, ResourceId, RestaurantId, UtcTime

MAX_QUANTITY = Decimal("99999999.9999")
PRECISION_POLICY = "inventory-four-places-half-up-v1"
_DECIMAL_TEXT = re.compile(r"(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,12})?", re.ASCII)


def _decimal(value: object) -> Decimal:
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, str) and len(value) <= 21 and _DECIMAL_TEXT.fullmatch(value):
        result = Decimal(value)
    else:
        raise ValueError("Use Decimal or bounded plain decimal text")
    if not result.is_finite() or result <= 0 or result > MAX_QUANTITY:
        raise ValueError("Quantity must be finite, positive and within the ledger range")
    exponent = result.as_tuple().exponent
    if exponent < -12 or exponent > 7 or len(result.as_tuple().digits) > 20:
        raise ValueError("Quantity has excessive precision")
    return result


PositiveQuantity = Annotated[Decimal, BeforeValidator(_decimal)]


class Dimension(str, Enum):
    COUNT = "count"
    MASS = "mass"
    VOLUME = "volume"
    PACKAGE = "package"


class Unit(str, Enum):
    EACH = "each"
    COUNT = "count"
    PIECE = "piece"
    GRAM = "g"
    KILOGRAM = "kg"
    OUNCE = "oz"
    POUND = "lb"
    MILLILITER = "ml"
    LITER = "l"
    US_FLUID_OUNCE = "us_fl_oz"
    US_GALLON = "us_gallon"
    BOTTLE = "bottle"
    CAN = "can"
    BAG = "bag"
    BOX = "box"
    CASE = "case"
    TRAY = "tray"
    PACK = "pack"
    CARTON = "carton"


# Exact definitions, represented as immutable tuples instead of mutable public maps.
UNIT_DEFINITIONS = (
    (Unit.EACH, Dimension.COUNT, "1"), (Unit.COUNT, Dimension.COUNT, "1"),
    (Unit.PIECE, Dimension.COUNT, "1"), (Unit.GRAM, Dimension.MASS, "1"),
    (Unit.KILOGRAM, Dimension.MASS, "1000"), (Unit.OUNCE, Dimension.MASS, "28.349523125"),
    (Unit.POUND, Dimension.MASS, "453.59237"), (Unit.MILLILITER, Dimension.VOLUME, "1"),
    (Unit.LITER, Dimension.VOLUME, "1000"), (Unit.US_FLUID_OUNCE, Dimension.VOLUME, "29.5735295625"),
    (Unit.US_GALLON, Dimension.VOLUME, "3785.411784"),
    *((unit, Dimension.PACKAGE, "1") for unit in
      (Unit.BOTTLE, Unit.CAN, Unit.BAG, Unit.BOX, Unit.CASE, Unit.TRAY, Unit.PACK, Unit.CARTON)),
)


def unit_dimension(unit: Unit | str) -> Dimension:
    try:
        parsed = Unit(unit)
    except (ValueError, TypeError):
        raise ContractViolation("unsupported_unit") from None
    return next(d for u, d, _ in UNIT_DEFINITIONS if u == parsed)


def _factor(unit: Unit) -> Fraction:
    return Fraction(next(factor for u, _, factor in UNIT_DEFINITIONS if u == unit))


def _timestamp(value: object) -> object:
    if not isinstance(value, (datetime, str)) or isinstance(value, str) and "T" not in value:
        raise ValueError("Use a timezone-aware timestamp")
    return value


class PackageConversion(ContractModel):
    """One approved immutable version; publication/approval is not performed here."""
    conversion_id: OpaqueId
    version: Annotated[StrictInt, Field(gt=0, le=2147483647)]
    restaurant_id: RestaurantId
    ingredient_id: ResourceId
    package_unit: Unit
    content_quantity: PositiveQuantity
    content_unit: Unit
    approved_by_user_id: ResourceId
    approved_at: Annotated[UtcTime, BeforeValidator(_timestamp)]

    @model_validator(mode="after")
    def dimensions(self) -> Self:
        if unit_dimension(self.package_unit) != Dimension.PACKAGE:
            raise ValueError("A package unit is required")
        if unit_dimension(self.content_unit) == Dimension.PACKAGE:
            raise ValueError("Package chains are not supported")
        return self


class ConversionRequest(ContractModel):
    restaurant_id: RestaurantId
    ingredient_id: ResourceId
    quantity: PositiveQuantity
    entered_unit: Unit
    base_unit: Unit
    package_conversion: PackageConversion | None = None

    @model_validator(mode="after")
    def validate_dimensions(self) -> Self:
        entered = unit_dimension(self.entered_unit)
        base = unit_dimension(self.base_unit)
        if base == Dimension.PACKAGE:
            raise ValueError("Canonical units cannot be packages")
        if entered == Dimension.PACKAGE:
            conversion = self.package_conversion
            if conversion is None:
                raise ValueError("An approved package conversion is required")
            if (conversion.restaurant_id != self.restaurant_id or conversion.ingredient_id != self.ingredient_id
                    or conversion.package_unit != self.entered_unit):
                raise ValueError("Package conversion scope does not match")
            if unit_dimension(conversion.content_unit) != base:
                raise ValueError("Package content and canonical dimensions do not match")
        elif self.package_conversion is not None or entered != base:
            raise ValueError("Cross-dimension conversion is not supported")
        return self


class NormalizedQuantity(ContractModel):
    """Recomputable evidence; no balance or authorization claim."""
    restaurant_id: RestaurantId
    ingredient_id: ResourceId
    entered_quantity: PositiveQuantity
    entered_unit: Unit
    base_unit: Unit
    normalized_quantity: PositiveQuantity
    factor_numerator: Annotated[StrictStr, Field(pattern=r"^[1-9][0-9]{0,39}$")]
    factor_denominator: Annotated[StrictStr, Field(pattern=r"^[1-9][0-9]{0,39}$")]
    package_conversion: PackageConversion | None
    precision_policy: Literal["inventory-four-places-half-up-v1"]

    @model_validator(mode="after")
    def evidence_is_consistent(self) -> Self:
        request = ConversionRequest(restaurant_id=self.restaurant_id, ingredient_id=self.ingredient_id,
            quantity=self.entered_quantity, entered_unit=self.entered_unit, base_unit=self.base_unit,
            package_conversion=self.package_conversion)
        factor = _conversion_factor(request)
        if str(factor.numerator) != self.factor_numerator or str(factor.denominator) != self.factor_denominator:
            raise ValueError("Conversion factor evidence does not match")
        if self.normalized_quantity != _round_quantity(Fraction(request.quantity) * factor):
            raise ValueError("Normalized quantity does not match conversion evidence")
        if self.normalized_quantity.as_tuple().exponent != -4:
            raise ValueError("Normalized evidence requires exactly four decimal places")
        return self


def _conversion_factor(request: ConversionRequest) -> Fraction:
    if request.package_conversion is not None:
        package = request.package_conversion
        return Fraction(package.content_quantity) * _factor(package.content_unit) / _factor(request.base_unit)
    return _factor(request.entered_unit) / _factor(request.base_unit)


def _round_quantity(value: Fraction) -> Decimal:
    scaled = value * 10000
    rounded = (2 * scaled.numerator + scaled.denominator) // (2 * scaled.denominator)
    result = Decimal(f"{rounded // 10000}.{rounded % 10000:04d}")
    if result <= 0:
        raise ContractViolation("quantity_rounds_to_zero")
    if result > MAX_QUANTITY:
        raise ContractViolation("quantity_overflow")
    return result


def normalize_quantity(request: ConversionRequest | dict) -> NormalizedQuantity:
    """Validate including constructed/copied models and compute without ambient Decimal state."""
    try:
        request = ConversionRequest.model_validate(request)
        factor = _conversion_factor(request)
        value = _round_quantity(Fraction(request.quantity) * factor)
        return NormalizedQuantity(restaurant_id=request.restaurant_id, ingredient_id=request.ingredient_id,
            entered_quantity=request.quantity, entered_unit=request.entered_unit, base_unit=request.base_unit,
            normalized_quantity=value, factor_numerator=str(factor.numerator), factor_denominator=str(factor.denominator),
            package_conversion=request.package_conversion, precision_policy=PRECISION_POLICY)
    except ContractViolation:
        raise
    except (ValueError, TypeError, ArithmeticError, AttributeError):
        raise ContractViolation("invalid_quantity_conversion") from None


class CategoryKind(str, Enum):
    FOOD = "food"
    BEVERAGE = "beverage"
    SUPPLY = "supply"


class InventoryCategoryContract(ContractModel):
    category_id: ResourceId
    restaurant_id: RestaurantId
    name: Label
    description: Annotated[StrictStr, Field(max_length=500)] | None = None
    kind: CategoryKind
    sort_order: Annotated[StrictInt, Field(ge=0, le=100000)]
    is_default: StrictBool
    default_key: OpaqueId | None
    is_active: StrictBool
    created_by_user_id: ResourceId

    @model_validator(mode="after")
    def defaults(self) -> Self:
        if self.is_default != (self.default_key is not None):
            raise ValueError("Only default categories carry a default key")
        return self

    @property
    def recipe_eligible(self) -> bool:
        return self.kind != CategoryKind.SUPPLY and self.is_active


def authorize_category_action(*, restaurant_id: int, actor_restaurant_id: int,
                              role: str, active: bool, action: str) -> None:
    """A pure policy check, not identity verification or a persisted permission grant."""
    try:
        expected = TypeAdapter(RestaurantId).validate_python(restaurant_id)
        actual = TypeAdapter(RestaurantId).validate_python(actor_restaurant_id)
    except (ValueError, TypeError):
        raise ContractViolation("category_access_denied") from None
    if (expected != actual or active is not True or type(role) is not str
            or role not in {"owner", "manager"} or type(action) is not str
            or action not in {"create", "rename", "reorder", "archive"}):
        raise ContractViolation("category_access_denied")


class WasteReason(str, Enum):
    SPOILAGE = "spoilage"
    EXPIRED = "expired"
    PREP_WASTE = "prep_waste"
    OVERPRODUCTION = "overproduction"
    DAMAGED = "damaged"
    CUSTOMER_RETURN = "customer_return"
    QUALITY_ISSUE = "quality_issue"
    OTHER = "other"


class WasteEntryContract(ContractModel):
    restaurant_id: RestaurantId
    ingredient_id: ResourceId
    actor_user_id: ResourceId
    request_id: UUID
    occurred_at: Annotated[UtcTime, BeforeValidator(_timestamp)]
    reason: WasteReason
    note: Annotated[StrictStr, Field(max_length=500)] | None = None
    conversion: NormalizedQuantity

    @field_validator("request_id", mode="before")
    @classmethod
    def explicit_uuid(cls, value: object) -> object:
        if isinstance(value, UUID):
            return value
        if isinstance(value, str):
            try:
                parsed = UUID(value)
            except ValueError:
                pass
            else:
                if str(parsed) == value.lower():
                    return parsed
        raise ValueError("An explicit canonical UUID is required")

    @model_validator(mode="after")
    def same_scope(self) -> Self:
        if (self.conversion.restaurant_id != self.restaurant_id
                or self.conversion.ingredient_id != self.ingredient_id):
            raise ValueError("Waste conversion scope does not match")
        return self


def validate_waste_entry(entry: WasteEntryContract | dict, *, now: datetime) -> WasteEntryContract:
    """Pure preparation check; writer must authenticate, authorize and persist atomically."""
    try:
        now = TypeAdapter(Annotated[UtcTime, BeforeValidator(_timestamp)]).validate_python(now)
        entry = WasteEntryContract.model_validate(entry)
        if entry.occurred_at > now:
            raise ContractViolation("waste_time_in_future")
        if entry.conversion.package_conversion is not None and entry.conversion.package_conversion.approved_at > now:
            raise ContractViolation("conversion_approval_in_future")
        return entry
    except ContractViolation:
        raise
    except (ValueError, TypeError, AttributeError):
        raise ContractViolation("invalid_waste_entry") from None
