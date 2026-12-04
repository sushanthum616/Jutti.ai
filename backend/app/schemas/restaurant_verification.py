"""Verification representations; claims and evidence references confer no access."""
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator, model_validator

VerificationState = Literal["pending_review", "verified_pending_provisioning", "rejected"]
VerificationDecision = Literal["verified_pending_provisioning", "rejected"]
Issuer = Annotated[StrictStr, Field(min_length=1, max_length=512)]
Subject = Annotated[StrictStr, Field(min_length=1, max_length=128)]
Fingerprint = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
Reference = Annotated[StrictStr, Field(min_length=1, max_length=255)]
Reason = Annotated[StrictStr, Field(min_length=1, max_length=500)]
Version = Annotated[StrictInt, Field(ge=1, le=2)]
PositiveIdentifier = Annotated[StrictInt, Field(gt=0)]


class _VerificationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    @field_validator("command_ref", "request_id", "id", check_fields=False, mode="before")
    @classmethod
    def explicit_uuid(cls, value: object) -> UUID:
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

    @field_validator("issuer", "subject", check_fields=False)
    @classmethod
    def exact_identity(cls, value: str) -> str:
        if "\x00" in value or any(c.isspace() for c in value):
            raise ValueError("Identity must not contain whitespace or null characters")
        return value

    @field_validator("restaurant_name", "restaurant_address", "contact_name", "contact_email",
                     "relationship", "reviewer_ref", "business_evidence_ref",
                     "authority_evidence_ref", "reason", check_fields=False)
    @classmethod
    def nonblank_text(cls, value: str) -> str:
        if "\x00" in value or not value.strip():
            raise ValueError("Text must be nonblank and contain no null characters")
        return value

    @field_validator("submitted_at", "reviewed_at", "occurred_at", check_fields=False, mode="before")
    @classmethod
    def explicit_timestamp(cls, value: object) -> object:
        if value is None:
            return value
        if not isinstance(value, (datetime, str)):
            raise ValueError("Use an aware datetime or ISO timestamp")
        if isinstance(value, str) and "T" not in value and "t" not in value:
            raise ValueError("Use an aware ISO timestamp")
        return value

    @field_validator("submitted_at", "reviewed_at", "occurred_at", check_fields=False)
    @classmethod
    def utc_timestamp(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value is not None else None


class _Claims(_VerificationModel):
    restaurant_name: Annotated[StrictStr, Field(min_length=1, max_length=150)]
    restaurant_address: Annotated[StrictStr, Field(min_length=1, max_length=500)]
    contact_name: Annotated[StrictStr, Field(min_length=1, max_length=150)]
    contact_email: Annotated[StrictStr, Field(min_length=1, max_length=254)]
    relationship: Annotated[StrictStr, Field(min_length=1, max_length=300)]

    @field_validator("contact_email")
    @classmethod
    def email_syntax(cls, value: str) -> str:
        import re
        if not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", value):
            raise ValueError("Use a basic email address; syntax does not verify ownership")
        return value


class VerificationSubmit(_Claims):
    command_ref: UUID


class VerificationStatus(_VerificationModel):
    request_id: UUID
    restaurant_name: Annotated[StrictStr, Field(min_length=1, max_length=150)]
    restaurant_address: Annotated[StrictStr, Field(min_length=1, max_length=500)]
    state: VerificationState
    version: Version
    submitted_at: AwareDatetime
    reviewed_at: AwareDatetime | None

    @model_validator(mode="after")
    def state_shape(self):
        pending = self.state == "pending_review"
        if self.version != (1 if pending else 2) or (self.reviewed_at is None) != pending:
            raise ValueError("Pending requires version 1 and no review; terminal requires version 2 and a review")
        return self


class VerificationSubmissionReceipt(_VerificationModel):
    request_id: UUID
    command_ref: UUID
    submitted_at: AwareDatetime
    status_at_submission: Literal["pending_review"] = "pending_review"


class VerificationReviewRequest(_VerificationModel):
    command_ref: UUID
    request_id: UUID
    expected_version: Annotated[StrictInt, Field(ge=1, le=1)]
    decision: VerificationDecision
    business_evidence_ref: Reference
    authority_evidence_ref: Reference
    reason: Reason


class VerificationReviewReceipt(VerificationReviewRequest):
    review_id: PositiveIdentifier
    issuer: Issuer
    subject: Subject
    submission_fingerprint: Fingerprint
    resulting_version: Annotated[StrictInt, Field(ge=2, le=2)]
    reviewer_ref: Reference
    occurred_at: AwareDatetime


class VerificationSubmissionSnapshot(_Claims):
    id: UUID
    command_ref: UUID
    issuer: Issuer
    subject: Subject
    submission_fingerprint: Fingerprint
    state: VerificationState
    version: Version
    submitted_at: AwareDatetime
    reviewed_at: AwareDatetime | None

    @model_validator(mode="after")
    def state_shape(self):
        pending = self.state == "pending_review"
        if self.version != (1 if pending else 2) or (self.reviewed_at is None) != pending:
            raise ValueError("Inconsistent verification state, version, or review timestamp")
        return self
