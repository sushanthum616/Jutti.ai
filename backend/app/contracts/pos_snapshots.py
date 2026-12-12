"""Strict reference observations without invented provider revision evidence.

These values are collection-time reference content, not independently revisioned
POS facts. They grant no capability, access, freshness or business-effect authority.
"""
from hashlib import sha256
import json
from typing import Annotated

from pydantic import Field, field_validator, model_validator

from app.contracts.common import ContractModel, ContractViolation, Label
from app.contracts.pos import Money, ObjectKind, RestaurantLocation, SourceIdentity


class LocationObservation(ContractModel):
    """Allowlisted values observed for one deliberately selected source location."""

    identity: SourceIdentity
    name: Label
    timezone: Annotated[str, Field(min_length=1, max_length=64)]
    currency: str

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        return RestaurantLocation.valid_timezone(value)

    @field_validator("currency", mode="before")
    @classmethod
    def valid_currency(cls, value):
        return Money.supported_currency(value)

    @model_validator(mode="after")
    def coherent_location_identity(self):
        if (self.identity.object_kind != ObjectKind.LOCATION
                or self.identity.external_object_id != self.identity.external_location_id):
            raise ValueError("Location observation identity mismatch")
        return self


def parse_location_observation(payload) -> LocationObservation:
    """Revalidate allowlisted content; never retain rejected values or context."""
    result = None
    try:
        if isinstance(payload, ContractModel):
            if set(vars(payload)) - set(LocationObservation.model_fields) or payload.__pydantic_extra__:
                raise ValueError("Unexpected observation fields")
            payload = dict(vars(payload))
        if isinstance(payload, dict) and isinstance(payload.get("identity"), ContractModel):
            identity = payload["identity"]
            if set(vars(identity)) - set(SourceIdentity.model_fields) or identity.__pydantic_extra__:
                raise ValueError("Unexpected identity fields")
            payload = dict(payload, identity=dict(vars(identity)))
        result = LocationObservation.model_validate(payload)
    except (ValueError, TypeError, AttributeError, OverflowError, KeyError):
        pass
    if result is None:
        raise ContractViolation("location_observation_rejected")
    return result


def location_observation_fingerprint(payload) -> str:
    """Content identity only, including source scope; never source revision order."""
    value = parse_location_observation(payload)
    content = json.dumps(
        value.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return sha256(content.encode("utf-8")).hexdigest()
