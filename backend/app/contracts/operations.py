"""Pure Phase A state contracts; no authentication, persistence or side effects.

Evidence supplied here must come from future trusted, locked server reads. These
functions do not prove that a caller acquired a lock, queried a provider, or
committed an outbox row. Never expose evidence objects as browser authority.
"""
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import Field, StrictBool, StrictInt, TypeAdapter, ValidationError, model_validator

from app.contracts.common import (
    ContractModel, ContractViolation, Label, OpaqueId, ResourceId, RestaurantId, UtcTime,
)

Version = Annotated[StrictInt, Field(gt=0, le=9223372036854775807)]
MinorAmount = Annotated[StrictInt, Field(ge=0, le=9223372036854775807)]


def _checked(kind, value):
    try:
        return TypeAdapter(kind).validate_python(value)
    except (ValidationError, ValueError, TypeError):
        raise ContractViolation("invalid_contract") from None


class GrantSnapshot(ContractModel):
    restaurant_id: RestaurantId
    user_id: ResourceId
    identity_link_id: ResourceId
    identity_link_version: Version
    role: Literal["owner", "manager", "staff"]
    user_is_active: StrictBool
    link_state: Literal["active", "disabled"]


def authorize_write(expected: GrantSnapshot, locked: GrantSnapshot, restaurant_id: int) -> None:
    """Compare fresh locked grant facts with the authenticated request context.

    A successful comparison does NOT authenticate these arguments or obtain locks.
    Future command transactions must load and hold the link/User facts themselves.
    """
    expected = _checked(GrantSnapshot, expected)
    locked = _checked(GrantSnapshot, locked)
    restaurant_id = _checked(RestaurantId, restaurant_id)
    identity = ("restaurant_id", "user_id", "identity_link_id", "identity_link_version")
    if (any(getattr(expected, k) != getattr(locked, k) for k in identity)
            or locked.restaurant_id != restaurant_id or not locked.user_is_active
            or locked.link_state != "active" or locked.role not in {"owner", "manager"}):
        raise ContractViolation("write_access_denied")


class InventoryEffect(StrEnum):
    PENDING_SETUP = "PENDING_SETUP"
    APPLIED = "APPLIED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class InventoryApplication(ContractModel):
    restaurant_id: RestaurantId
    order_id: ResourceId
    version: Version
    state: InventoryEffect
    inventory_operation_id: ResourceId | None = None
    reason_code: OpaqueId | None = None

    @model_validator(mode="after")
    def evidence_matches_state(self):
        if (self.state == InventoryEffect.APPLIED) != (self.inventory_operation_id is not None):
            raise ValueError("Applied inventory needs its operation reference")
        if self.state != InventoryEffect.APPLIED and self.reason_code is None:
            raise ValueError("Unapplied inventory needs an explicit reason")
        return self


def transition_inventory_effect(current: InventoryApplication, target: InventoryEffect,
                                expected_version: int, *, operation_id=None, reason_code=None):
    current = _checked(InventoryApplication, current)
    target = _checked(InventoryEffect, target)
    expected_version = _checked(Version, expected_version)
    if current.version != expected_version:
        raise ContractViolation("stale_inventory_application")
    if target == current.state and operation_id == current.inventory_operation_id and reason_code == current.reason_code:
        return current
    allowed = {
        InventoryEffect.PENDING_SETUP: {InventoryEffect.APPLIED, InventoryEffect.NEEDS_REVIEW, InventoryEffect.NOT_APPLICABLE},
        InventoryEffect.NEEDS_REVIEW: {InventoryEffect.PENDING_SETUP, InventoryEffect.APPLIED, InventoryEffect.NOT_APPLICABLE},
        InventoryEffect.APPLIED: set(), InventoryEffect.NOT_APPLICABLE: set(),
    }
    if target not in allowed[current.state]:
        raise ContractViolation("invalid_inventory_transition")
    return _checked(InventoryApplication, dict(current.model_dump(), state=target,
                    version=current.version + 1, inventory_operation_id=operation_id, reason_code=reason_code))


class ConnectionState(StrEnum):
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    SYNCING = "SYNCING"
    SYNC_FAILED = "SYNC_FAILED"
    RECONNECT_REQUIRED = "RECONNECT_REQUIRED"


class ConnectionSnapshot(ContractModel):
    restaurant_id: RestaurantId
    connection_id: ResourceId
    generation: Version
    state_version: Version = 1
    state: ConnectionState


def transition_connection(current: ConnectionSnapshot, target: ConnectionState, expected_generation: int,
                          *, expected_state_version: int):
    current = _checked(ConnectionSnapshot, current)
    target = _checked(ConnectionState, target)
    expected_generation = _checked(Version, expected_generation)
    if current.generation != expected_generation:
        raise ContractViolation("stale_connection_generation")
    expected_state_version = _checked(Version, expected_state_version)
    if current.state_version != expected_state_version:
        raise ContractViolation("stale_connection_state_version")
    if current.state == target:
        return current
    allowed = {
        ConnectionState.DISCONNECTED: {ConnectionState.CONNECTING},
        ConnectionState.CONNECTING: {ConnectionState.CONNECTED, ConnectionState.DISCONNECTED, ConnectionState.RECONNECT_REQUIRED},
        ConnectionState.CONNECTED: {ConnectionState.SYNCING, ConnectionState.DISCONNECTED, ConnectionState.RECONNECT_REQUIRED},
        ConnectionState.SYNCING: {ConnectionState.CONNECTED, ConnectionState.SYNC_FAILED, ConnectionState.DISCONNECTED, ConnectionState.RECONNECT_REQUIRED},
        ConnectionState.SYNC_FAILED: {ConnectionState.SYNCING, ConnectionState.RECONNECT_REQUIRED, ConnectionState.DISCONNECTED},
        ConnectionState.RECONNECT_REQUIRED: {ConnectionState.CONNECTING, ConnectionState.DISCONNECTED},
    }
    if target not in allowed[current.state]:
        raise ContractViolation("invalid_connection_transition")
    # Disconnect, revoked access, and a new authorization invalidate old work.
    increment = target in {ConnectionState.DISCONNECTED, ConnectionState.RECONNECT_REQUIRED, ConnectionState.CONNECTING}
    return _checked(ConnectionSnapshot, dict(current.model_dump(), state=target,
                    generation=current.generation + int(increment), state_version=current.state_version + 1))


class ReconciliationState(StrEnum):
    PENDING = "PENDING"
    MATCHED = "MATCHED"
    MISSING = "MISSING"
    MANUALLY_RECORDED = "MANUALLY_RECORDED"
    COMPLIMENTARY = "COMPLIMENTARY"
    VOIDED = "VOIDED"
    REVIEWED = "REVIEWED"


class CoverageEvidence(ContractModel):
    restaurant_id: RestaurantId
    connection_id: ResourceId
    connection_generation: Version
    start_at: UtcTime
    covered_through: UtcTime
    last_success_at: UtcTime
    complete: StrictBool
    healthy: StrictBool

    @model_validator(mode="after")
    def ordered(self):
        if self.start_at > self.covered_through or self.covered_through > self.last_success_at:
            raise ValueError("Coverage must be ordered")
        return self


class PaymentAllocation(ContractModel):
    restaurant_id: RestaurantId
    connection_id: ResourceId
    transaction_id: OpaqueId
    order_id: ResourceId
    currency: Annotated[str, Field(strict=True, pattern=r"^[A-Z]{3}$")]
    amount_minor: MinorAmount
    confirmed: StrictBool
    basis: Literal["EXACT_SOURCE_REFERENCE", "REVIEWED_LINK"]


class ReconciliationRecord(ContractModel):
    restaurant_id: RestaurantId
    order_id: ResourceId
    version: Version
    state: ReconciliationState
    amount_due_minor: MinorAmount
    currency: Annotated[str, Field(strict=True, pattern=r"^[A-Z]{3}$")]


class ReconciliationEvidence(ContractModel):
    restaurant_id: RestaurantId
    order_id: ResourceId
    connection_id: ResourceId
    connection_generation: Version
    completed_activity_reference: OpaqueId | None
    completed_at: UtcTime | None
    grace_seconds: Annotated[StrictInt, Field(ge=0, le=604800)]
    max_sync_age_seconds: Annotated[StrictInt, Field(gt=0, le=86400)]
    coverage: CoverageEvidence | None
    allocations: tuple[PaymentAllocation, ...] = Field(default=(), max_length=100)

    @model_validator(mode="after")
    def activity_pair(self):
        if (self.completed_activity_reference is None) != (self.completed_at is None):
            raise ValueError("Activity identity and occurrence time are a pair")
        return self


def _matching(record, evidence):
    if (record.restaurant_id, record.order_id) != (evidence.restaurant_id, evidence.order_id):
        raise ContractViolation("reconciliation_scope_mismatch")
    identities = set()
    total = 0
    for allocation in evidence.allocations:
        if (allocation.restaurant_id != record.restaurant_id or allocation.order_id != record.order_id
                or allocation.connection_id != evidence.connection_id or allocation.currency != record.currency):
            raise ContractViolation("allocation_scope_mismatch")
        identity = (allocation.connection_id, allocation.transaction_id)
        if identity in identities:
            raise ContractViolation("duplicate_payment_allocation")
        identities.add(identity)
        if allocation.confirmed:
            total += allocation.amount_minor
    return (bool(evidence.allocations) and all(a.confirmed for a in evidence.allocations)
            and total == record.amount_due_minor)


def reconcile_automatically(current: ReconciliationRecord, evidence: ReconciliationEvidence,
                            expected_version: int, *, now: datetime):
    current = _checked(ReconciliationRecord, current)
    evidence = _checked(ReconciliationEvidence, evidence)
    now = _checked(UtcTime, now)
    if current.version != _checked(Version, expected_version):
        raise ContractViolation("stale_reconciliation")
    matched = _matching(current, evidence)
    # Financial resolutions are never overwritten by a poll. A late match needs review.
    if current.state not in {ReconciliationState.PENDING, ReconciliationState.MISSING}:
        return current
    if evidence.completed_at is not None and evidence.completed_at > now:
        raise ContractViolation("future_completed_activity")
    coverage = evidence.coverage
    ready = False
    try:
        grace_end = (evidence.completed_at + timedelta(seconds=evidence.grace_seconds)
                     if evidence.completed_at is not None else None)
    except OverflowError:
        raise ContractViolation("invalid_grace_period_end") from None
    if coverage is not None:
        if (coverage.restaurant_id != current.restaurant_id or coverage.connection_id != evidence.connection_id
                or coverage.connection_generation != evidence.connection_generation):
            raise ContractViolation("coverage_scope_mismatch")
        if coverage.last_success_at > now:
            raise ContractViolation("future_coverage")
        ready = (coverage.complete and coverage.healthy
                 and now - coverage.last_success_at <= timedelta(seconds=evidence.max_sync_age_seconds)
                 and evidence.completed_at is not None
                 and coverage.start_at <= evidence.completed_at
                 and coverage.covered_through >= grace_end
                 and now >= grace_end)
    if matched:
        target = ReconciliationState.MATCHED
    elif evidence.allocations:
        # Partial/split/uncertain payments are visible pending review, not an absent sale.
        target = ReconciliationState.PENDING
    elif evidence.completed_activity_reference is not None and ready:
        target = ReconciliationState.MISSING
    else:
        target = ReconciliationState.PENDING
    if target == current.state:
        return current
    return _checked(ReconciliationRecord, dict(current.model_dump(), state=target, version=current.version + 1))


class ResolutionEvidence(ContractModel):
    restaurant_id: RestaurantId
    order_id: ResourceId
    actor_id: ResourceId
    command_id: UUID
    reason_code: OpaqueId
    business_record_reference: OpaqueId
    occurred_at: UtcTime


def resolve_reconciliation(current: ReconciliationRecord, target: ReconciliationState,
                           review: ResolutionEvidence, locked_grant: GrantSnapshot,
                           expected_version: int, *, authenticated_grant: GrantSnapshot,
                           match_evidence: ReconciliationEvidence | None = None):
    current = _checked(ReconciliationRecord, current)
    review = _checked(ResolutionEvidence, review)
    locked_grant = _checked(GrantSnapshot, locked_grant)
    target = _checked(ReconciliationState, target)
    authorize_write(authenticated_grant, locked_grant, current.restaurant_id)
    if review.restaurant_id != current.restaurant_id or review.order_id != current.order_id or review.actor_id != locked_grant.user_id:
        raise ContractViolation("resolution_scope_mismatch")
    if current.version != _checked(Version, expected_version):
        raise ContractViolation("stale_reconciliation")
    if target == current.state:
        raise ContractViolation("resolution_replay_requires_saved_receipt")
    allowed = {ReconciliationState.MANUALLY_RECORDED, ReconciliationState.COMPLIMENTARY,
               ReconciliationState.VOIDED, ReconciliationState.REVIEWED}
    if target == ReconciliationState.MATCHED:
        if current.state not in {ReconciliationState.PENDING, ReconciliationState.MISSING,
                                 ReconciliationState.MANUALLY_RECORDED, ReconciliationState.REVIEWED}:
            raise ContractViolation("invalid_reconciliation_transition")
        if match_evidence is None or not _matching(current, _checked(ReconciliationEvidence, match_evidence)):
            raise ContractViolation("confirmed_match_required")
    elif current.state not in {ReconciliationState.PENDING, ReconciliationState.MISSING} or target not in allowed:
        raise ContractViolation("invalid_reconciliation_transition")
    # This changes classification only: no second revenue entry or stock mutation.
    return _checked(ReconciliationRecord, dict(current.model_dump(), state=target, version=current.version + 1))


class FinancialState(StrEnum):
    ACTIVE = "ACTIVE"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"
    REFUNDED = "REFUNDED"
    VOIDED = "VOIDED"


class FinancialFact(ContractModel):
    restaurant_id: RestaurantId
    connection_id: ResourceId
    source_transaction_id: OpaqueId
    accepted_revision: Version
    currency: Annotated[str, Field(strict=True, pattern=r"^[A-Z]{3}$")]
    original_amount_minor: MinorAmount
    refunded_amount_minor: MinorAmount
    state: FinancialState

    @model_validator(mode="after")
    def totals_match_state(self):
        amount, refunded = self.original_amount_minor, self.refunded_amount_minor
        valid = ((self.state in {FinancialState.ACTIVE, FinancialState.VOIDED} and refunded == 0)
                 or (self.state == FinancialState.PARTIALLY_REFUNDED and 0 < refunded < amount)
                 or (self.state == FinancialState.REFUNDED and 0 < amount == refunded))
        if not valid:
            raise ValueError("Refund totals and state must agree")
        return self


def accept_financial_revision(current: FinancialFact, incoming: FinancialFact):
    current = _checked(FinancialFact, current)
    incoming = _checked(FinancialFact, incoming)
    identity = ("restaurant_id", "connection_id", "source_transaction_id", "currency", "original_amount_minor")
    if any(getattr(current, k) != getattr(incoming, k) for k in identity):
        raise ContractViolation("financial_identity_conflict")
    if incoming.accepted_revision == current.accepted_revision:
        if incoming == current:
            return current
        raise ContractViolation("financial_revision_conflict")
    if incoming.accepted_revision < current.accepted_revision:
        raise ContractViolation("stale_financial_revision")
    if current.state in {FinancialState.REFUNDED, FinancialState.VOIDED} and incoming.state != current.state:
        raise ContractViolation("terminal_financial_state")
    if incoming.state == FinancialState.VOIDED and current.state not in {FinancialState.ACTIVE, FinancialState.VOIDED}:
        raise ContractViolation("invalid_void_transition")
    if incoming.refunded_amount_minor < current.refunded_amount_minor:
        raise ContractViolation("refund_history_regression")
    return incoming


class IncidentState(StrEnum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


Condition = Literal["low_stock", "above_threshold", "unknown_stock", "unconfigured", "inactive"]


class LowStockObservation(ContractModel):
    restaurant_id: RestaurantId
    ingredient_id: ResourceId
    aggregate_version: Version
    condition: Condition


class NotificationIncident(ContractModel):
    restaurant_id: RestaurantId
    ingredient_id: ResourceId
    episode_id: UUID
    state: IncidentState
    last_observation_version: Version
    last_condition: Condition
    resolution_reason: Literal["recovered", "ingredient_inactive", "threshold_removed"] | None = None

    @model_validator(mode="after")
    def valid_resolution(self):
        if self.state == IncidentState.OPEN and self.last_condition not in {"low_stock", "unknown_stock"}:
            raise ValueError("Open low-stock incident must be low or awaiting a stock reading")
        if self.state == IncidentState.RESOLVED and self.last_condition == "low_stock":
            raise ValueError("A low condition needs an open episode")
        if (self.state == IncidentState.RESOLVED) != (self.resolution_reason is not None):
            raise ValueError("Resolved incident needs a condition reason")
        return self

    @property
    def deduplication_key(self):
        return f"{self.restaurant_id}:low_stock:{self.ingredient_id}:{self.episode_id}"


def evaluate_low_stock(current: NotificationIncident | None, observation: LowStockObservation,
                       *, new_episode_id: UUID | None = None):
    observation = _checked(LowStockObservation, observation)
    if current is not None:
        current = _checked(NotificationIncident, current)
        if (current.restaurant_id, current.ingredient_id) != (observation.restaurant_id, observation.ingredient_id):
            raise ContractViolation("incident_scope_mismatch")
        if observation.aggregate_version < current.last_observation_version:
            raise ContractViolation("stale_condition_event")
        if observation.aggregate_version == current.last_observation_version:
            if observation.condition != current.last_condition:
                raise ContractViolation("condition_version_conflict")
            return current
    if observation.condition == "low_stock" and (current is None or current.state == IncidentState.RESOLVED):
        if new_episode_id is None:
            raise ContractViolation("new_episode_required")
        new_episode_id = _checked(UUID, new_episode_id)
        if current is not None and new_episode_id == current.episode_id:
            raise ContractViolation("episode_reuse_denied")
        return NotificationIncident(restaurant_id=observation.restaurant_id, ingredient_id=observation.ingredient_id,
            episode_id=new_episode_id, state=IncidentState.OPEN,
            last_observation_version=observation.aggregate_version, last_condition=observation.condition)
    if current is None:
        return None
    resolution = {"above_threshold": "recovered", "inactive": "ingredient_inactive", "unconfigured": "threshold_removed"}
    updates = dict(last_observation_version=observation.aggregate_version, last_condition=observation.condition)
    if observation.condition in resolution and current.state == IncidentState.OPEN:
        updates.update(state=IncidentState.RESOLVED, resolution_reason=resolution[observation.condition])
    # Unknown stock cannot prove recovery. Retain the incident but show unknown/setup UX.
    return _checked(NotificationIncident, dict(current.model_dump(), **updates))


class PersonalNotificationState(StrEnum):
    UNREAD = "UNREAD"
    READ = "READ"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    SNOOZED = "SNOOZED"


class NotificationUserState(ContractModel):
    restaurant_id: RestaurantId
    episode_id: UUID
    user_id: ResourceId
    state: PersonalNotificationState
    snoozed_until: UtcTime | None = None

    @model_validator(mode="after")
    def snooze_is_explicit(self):
        if (self.state == PersonalNotificationState.SNOOZED) != (self.snoozed_until is not None):
            raise ValueError("Only snoozed state has an expiry")
        return self


def change_personal_state(current: NotificationUserState, target: PersonalNotificationState,
                          incident: NotificationIncident, locked_grant: GrantSnapshot,
                          *, now: datetime, authenticated_grant: GrantSnapshot, snoozed_until=None):
    current = _checked(NotificationUserState, current)
    target = _checked(PersonalNotificationState, target)
    incident = _checked(NotificationIncident, incident)
    locked_grant = _checked(GrantSnapshot, locked_grant)
    now = _checked(UtcTime, now)
    authorize_write(authenticated_grant, locked_grant, current.restaurant_id)
    if (current.user_id != locked_grant.user_id or current.restaurant_id != incident.restaurant_id
            or current.episode_id != incident.episode_id):
        raise ContractViolation("personal_state_scope_mismatch")
    if target == PersonalNotificationState.SNOOZED:
        snoozed_until = _checked(UtcTime, snoozed_until)
        if not now < snoozed_until or snoozed_until - now > timedelta(days=7):
            raise ContractViolation("invalid_snooze_expiry")
    elif snoozed_until is not None:
        raise ContractViolation("unexpected_snooze_expiry")
    return _checked(NotificationUserState, dict(current.model_dump(), state=target, snoozed_until=snoozed_until))


def expire_snooze(current: NotificationUserState, *, now: datetime):
    current = _checked(NotificationUserState, current)
    now = _checked(UtcTime, now)
    if current.state == PersonalNotificationState.SNOOZED and current.snoozed_until <= now:
        return _checked(NotificationUserState, dict(current.model_dump(), state=PersonalNotificationState.READ, snoozed_until=None))
    return current


class InventoryChanged(ContractModel):
    kind: Literal["inventory_changed"]
    ingredient_id: ResourceId
    operation_id: ResourceId


class ThresholdChanged(ContractModel):
    kind: Literal["threshold_changed"]
    ingredient_id: ResourceId
    configuration_event_id: ResourceId


class SaleRecorded(ContractModel):
    kind: Literal["sale_recorded"]
    order_id: ResourceId
    source: Literal["MANUAL", "POS"]


class ConnectionChanged(ContractModel):
    kind: Literal["connection_changed"]
    connection_id: ResourceId
    generation: Version


EventPayload = Annotated[Union[InventoryChanged, ThresholdChanged, SaleRecorded, ConnectionChanged], Field(discriminator="kind")]


class OutboxEnvelope(ContractModel):
    event_id: UUID
    restaurant_id: RestaurantId
    aggregate_kind: Literal["inventory", "threshold", "order", "pos_connection"]
    aggregate_id: ResourceId
    aggregate_version: Version
    correlation_id: OpaqueId
    occurred_at: UtcTime
    payload: EventPayload

    @model_validator(mode="after")
    def aggregate_matches_payload(self):
        expected = {
            "inventory_changed": ("inventory", "ingredient_id"),
            "threshold_changed": ("threshold", "ingredient_id"),
            "sale_recorded": ("order", "order_id"),
            "connection_changed": ("pos_connection", "connection_id"),
        }
        kind, field = expected[self.payload.kind]
        if self.aggregate_kind != kind or self.aggregate_id != getattr(self.payload, field):
            raise ValueError("Event aggregate and payload must agree")
        return self


class InboxKind(StrEnum):
    LOW_STOCK = "LOW_STOCK"
    SALE_NEEDS_REVIEW = "SALE_NEEDS_REVIEW"
    POS_CONNECTION_ISSUE = "POS_CONNECTION_ISSUE"
    POS_SYNC_FAILURE = "POS_SYNC_FAILURE"
    WASTE_FOLLOW_UP = "WASTE_FOLLOW_UP"
    INVENTORY_SETUP_REQUIRED = "INVENTORY_SETUP_REQUIRED"


class InboxAction(StrEnum):
    VIEW_INVENTORY = "VIEW_INVENTORY"
    UPDATE_INVENTORY = "UPDATE_INVENTORY"
    VIEW_HISTORY = "VIEW_HISTORY"
    REVIEW_SALE = "REVIEW_SALE"
    REVIEW_CONNECTION = "REVIEW_CONNECTION"
    RECORD_WASTE = "RECORD_WASTE"
    COMPLETE_SETUP = "COMPLETE_SETUP"


class InboxItem(ContractModel):
    restaurant_id: RestaurantId
    incident_id: UUID
    kind: InboxKind
    resource_id: ResourceId
    condition_state: IncidentState
    personal_state: PersonalNotificationState
    action: InboxAction

    @model_validator(mode="after")
    def compatible_action(self):
        allowed = {
            InboxKind.LOW_STOCK: {InboxAction.VIEW_INVENTORY, InboxAction.UPDATE_INVENTORY, InboxAction.VIEW_HISTORY},
            InboxKind.SALE_NEEDS_REVIEW: {InboxAction.REVIEW_SALE},
            InboxKind.POS_CONNECTION_ISSUE: {InboxAction.REVIEW_CONNECTION},
            InboxKind.POS_SYNC_FAILURE: {InboxAction.REVIEW_CONNECTION},
            InboxKind.WASTE_FOLLOW_UP: {InboxAction.VIEW_HISTORY, InboxAction.RECORD_WASTE},
            InboxKind.INVENTORY_SETUP_REQUIRED: {InboxAction.COMPLETE_SETUP},
        }
        if self.action not in allowed[self.kind]:
            raise ValueError("Inbox action does not match condition")
        return self


class InventoryFrontendState(StrEnum):
    CONFIGURED = "CONFIGURED"
    MISSING_CATEGORY = "MISSING_CATEGORY"
    MISSING_CONVERSION = "MISSING_CONVERSION"
    LOW_STOCK = "LOW_STOCK"
    UNKNOWN_STOCK = "UNKNOWN_STOCK"
    THRESHOLD_UNCONFIGURED = "THRESHOLD_UNCONFIGURED"
    INACTIVE = "INACTIVE"


class ReconciliationFrontendState(StrEnum):
    PENDING = "PENDING"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    RESOLVED = "RESOLVED"


def reconciliation_frontend_state(record: ReconciliationRecord):
    record = _checked(ReconciliationRecord, record)
    if record.state == ReconciliationState.PENDING:
        return ReconciliationFrontendState.PENDING
    if record.state == ReconciliationState.MISSING:
        return ReconciliationFrontendState.NEEDS_REVIEW
    return ReconciliationFrontendState.RESOLVED


class WasteFrontendState(StrEnum):
    IDLE = "IDLE"
    RECORDING = "RECORDING"
    SUCCEEDED = "SUCCEEDED"
    INVALID_UNIT = "INVALID_UNIT"
    INSUFFICIENT_STOCK = "INSUFFICIENT_STOCK"
    DUPLICATE_REPLAY = "DUPLICATE_REPLAY"
    UNCERTAIN = "UNCERTAIN"
    UNAVAILABLE = "UNAVAILABLE"
