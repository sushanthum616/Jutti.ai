from datetime import datetime, timedelta, timezone
from decimal import Decimal, Inexact, Rounded, localcontext
from itertools import product
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.contracts.common import ContractViolation
from app.contracts.units import (
    CategoryKind, ConversionRequest, Dimension, InventoryCategoryContract,
    NormalizedQuantity, PackageConversion, PRECISION_POLICY, Unit, WasteEntryContract,
    WasteReason, authorize_category_action, normalize_quantity, unit_dimension,
    validate_waste_entry,
)

NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
KEY = UUID("98469478-edbc-4284-9f01-45717c11bcc1")


def conversion(**changes):
    data = dict(restaurant_id=1, ingredient_id=2, quantity="1", entered_unit="g", base_unit="g")
    data.update(changes)
    return normalize_quantity(data)


def package(**changes):
    data = dict(conversion_id="chicken-box", version=1, restaurant_id=1, ingredient_id=2,
                package_unit="box", content_quantity="10", content_unit="lb",
                approved_by_user_id=3, approved_at=NOW)
    data.update(changes)
    return PackageConversion(**data)


def category(**changes):
    data = dict(category_id=4, restaurant_id=1, name="Spices", description=None,
                kind="food", sort_order=0, is_default=True, default_key="spices",
                is_active=True, created_by_user_id=3)
    data.update(changes)
    return InventoryCategoryContract(**data)


def waste(**changes):
    data = dict(restaurant_id=1, ingredient_id=2, actor_user_id=3, request_id=KEY,
                occurred_at=NOW, reason="spoilage", note=None, conversion=conversion())
    data.update(changes)
    return data


@pytest.mark.parametrize("unit,dimension", [
    ("each", "count"), ("count", "count"), ("piece", "count"), ("g", "mass"),
    ("kg", "mass"), ("oz", "mass"), ("lb", "mass"), ("ml", "volume"),
    ("l", "volume"), ("us_fl_oz", "volume"), ("us_gallon", "volume"),
    *((u, "package") for u in ["bottle", "can", "bag", "box", "case", "tray", "pack", "carton"]),
])
def test_dimensions_are_explicit(unit, dimension):
    assert unit_dimension(unit) == dimension


@pytest.mark.parametrize("unit", ["fl_oz", "floz", "gallon", "gal", "Grams", " grams", "grams", "", True, 1, None])
def test_unknown_or_ambiguous_units_are_not_guessed(unit):
    with pytest.raises(ContractViolation, match="unsupported_unit"):
        unit_dimension(unit)


@pytest.mark.parametrize("qty,entered,base,expected", [
    ("1", "kg", "g", "1000.0000"), ("1", "lb", "g", "453.5924"),
    ("1", "oz", "g", "28.3495"), ("16", "oz", "lb", "1.0000"),
    ("1", "l", "ml", "1000.0000"), ("1", "us_fl_oz", "ml", "29.5735"),
    ("1", "us_gallon", "ml", "3785.4118"), ("128", "us_fl_oz", "us_gallon", "1.0000"),
    ("7", "piece", "count", "7.0000"), ("7", "each", "piece", "7.0000"),
    ("1.23445", "g", "g", "1.2345"), ("0.00005", "g", "g", "0.0001"),
    ("99999999.9999", "g", "g", "99999999.9999"),
])
def test_exact_definitions_and_explicit_four_place_rounding(qty, entered, base, expected):
    result = conversion(quantity=qty, entered_unit=entered, base_unit=base)
    assert str(result.normalized_quantity) == expected
    assert result.entered_quantity == Decimal(qty)
    assert result.precision_policy == PRECISION_POLICY
    assert NormalizedQuantity.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize("entered,base", [(a,b) for a,b in product(["g","ml","count"],repeat=2) if a!=b])
def test_cross_dimension_conversion_never_guesses_density_or_piece_weight(entered, base):
    with pytest.raises(ContractViolation, match="invalid_quantity_conversion"):
        conversion(entered_unit=entered, base_unit=base)


@pytest.mark.parametrize("qty", [True, False, 1.0, 0.0001, "1e2", "01", "+1", " 1", "1 ", "NaN", "Infinity", "-1", "0", None,
                                 Decimal("NaN"), Decimal("Infinity"), Decimal("-1"), Decimal("0"), Decimal("1e-13"), "1.0000000000001", "100000000"])
def test_quantity_parser_rejects_lossy_or_unbounded_input(qty):
    with pytest.raises(ContractViolation, match="invalid_quantity_conversion"):
        conversion(quantity=qty)


@pytest.mark.parametrize("qty", ["0.000001", "0.000049"])
def test_positive_value_rounding_to_zero_is_refused(qty):
    with pytest.raises(ContractViolation, match="quantity_rounds_to_zero"):
        conversion(quantity=qty)


def test_converted_value_overflow_is_refused():
    with pytest.raises(ContractViolation, match="quantity_overflow"):
        conversion(quantity="99999999", entered_unit="kg")


def test_decimal_context_and_traps_cannot_change_result():
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        context.traps[Rounded] = True
        result = conversion(quantity="1", entered_unit="lb")
        assert str(result.normalized_quantity) == "453.5924"
        assert str(conversion(quantity="1", entered_unit="g", base_unit="lb").normalized_quantity) == "0.0022"


def test_package_chicken_keeps_original_entry_and_version():
    original = package()
    result = conversion(quantity="3", entered_unit="box", base_unit="lb", package_conversion=original)
    assert result.normalized_quantity == Decimal("30.0000")
    assert result.entered_quantity == Decimal("3")
    assert result.entered_unit == "box"
    assert result.package_conversion.version == 1
    assert result.factor_numerator == "10" and result.factor_denominator == "1"
    later = package(version=2, content_quantity="12")
    assert conversion(quantity="3", entered_unit="box", base_unit="lb", package_conversion=later).normalized_quantity == Decimal("36")
    assert normalize_quantity(ConversionRequest(restaurant_id=1, ingredient_id=2, quantity="3", entered_unit="box", base_unit="lb", package_conversion=original)) == result


def test_case_coke_requires_explicit_count_factor():
    approved = package(conversion_id="coke-case", package_unit="case", content_quantity="24", content_unit="count")
    result = conversion(quantity="4", entered_unit="case", base_unit="count", package_conversion=approved)
    assert str(result.normalized_quantity) == "96.0000"


@pytest.mark.parametrize("changes", [dict(restaurant_id=9),dict(ingredient_id=9),dict(package_unit="case"),dict(content_unit="ml")])
def test_package_conversion_scope_and_dimension_must_match(changes):
    with pytest.raises(ContractViolation, match="invalid_quantity_conversion"):
        conversion(entered_unit="box", base_unit="lb", package_conversion=package(**changes))


@pytest.mark.parametrize("entered,base", [("box","g"),("case","count"),("bottle","ml"),("g","box")])
def test_packages_never_have_implicit_factors(entered,base):
    with pytest.raises(ContractViolation):conversion(entered_unit=entered,base_unit=base)


@pytest.mark.parametrize("changes", [dict(package_unit="g"),dict(content_unit="box"),dict(content_quantity="0"),dict(version=True),dict(version=0),dict(restaurant_id=True),dict(approved_by_user_id="3"),dict(approved_at=123)])
def test_package_approval_contract_validates_fields(changes):
    with pytest.raises(ValidationError):package(**changes)


def test_no_unused_package_evidence_can_sneak_into_fixed_conversion():
    with pytest.raises(ContractViolation):conversion(package_conversion=package())


def test_forged_copied_and_nested_models_are_revalidated():
    forged = ConversionRequest.model_construct(restaurant_id=1, ingredient_id=2, quantity=Decimal("1"), entered_unit="g",base_unit="ml",package_conversion=None)
    with pytest.raises(ContractViolation):normalize_quantity(forged)
    bad = package().model_copy(update={"restaurant_id":2})
    with pytest.raises(ContractViolation):conversion(entered_unit="box",base_unit="lb",package_conversion=bad)
    forged_result=conversion().model_copy(update={"normalized_quantity":Decimal("500.0000")})
    with pytest.raises(ValidationError):WasteEntryContract(**waste(conversion=forged_result))


@pytest.mark.parametrize("field,value", [("normalized_quantity","2.0000"),("factor_numerator","2"),("factor_denominator","2"),("precision_policy","unknown"),("base_unit","ml")])
def test_normalization_evidence_cannot_be_changed(field,value):
    wire=conversion().model_dump(mode="json");wire[field]=value
    with pytest.raises(ValidationError):NormalizedQuantity.model_validate(wire)


def test_outside_fields_never_enter_serialized_conversion():
    with pytest.raises(ContractViolation) as caught:
        conversion(card_number="SENSITIVE-MARKER")
    assert "SENSITIVE-MARKER" not in str(caught.value)
    assert "card_number" not in conversion().model_dump_json()


@pytest.mark.parametrize("kind,active,eligible", [("food",True,True),("beverage",True,True),("supply",True,False),("food",False,False)])
def test_category_recipe_eligibility(kind,active,eligible):
    assert category(kind=kind,is_active=active).recipe_eligible is eligible


def test_custom_category_and_archive_preserve_identity():
    custom=category(is_default=False,default_key=None,name="South Asian Spices")
    archived=custom.model_copy(update={"is_active":False})
    assert archived.category_id==custom.category_id and archived.restaurant_id==custom.restaurant_id
    assert archived.recipe_eligible is False


@pytest.mark.parametrize("changes", [dict(is_default=False),dict(default_key=None),dict(name=" "),dict(sort_order=True),dict(sort_order=-1),dict(restaurant_id=0),dict(extra="ignored")])
def test_category_contract_is_strict(changes):
    with pytest.raises(ValidationError):category(**changes)


@pytest.mark.parametrize("role,action",list(product(["owner","manager"],["create","rename","reorder","archive"])))
def test_category_permissions(role,action):
    authorize_category_action(restaurant_id=1,actor_restaurant_id=1,role=role,active=True,action=action)


@pytest.mark.parametrize("changes",[dict(restaurant_id=2),dict(actor_restaurant_id=True),dict(role="staff"),dict(role=[]),dict(active=False),dict(active=1),dict(action="delete"),dict(action=[])])
def test_category_denies_foreign_inactive_staff_and_destructive_actions(changes):
    args=dict(restaurant_id=1,actor_restaurant_id=1,role="manager",active=True,action="archive");args.update(changes)
    with pytest.raises(ContractViolation,match="category_access_denied"):authorize_category_action(**args)


@pytest.mark.parametrize("reason",list(WasteReason))
def test_waste_keeps_reason_time_actor_request_and_conversion(reason):
    entry=validate_waste_entry(waste(reason=reason),now=NOW)
    assert entry.request_id==KEY and entry.actor_user_id==3 and entry.occurred_at==NOW
    assert entry.conversion.normalized_quantity==Decimal("1.0000")
    assert WasteEntryContract.model_validate_json(entry.model_dump_json())==entry


@pytest.mark.parametrize("changes",[dict(restaurant_id=2),dict(ingredient_id=3),dict(actor_user_id=True),dict(occurred_at=123),dict(occurred_at=datetime(2026,1,1)),dict(reason="theft"),dict(note="x"*501),dict(request_id=True)])
def test_waste_fields_are_strict(changes):
    with pytest.raises(ContractViolation):validate_waste_entry(waste(**changes),now=NOW)


def test_future_waste_and_future_approval_are_refused():
    with pytest.raises(ContractViolation,match="waste_time_in_future"):
        validate_waste_entry(waste(occurred_at=NOW+timedelta(seconds=1)),now=NOW)
    future=package(approved_at=NOW+timedelta(seconds=1))
    converted=conversion(quantity="1",entered_unit="box",base_unit="lb",package_conversion=future)
    with pytest.raises(ContractViolation,match="conversion_approval_in_future"):
        validate_waste_entry(waste(conversion=converted),now=NOW)


def test_historical_waste_can_use_current_explicitly_approved_conversion():
    converted=conversion(quantity="1",entered_unit="box",base_unit="lb",package_conversion=package())
    entry=validate_waste_entry(waste(occurred_at=NOW-timedelta(days=1),conversion=converted),now=NOW)
    assert entry.occurred_at<entry.conversion.package_conversion.approved_at


def test_waste_forgery_and_unknown_fields_are_refused():
    forged=WasteEntryContract.model_construct(**waste(restaurant_id=2))
    with pytest.raises(ContractViolation):validate_waste_entry(forged,now=NOW)
    with pytest.raises(ContractViolation):validate_waste_entry(waste(raw_provider_payload={}),now=NOW)


def test_evidence_and_contracts_are_frozen():
    for value,field,new in [(package(),"version",2),(conversion(),"ingredient_id",8),(category(),"name","New"),(WasteEntryContract(**waste()),"reason","expired")]:
        with pytest.raises(ValidationError):setattr(value,field,new)


@pytest.mark.parametrize("request_id", ["98469478edbc42849f0145717c11bcc1", "{98469478-edbc-4284-9f01-45717c11bcc1}", "not-a-uuid"])
def test_waste_command_reference_requires_canonical_uuid(request_id):
    with pytest.raises(ContractViolation):
        validate_waste_entry(waste(request_id=request_id), now=NOW)


def test_waste_json_and_explicit_utc_normalization():
    entry = validate_waste_entry(waste(occurred_at="2026-12-08T13:00:00+01:00"), now=NOW)
    assert entry.occurred_at == NOW
    assert entry.occurred_at.utcoffset() == timedelta(0)
