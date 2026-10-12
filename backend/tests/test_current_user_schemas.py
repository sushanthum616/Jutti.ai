"""Strict context representations, without any database connection."""
import pytest
from pydantic import ValidationError

from app.schemas.current_user import CurrentUserRead


def context():
    return {"user": {"id": 1, "name": "  Alice  ", "role": "manager"},
            "restaurant": {"id": 2, "name": "  Cafe  ", "currency": "USD", "timezone": "UTC"}}


@pytest.mark.parametrize("role", ["owner", "manager", "staff"])
def test_exact_shape_and_preserved_names(role):
    data = context()
    data["user"]["role"] = role
    assert CurrentUserRead.model_validate(data).model_dump() == data


@pytest.mark.parametrize("target", ["root", "user", "restaurant"])
def test_nested_immutable(target):
    result = CurrentUserRead.model_validate(context())
    with pytest.raises(ValidationError):
        if target == "root":
            result.user = result.user
        else:
            getattr(result, target).name = "changed"


@pytest.mark.parametrize("section,field,value", [
    ("user", "id", 0), ("user", "id", 2147483648), ("user", "id", True),
    ("user", "id", "1"), ("restaurant", "id", -1), ("restaurant", "id", 1.0),
    ("user", "name", ""), ("user", "name", "  "), ("user", "name", 1),
    ("user", "name", "x" * 151), ("restaurant", "name", "\x00"),
    ("restaurant", "name", "x" * 151), ("restaurant", "name", None),
    ("user", "role", "Manager"), ("user", "role", "staff "), ("user", "role", 1),
    ("restaurant", "currency", "usd"), ("restaurant", "currency", " USD"),
    ("restaurant", "currency", "UŠD"), ("restaurant", "currency", None),
    ("restaurant", "timezone", "Unknown/Synthetic"), ("restaurant", "timezone", " UTC"),
    ("restaurant", "timezone", "x" * 65), ("restaurant", "timezone", 1),
])
def test_invalid_fields(section, field, value):
    data = context()
    data[section][field] = value
    with pytest.raises(ValidationError):
        CurrentUserRead.model_validate(data)


@pytest.mark.parametrize("section", [None, "user", "restaurant"])
def test_extra_fields_rejected(section):
    data = context()
    (data if section is None else data[section])["secret"] = "synthetic"
    with pytest.raises(ValidationError):
        CurrentUserRead.model_validate(data)


def test_exact_upper_bounds():
    data = context()
    for section in ("user", "restaurant"):
        data[section].update(id=2147483647, name="x" * 150)
    assert CurrentUserRead.model_validate(data).model_dump() == data


def test_constructed_invalid_nested_instance_is_revalidated():
    result = CurrentUserRead.model_validate(context())
    object.__setattr__(result.user, "id", False)
    with pytest.raises(ValidationError):
        CurrentUserRead.model_validate(result)


def test_public_schema_exports():
    from app.schemas import CurrentUserRead as exported_read
    from app.schemas import CurrentUserRestaurant, CurrentUserUser
    result = exported_read.model_validate(context())
    assert isinstance(result.user, CurrentUserUser)
    assert isinstance(result.restaurant, CurrentUserRestaurant)
