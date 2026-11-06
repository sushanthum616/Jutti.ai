"""Identity create and activation representations; no runtime or persistence work.

Validation proves no identity verification, administrative authority, approval
proof, database persistence, freshness, successful replay or authorization grant.
"""

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, StrictStr,
    field_validator, model_validator,
)

from app.schemas.ingredient import IngredientIdentifier


IdentityState = Literal["active", "disabled"]
Issuer = Annotated[StrictStr, Field(min_length=1, max_length=512)]
Subject = Annotated[StrictStr, Field(min_length=1, max_length=128)]
AuditReference = Annotated[StrictStr, Field(min_length=1, max_length=255)]
AuditReason = Annotated[StrictStr, Field(min_length=1, max_length=500)]


class _IdentityModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    @field_validator("issuer", "subject", check_fields=False)
    @classmethod
    def require_exact_identity(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Text must not contain PostgreSQL-incompatible null characters")
        if any(character.isspace() for character in value):
            raise ValueError("Identity values must not contain whitespace")
        return value

    @field_validator("operator_ref", "approval_ref", "reason", check_fields=False)
    @classmethod
    def require_nonblank_audit_text(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Text must not contain PostgreSQL-incompatible null characters")
        if not value.strip():
            raise ValueError("Audit text must not be blank")
        return value

    @field_validator("command_ref", check_fields=False, mode="before")
    @classmethod
    def require_explicit_uuid(cls, value: object) -> UUID:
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
        raise ValueError("Use a UUID object or a hyphenated UUID string")

    @field_validator("occurred_at", "created_at", "updated_at", check_fields=False, mode="before")
    @classmethod
    def require_explicit_timestamp(cls, value: object) -> object:
        if not isinstance(value, (datetime, str)):
            raise ValueError("Use a timezone-aware datetime or ISO timestamp")
        if isinstance(value, str) and "T" not in value and "t" not in value:
            raise ValueError("Use a timezone-aware ISO timestamp")
        return value

    @field_validator("occurred_at", "created_at", "updated_at", check_fields=False)
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)


class UserIdentityCreateRequest(_IdentityModel):
    """Create input representation; actor comes from independently verified admin context.

    An approval reference is audit text, not proof of approval or authority.
    Validation does not verify the supplied external identity.
    """

    command_ref: UUID
    user_id: IngredientIdentifier
    issuer: Issuer
    subject: Subject
    approval_ref: AuditReference
    reason: AuditReason


class UserIdentityCreateReceipt(_IdentityModel):
    """Historical create evidence representation, not proof of persistence or replay."""

    event_id: IngredientIdentifier
    link_id: IngredientIdentifier
    user_id: IngredientIdentifier
    issuer: Issuer
    subject: Subject
    command_ref: UUID
    action: Literal["create"]
    outcome: Literal["applied", "no_change"]
    expected_version: None
    previous_version: IngredientIdentifier | None
    previous_state: IdentityState | None
    resulting_version: IngredientIdentifier
    resulting_state: IdentityState
    previous_user_is_active: StrictBool
    resulting_user_is_active: StrictBool
    operator_ref: AuditReference
    approval_ref: AuditReference
    reason: AuditReason
    occurred_at: AwareDatetime

    @model_validator(mode="after")
    def require_create_shape(self) -> "UserIdentityCreateReceipt":
        if self.previous_user_is_active != self.resulting_user_is_active:
            raise ValueError("Create must preserve User activity")
        if self.outcome == "applied":
            if (self.previous_version is not None or self.previous_state is not None
                    or self.resulting_version != 1 or self.resulting_state != "disabled"):
                raise ValueError("Applied create requires no prior link and disabled version 1")
        elif (self.previous_version is None or self.previous_state is None
                or self.resulting_version != self.previous_version
                or self.resulting_state != self.previous_state):
            raise ValueError("No-change create requires an unchanged existing link")
        return self


class UserIdentitySnapshot(_IdentityModel):
    """Current state representation; validation cannot prove freshness or grant access."""

    link_id: IngredientIdentifier
    user_id: IngredientIdentifier
    issuer: Issuer
    subject: Subject
    state: IdentityState
    lifecycle_version: IngredientIdentifier
    user_is_active: StrictBool
    created_at: AwareDatetime
    updated_at: AwareDatetime


class UserIdentityCreateResult(_IdentityModel):
    """Historical receipt plus current snapshot; no successful-replay or access proof.

    Later lifecycle decisions may change the current state. User activity can
    change independently of the link version. Timestamps imply no ordering check.
    """

    receipt: UserIdentityCreateReceipt
    current: UserIdentitySnapshot

    @model_validator(mode="after")
    def require_matching_target_and_version(self) -> "UserIdentityCreateResult":
        for field in ("link_id", "user_id", "issuer", "subject"):
            if getattr(self.receipt, field) != getattr(self.current, field):
                raise ValueError("Receipt and current snapshot must describe the same target")
        if self.current.lifecycle_version < self.receipt.resulting_version:
            raise ValueError("Current version must not precede the receipt result")
        if (self.current.lifecycle_version == self.receipt.resulting_version
                and self.current.state != self.receipt.resulting_state):
            raise ValueError("Equal versions require equal link states")
        return self


class UserIdentityActivateRequest(UserIdentityCreateRequest):
    """Activation audit input; validation proves no approval or authority."""

    link_id: IngredientIdentifier
    expected_version: IngredientIdentifier


class UserIdentityActivateReceipt(_IdentityModel):
    """Historical activation evidence; it never establishes current access."""

    event_id: IngredientIdentifier
    link_id: IngredientIdentifier
    user_id: IngredientIdentifier
    issuer: Issuer
    subject: Subject
    command_ref: UUID
    action: Literal["activate"]
    outcome: Literal["applied", "no_change"]
    expected_version: IngredientIdentifier
    previous_version: IngredientIdentifier
    previous_state: IdentityState
    resulting_version: IngredientIdentifier
    resulting_state: Literal["active"]
    previous_user_is_active: StrictBool
    resulting_user_is_active: StrictBool
    operator_ref: AuditReference
    approval_ref: AuditReference
    reason: AuditReason
    occurred_at: AwareDatetime

    @model_validator(mode="after")
    def require_activate_shape(self) -> "UserIdentityActivateReceipt":
        if not self.previous_user_is_active or not self.resulting_user_is_active:
            raise ValueError("Activation requires an active User")
        if self.expected_version != self.previous_version:
            raise ValueError("Activation requires the expected previous version")
        if self.outcome == "applied":
            if (self.previous_state != "disabled"
                    or self.resulting_version != self.previous_version + 1):
                raise ValueError("Applied activation requires disabled to active and next version")
        elif (self.previous_state != "active"
                or self.resulting_version != self.previous_version):
            raise ValueError("No-change activation requires unchanged active link")
        return self


class UserIdentityActivateResult(_IdentityModel):
    """Historical activation receipt and current snapshot, never a current grant.

    A later disable or independent User activity change may already have occurred.
    Validation cannot establish snapshot freshness or successful replay.
    """

    receipt: UserIdentityActivateReceipt
    current: UserIdentitySnapshot

    @model_validator(mode="after")
    def require_matching_target_and_version(self) -> "UserIdentityActivateResult":
        for field in ("link_id", "user_id", "issuer", "subject"):
            if getattr(self.receipt, field) != getattr(self.current, field):
                raise ValueError("Receipt and current snapshot must describe the same target")
        if self.current.lifecycle_version < self.receipt.resulting_version:
            raise ValueError("Current version must not precede the receipt result")
        if (self.current.lifecycle_version == self.receipt.resulting_version
                and self.current.state != self.receipt.resulting_state):
            raise ValueError("Equal versions require equal link states")
        return self
