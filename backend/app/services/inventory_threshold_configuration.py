"""Internal initial configuration with durable admission and original replay."""
from datetime import datetime
from decimal import Decimal
from uuid import UUID
import hashlib
import json
from collections.abc import Mapping

from pydantic import AwareDatetime, BaseModel, ConfigDict, StrictInt, StrictStr, TypeAdapter, ValidationError, field_validator
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError

from app.repositories.inventory_threshold_configuration import (
    lock_configuration_actor, lock_command_key, get_registered_command,
    insert_registered_command, get_configuration_event, lock_configuration_ingredient,
    get_ingredient_thresholds, insert_threshold, insert_configuration_event,
)
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_threshold_update import InventoryThresholdUpdateRequest
from app.schemas.inventory_threshold_configuration import (
    InventoryThresholdConfigurationRequest, InventoryThresholdConfigurationResult,
    ThresholdQuantity, ThresholdUnit, canonical_quantity,
)


class InventoryThresholdConfigurationError(Exception):
    """Sanitized internal failure; phase identifies uncertain commit recovery."""
    def __init__(self, code, phase=None):
        self.code = code
        self.phase = phase
        super().__init__(code)


_ID = TypeAdapter(IngredientIdentifier)
_UNIT = TypeAdapter(ThresholdUnit)
_QUANTITY = TypeAdapter(ThresholdQuantity)


def _validated_request(request):
    # Preserve raw unexpected fields, including extras injected by model_copy.
    if isinstance(request, BaseModel):
        raw = dict(vars(request))
        raw.update(request.__pydantic_extra__ or {})
    elif isinstance(request, Mapping):
        raw = dict(request)
    else:
        raise ValueError("Use a threshold request or mapping")
    return InventoryThresholdConfigurationRequest.model_validate(raw)


def threshold_configuration_request_fingerprint(restaurant_id, recorded_by_user_id, request):
    request = _validated_request(request)
    payload = {
        "version": 1, "kind": "initial_configuration",
        "restaurant_id": _ID.validate_python(restaurant_id),
        "recorded_by_user_id": _ID.validate_python(recorded_by_user_id),
        "ingredient_id": request.ingredient_id,
        "threshold_quantity": canonical_quantity(request.threshold_quantity),
        "unit": request.unit,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def threshold_update_request_fingerprint(restaurant_id, recorded_by_user_id, request):
    """Canonical future-update intent only; this does not execute an update."""
    if isinstance(request, BaseModel):
        raw = dict(vars(request))
        raw.update(request.__pydantic_extra__ or {})
    elif isinstance(request, Mapping):
        raw = dict(request)
    else:
        raise ValueError("Use an update request or mapping")
    request = InventoryThresholdUpdateRequest.model_validate(raw)
    payload = {
        "version": 1, "kind": "threshold_update",
        "restaurant_id": _ID.validate_python(restaurant_id),
        "recorded_by_user_id": _ID.validate_python(recorded_by_user_id),
        "ingredient_id": request.ingredient_id,
        "expected_threshold_id": request.expected_threshold_id,
        "expected_revision": request.expected_revision,
        "threshold_quantity": canonical_quantity(request.threshold_quantity),
        "unit": request.unit,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


class _StoredEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @field_validator("registered_at", "configured_at", mode="before", check_fields=False)
    @classmethod
    def stored_datetime(cls, value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Stored timestamps must be aware datetimes")
        return value

    @field_validator("threshold_quantity", "previous_quantity", "new_quantity", mode="before", check_fields=False)
    @classmethod
    def stored_decimal(cls, value):
        if value is not None and not isinstance(value, Decimal):
            raise ValueError("Stored quantities must be Decimal")
        return value

    @field_validator("unit", "previous_unit", "new_unit", check_fields=False)
    @classmethod
    def stored_unit(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Stored units must be nonblank")
        return value


class _Command(_StoredEvidence):
    model_config = ConfigDict(extra="forbid")
    id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    recorded_by_user_id: IngredientIdentifier
    requested_ingredient_id: IngredientIdentifier
    idempotency_key: UUID
    request_fingerprint: StrictStr
    version: StrictInt
    kind: StrictStr
    expected_threshold_id: IngredientIdentifier | None = None
    expected_revision: IngredientIdentifier | None = None
    threshold_quantity: ThresholdQuantity
    unit: ThresholdUnit
    registered_at: AwareDatetime


class _Event(_StoredEvidence):
    model_config = ConfigDict(extra="forbid")
    id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    command_id: IngredientIdentifier
    recorded_by_user_id: IngredientIdentifier
    ingredient_id: IngredientIdentifier
    threshold_id: IngredientIdentifier
    previous_quantity: ThresholdQuantity | None
    previous_unit: ThresholdUnit | None
    new_quantity: ThresholdQuantity
    new_unit: ThresholdUnit
    outcome: StrictStr
    configured_at: AwareDatetime
    evidence_version: StrictInt = 1
    previous_revision: IngredientIdentifier | None = None
    new_revision: IngredientIdentifier | None = None


def _command_request(command):
    return InventoryThresholdConfigurationRequest(
        ingredient_id=command.requested_ingredient_id,
        idempotency_key=command.idempotency_key,
        threshold_quantity=command.threshold_quantity, unit=command.unit,
    )


def _validate_command(row, restaurant_id, actor_id, request, fingerprint):
    try:
        command = _Command.model_validate(dict(row))
        if command.version != 1:
            raise ValueError("Invalid command version")
        bound = _command_request(command)
        if command.kind == "initial_configuration":
            if command.expected_threshold_id is not None or command.expected_revision is not None:
                raise ValueError("Initial commands cannot bind update expectations")
            stored_fingerprint = threshold_configuration_request_fingerprint(
                command.restaurant_id, command.recorded_by_user_id, bound)
        elif command.kind == "threshold_update":
            update_request = InventoryThresholdUpdateRequest(
                **bound.model_dump(), expected_threshold_id=command.expected_threshold_id,
                expected_revision=command.expected_revision)
            stored_fingerprint = threshold_update_request_fingerprint(
                command.restaurant_id, command.recorded_by_user_id, update_request)
        else:
            raise ValueError("Unknown command kind")
        if command.request_fingerprint != stored_fingerprint:
            raise ValueError("Invalid command evidence")
        if command.restaurant_id != restaurant_id or bound.idempotency_key != request.idempotency_key:
            raise ValueError("Invalid registry identity")
    except (ValidationError, ValueError, TypeError, KeyError):
        raise InventoryThresholdConfigurationError("threshold_command_inconsistent") from None
    if (command.kind != "initial_configuration" or command.recorded_by_user_id != actor_id
            or command.request_fingerprint != fingerprint):
        raise InventoryThresholdConfigurationError("idempotency_conflict")
    return command


def _validate_event(row, command):
    try:
        event = _Event.model_validate(dict(row))
        _UNIT.validate_python(event.new_unit)
        if (
            event.restaurant_id != command.restaurant_id
            or event.command_id != command.id
            or event.recorded_by_user_id != command.recorded_by_user_id
            or event.ingredient_id != command.requested_ingredient_id
            or event.new_quantity != command.threshold_quantity
            or event.new_unit != command.unit
        ):
            raise ValueError("Invalid event binding")
        if event.outcome == "created":
            if event.previous_quantity is not None or event.previous_unit is not None:
                raise ValueError("Invalid creation evidence")
        elif event.outcome == "unchanged":
            _UNIT.validate_python(event.previous_unit)
            if event.previous_quantity != event.new_quantity or event.previous_unit != event.new_unit:
                raise ValueError("Invalid unchanged evidence")
        else:
            raise ValueError("Invalid outcome")
        if event.evidence_version == 1:
            if event.previous_revision is not None or event.new_revision is not None:
                raise ValueError("Legacy evidence cannot invent revision history")
        elif event.evidence_version == 2:
            if event.outcome == "created":
                if event.previous_revision is not None or event.new_revision != 1:
                    raise ValueError("Invalid creation revision evidence")
            elif (event.previous_revision is None
                    or event.new_revision != event.previous_revision):
                raise ValueError("Invalid unchanged revision evidence")
        else:
            raise ValueError("Unknown evidence version")
        return InventoryThresholdConfigurationResult(
            command_id=command.id, event_id=event.id, threshold_id=event.threshold_id,
            restaurant_id=command.restaurant_id, ingredient_id=event.ingredient_id,
            recorded_by_user_id=command.recorded_by_user_id,
            idempotency_key=command.idempotency_key,
            threshold_quantity=event.new_quantity, unit=event.new_unit,
            outcome=event.outcome, registered_at=command.registered_at,
            configured_at=event.configured_at,
        )
    except (ValidationError, ValueError, TypeError, KeyError):
        raise InventoryThresholdConfigurationError("threshold_command_inconsistent") from None


def _authorize(session, restaurant_id, actor_id):
    actor = lock_configuration_actor(session, actor_id)
    if (actor is None or actor["restaurant_id"] != restaurant_id
            or actor["is_active"] is not True or actor["role"] not in {"owner", "manager"}):
        raise InventoryThresholdConfigurationError("actor_not_eligible")


def _database_error(error, phase):
    sqlstate = getattr(error.orig, "sqlstate", None) or getattr(error.orig, "pgcode", None)
    return InventoryThresholdConfigurationError(
        "transaction_retry_required" if sqlstate in {"40001", "40P01", "55P03"} else "database_error", phase,
    )


def _transaction(session, phase, action):
    try:
        session.begin()
        connection = session.connection()
        if (connection.connection.driver_connection.autocommit
                or connection.get_isolation_level() != "READ COMMITTED"):
            raise InventoryThresholdConfigurationError("read_committed_transaction_required", phase)
        result = action()
    except Exception as error:
        try:
            session.rollback()
        except Exception:
            raise InventoryThresholdConfigurationError("database_error", phase) from None
        if isinstance(error, DBAPIError):
            raise _database_error(error, phase) from None
        raise
    try:
        session.commit()
    except Exception:
        # A transport failure at commit does not establish rollback.
        try:
            session.rollback()
        except Exception:
            pass
        raise InventoryThresholdConfigurationError("commit_outcome_unknown", phase) from None
    return result


def _fresh_configuration(session, restaurant_id, request, command):
    ingredient = lock_configuration_ingredient(session, request.ingredient_id)
    if ingredient is None or ingredient["restaurant_id"] != restaurant_id:
        raise InventoryThresholdConfigurationError("ingredient_not_found")
    if ingredient["is_active"] is not True:
        raise InventoryThresholdConfigurationError("ingredient_inactive")
    try:
        unit = _UNIT.validate_python(ingredient["unit"])
        if not unit.strip():
            raise ValueError("Invalid ingredient unit")
    except (ValueError, TypeError, KeyError):
        raise InventoryThresholdConfigurationError("threshold_state_inconsistent") from None
    if unit != request.unit:
        raise InventoryThresholdConfigurationError("unit_mismatch")
    thresholds = get_ingredient_thresholds(session, request.ingredient_id)
    if len(thresholds) > 1:
        raise InventoryThresholdConfigurationError("threshold_state_inconsistent")
    previous_quantity = previous_unit = previous_revision = None
    revision = 1
    outcome = "created"
    if thresholds:
        threshold = thresholds[0]
        try:
            _ID.validate_python(threshold["id"])
            _ID.validate_python(threshold["restaurant_id"])
            _ID.validate_python(threshold["ingredient_id"])
            if not isinstance(threshold["threshold_quantity"], Decimal):
                raise ValueError("Invalid stored quantity representation")
            quantity = _QUANTITY.validate_python(threshold["threshold_quantity"])
            revision = _ID.validate_python(threshold["revision"])
            policy_unit = _UNIT.validate_python(threshold["unit"])
            if (threshold["restaurant_id"] != restaurant_id
                    or threshold["ingredient_id"] != request.ingredient_id
                    or policy_unit != unit or not policy_unit.strip()):
                raise ValueError("Invalid policy state")
        except (ValueError, TypeError, KeyError):
            raise InventoryThresholdConfigurationError("threshold_state_inconsistent") from None
        if quantity != request.threshold_quantity:
            raise InventoryThresholdConfigurationError("threshold_already_configured")
        previous_quantity, previous_unit, previous_revision = quantity, policy_unit, revision
        outcome = "unchanged"
    else:
        threshold = insert_threshold(
            session, restaurant_id=restaurant_id, ingredient_id=request.ingredient_id,
            threshold_quantity=request.threshold_quantity, unit=request.unit,
        )
        try:
            if _ID.validate_python(threshold["revision"]) != 1:
                raise ValueError("New policy must start at revision one")
        except (ValueError, TypeError, KeyError):
            raise InventoryThresholdConfigurationError("threshold_state_inconsistent") from None
    event = insert_configuration_event(
        session, restaurant_id=restaurant_id, command_id=command.id,
        recorded_by_user_id=command.recorded_by_user_id, ingredient_id=request.ingredient_id,
        threshold_id=threshold["id"], previous_quantity=previous_quantity,
        previous_unit=previous_unit, new_quantity=request.threshold_quantity,
        new_unit=request.unit, outcome=outcome,
        evidence_version=2, previous_revision=previous_revision, new_revision=revision,
    )
    return _validate_event(event, command)


def configure_inventory_threshold(session, restaurant_id, recorded_by_user_id, request):
    """Own T1 durable key binding and T2 atomic policy/evidence, then return."""
    restaurant_id = _ID.validate_python(restaurant_id)
    recorded_by_user_id = _ID.validate_python(recorded_by_user_id)
    request = _validated_request(request)
    fingerprint = threshold_configuration_request_fingerprint(restaurant_id, recorded_by_user_id, request)
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise InventoryThresholdConfigurationError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        raise InventoryThresholdConfigurationError("engine_bound_session_required")
    if bind.dialect.name != "postgresql":
        raise InventoryThresholdConfigurationError("postgresql_required")

    def register():
        _authorize(session, restaurant_id, recorded_by_user_id)
        lock_command_key(session, restaurant_id, request.idempotency_key)
        row = get_registered_command(session, restaurant_id, request.idempotency_key)
        if row is None:
            row = insert_registered_command(
                session, restaurant_id=restaurant_id, recorded_by_user_id=recorded_by_user_id,
                requested_ingredient_id=request.ingredient_id,
                idempotency_key=request.idempotency_key, request_fingerprint=fingerprint,
                version=1, kind="initial_configuration",
                threshold_quantity=request.threshold_quantity, unit=request.unit,
            )
        return _validate_command(row, restaurant_id, recorded_by_user_id, request, fingerprint)

    _transaction(session, "registration", register)

    def execute():
        _authorize(session, restaurant_id, recorded_by_user_id)
        lock_command_key(session, restaurant_id, request.idempotency_key)
        row = get_registered_command(session, restaurant_id, request.idempotency_key)
        if row is None:
            raise InventoryThresholdConfigurationError("threshold_command_inconsistent")
        command = _validate_command(row, restaurant_id, recorded_by_user_id, request, fingerprint)
        event = get_configuration_event(session, command.id)
        if event is not None:
            return _validate_event(event, command)
        return _fresh_configuration(session, restaurant_id, request, command)

    return _transaction(session, "execution", execute)
