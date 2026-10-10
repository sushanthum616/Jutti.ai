"""Trusted internal threshold updates with durable intent and atomic evidence."""
from collections.abc import Mapping
from decimal import Decimal

from pydantic import BaseModel, ValidationError
from sqlalchemy.engine import Engine

from app.repositories.inventory_threshold_configuration import (
    lock_command_key, get_registered_command, insert_registered_command,
    get_configuration_event, lock_configuration_ingredient, insert_configuration_event,
)
from app.repositories.inventory_threshold_update import (
    lock_ingredient_thresholds, update_threshold, get_threshold_review,
)
from app.schemas.inventory_threshold_configuration import InventoryThresholdConfigurationRequest
from app.schemas.inventory_threshold_update import (
    InventoryThresholdUpdateRequest, InventoryThresholdUpdateResult, InventoryThresholdUpdateReview,
)
from app.services.inventory_threshold_configuration import (
    InventoryThresholdConfigurationError, _ID, _UNIT, _QUANTITY,
    _Command, _Event, _authorize, _transaction,
    threshold_configuration_request_fingerprint, threshold_update_request_fingerprint,
)

# Shared transaction/authorization failures preserve the established codes/phases.
InventoryThresholdUpdateError = InventoryThresholdConfigurationError


def _validated_request(request):
    if isinstance(request, BaseModel):
        raw = dict(vars(request))
        raw.update(request.__pydantic_extra__ or {})
    elif isinstance(request, Mapping):
        raw = dict(request)
    else:
        raise ValueError("Use an update request or mapping")
    return InventoryThresholdUpdateRequest.model_validate(raw)


def _fresh_session(session):
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise InventoryThresholdUpdateError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        raise InventoryThresholdUpdateError("engine_bound_session_required")
    if bind.dialect.name != "postgresql":
        raise InventoryThresholdUpdateError("postgresql_required")


def _validate_command(row, restaurant_id, actor_id, request, fingerprint):
    try:
        command = _Command.model_validate(dict(row))
        if command.version != 1:
            raise ValueError("Invalid version")
        common = dict(ingredient_id=command.requested_ingredient_id,
                      idempotency_key=command.idempotency_key,
                      threshold_quantity=command.threshold_quantity, unit=command.unit)
        if command.kind == "initial_configuration":
            if command.expected_threshold_id is not None or command.expected_revision is not None:
                raise ValueError("Invalid initial expectations")
            stored = threshold_configuration_request_fingerprint(
                command.restaurant_id, command.recorded_by_user_id,
                InventoryThresholdConfigurationRequest(**common))
        elif command.kind == "threshold_update":
            stored = threshold_update_request_fingerprint(
                command.restaurant_id, command.recorded_by_user_id,
                InventoryThresholdUpdateRequest(**common,
                    expected_threshold_id=command.expected_threshold_id,
                    expected_revision=command.expected_revision))
        else:
            raise ValueError("Unknown kind")
        if (command.request_fingerprint != stored or command.restaurant_id != restaurant_id
                or command.idempotency_key != request.idempotency_key):
            raise ValueError("Invalid bound evidence")
    except (ValidationError, ValueError, TypeError, KeyError):
        raise InventoryThresholdUpdateError("threshold_command_inconsistent") from None
    if (command.kind != "threshold_update" or command.recorded_by_user_id != actor_id
            or command.request_fingerprint != fingerprint):
        raise InventoryThresholdUpdateError("idempotency_conflict")
    return command


def _validate_event(row, command):
    try:
        event = _Event.model_validate(dict(row))
        if (event.evidence_version != 2 or event.restaurant_id != command.restaurant_id
                or event.command_id != command.id
                or event.recorded_by_user_id != command.recorded_by_user_id
                or event.ingredient_id != command.requested_ingredient_id
                or event.threshold_id != command.expected_threshold_id
                or event.new_quantity != command.threshold_quantity
                or event.new_unit != command.unit or event.previous_unit != command.unit):
            raise ValueError("Invalid update evidence")
        return InventoryThresholdUpdateResult(
            command_id=command.id, event_id=event.id, threshold_id=event.threshold_id,
            restaurant_id=command.restaurant_id, ingredient_id=event.ingredient_id,
            recorded_by_user_id=command.recorded_by_user_id,
            idempotency_key=command.idempotency_key,
            expected_threshold_id=command.expected_threshold_id,
            expected_revision=command.expected_revision,
            previous_quantity=event.previous_quantity, previous_revision=event.previous_revision,
            new_revision=event.new_revision, threshold_quantity=event.new_quantity,
            unit=event.new_unit, outcome=event.outcome,
            registered_at=command.registered_at, configured_at=event.configured_at,
        )
    except (ValidationError, ValueError, TypeError, KeyError):
        raise InventoryThresholdUpdateError("threshold_command_inconsistent") from None


def _policy(row, restaurant_id, ingredient_id, ingredient_unit):
    try:
        policy_id = _ID.validate_python(row["id"])
        scope = _ID.validate_python(row["restaurant_id"])
        ingredient = _ID.validate_python(row["ingredient_id"])
        revision = _ID.validate_python(row["revision"])
        if not isinstance(row["threshold_quantity"], Decimal):
            raise ValueError("Invalid stored decimal")
        quantity = _QUANTITY.validate_python(row["threshold_quantity"])
        unit = _UNIT.validate_python(row["unit"])
        if (scope != restaurant_id or ingredient != ingredient_id
                or unit != ingredient_unit or not unit.strip()):
            raise ValueError("Invalid policy scope/unit")
        return policy_id, revision, quantity, unit
    except (ValueError, TypeError, KeyError):
        raise InventoryThresholdUpdateError("threshold_state_inconsistent") from None


def _ingredient_unit(ingredient):
    if ingredient["is_active"] is not True:
        raise InventoryThresholdUpdateError("ingredient_inactive")
    try:
        unit = _UNIT.validate_python(ingredient["unit"])
        if not unit.strip():
            raise ValueError("Invalid ingredient unit")
        return unit
    except (ValueError, TypeError, KeyError):
        raise InventoryThresholdUpdateError("threshold_state_inconsistent") from None


def _execute_fresh(session, restaurant_id, request, command):
    ingredient = lock_configuration_ingredient(session, request.ingredient_id)
    if ingredient is None or ingredient["restaurant_id"] != restaurant_id:
        raise InventoryThresholdUpdateError("ingredient_not_found")
    unit = _ingredient_unit(ingredient)
    if unit != request.unit:
        raise InventoryThresholdUpdateError("unit_mismatch")
    policies = lock_ingredient_thresholds(session, request.ingredient_id)
    if not policies:
        raise InventoryThresholdUpdateError("threshold_not_found")
    if len(policies) != 1:
        raise InventoryThresholdUpdateError("threshold_state_inconsistent")
    policy_id, revision, previous_quantity, policy_unit = _policy(
        policies[0], restaurant_id, request.ingredient_id, unit)
    if policy_id != request.expected_threshold_id or revision != request.expected_revision:
        raise InventoryThresholdUpdateError("threshold_review_changed")
    outcome = "unchanged"
    new_revision = revision
    if previous_quantity != request.threshold_quantity:
        if revision == 2147483647:
            raise InventoryThresholdUpdateError("threshold_revision_exhausted")
        mutated = update_threshold(session, restaurant_id, request.ingredient_id,
                                   policy_id, revision, request.threshold_quantity)
        if len(mutated) != 1:
            raise InventoryThresholdUpdateError("threshold_state_inconsistent")
        actual = _policy(mutated[0], restaurant_id, request.ingredient_id, unit)
        if actual != (policy_id, revision + 1, request.threshold_quantity, policy_unit):
            raise InventoryThresholdUpdateError("threshold_state_inconsistent")
        outcome, new_revision = "updated", revision + 1
    row = insert_configuration_event(
        session, restaurant_id=restaurant_id, command_id=command.id,
        recorded_by_user_id=command.recorded_by_user_id, ingredient_id=request.ingredient_id,
        threshold_id=policy_id, previous_quantity=previous_quantity, previous_unit=policy_unit,
        new_quantity=request.threshold_quantity, new_unit=policy_unit, outcome=outcome,
        evidence_version=2, previous_revision=revision, new_revision=new_revision)
    result = _validate_event(row, command)
    # Fresh evidence must match the locked snapshot and actual mutation, not just intent.
    if (result.previous_quantity != previous_quantity or result.previous_revision != revision
            or result.new_revision != new_revision or result.outcome != outcome):
        raise InventoryThresholdUpdateError("threshold_command_inconsistent")
    return result


def update_inventory_threshold(session, restaurant_id, recorded_by_user_id, request):
    """Own T1 durable admission and T2 atomic policy/evidence; no stock writes."""
    restaurant_id = _ID.validate_python(restaurant_id)
    recorded_by_user_id = _ID.validate_python(recorded_by_user_id)
    request = _validated_request(request)
    fingerprint = threshold_update_request_fingerprint(restaurant_id, recorded_by_user_id, request)
    _fresh_session(session)

    def register():
        _authorize(session, restaurant_id, recorded_by_user_id)
        lock_command_key(session, restaurant_id, request.idempotency_key)
        row = get_registered_command(session, restaurant_id, request.idempotency_key)
        if row is None:
            row = insert_registered_command(
                session, restaurant_id=restaurant_id, recorded_by_user_id=recorded_by_user_id,
                requested_ingredient_id=request.ingredient_id, idempotency_key=request.idempotency_key,
                request_fingerprint=fingerprint, version=1, kind="threshold_update",
                expected_threshold_id=request.expected_threshold_id,
                expected_revision=request.expected_revision,
                threshold_quantity=request.threshold_quantity, unit=request.unit)
        return _validate_command(row, restaurant_id, recorded_by_user_id, request, fingerprint)

    _transaction(session, "registration", register)

    def execute():
        _authorize(session, restaurant_id, recorded_by_user_id)
        lock_command_key(session, restaurant_id, request.idempotency_key)
        row = get_registered_command(session, restaurant_id, request.idempotency_key)
        if row is None:
            raise InventoryThresholdUpdateError("threshold_command_inconsistent")
        command = _validate_command(row, restaurant_id, recorded_by_user_id, request, fingerprint)
        event = get_configuration_event(session, command.id)
        if event is not None:
            return _validate_event(event, command)
        return _execute_fresh(session, restaurant_id, request, command)

    return _transaction(session, "execution", execute)


def review_inventory_threshold(session, restaurant_id, recorded_by_user_id, ingredient_id):
    """Return a short-lived scoped snapshot; close this Session before writing."""
    restaurant_id = _ID.validate_python(restaurant_id)
    recorded_by_user_id = _ID.validate_python(recorded_by_user_id)
    ingredient_id = _ID.validate_python(ingredient_id)
    _fresh_session(session)

    def review():
        _authorize(session, restaurant_id, recorded_by_user_id)
        row = get_threshold_review(session, restaurant_id, ingredient_id)
        if row is None:
            raise InventoryThresholdUpdateError("ingredient_not_found")
        unit = _ingredient_unit(dict(is_active=row["is_active"], unit=row["ingredient_unit"]))
        if row["threshold_id"] is None:
            raise InventoryThresholdUpdateError("threshold_not_found")
        policy_id, revision, quantity, policy_unit = _policy(dict(
            id=row["threshold_id"], restaurant_id=row["policy_restaurant_id"],
            ingredient_id=row["policy_ingredient_id"], revision=row["revision"],
            threshold_quantity=row["threshold_quantity"], unit=row["unit"]),
            restaurant_id, ingredient_id, unit)
        if row["restaurant_id"] != restaurant_id or row["ingredient_id"] != ingredient_id:
            raise InventoryThresholdUpdateError("threshold_state_inconsistent")
        return InventoryThresholdUpdateReview(
            restaurant_id=restaurant_id, ingredient_id=ingredient_id, threshold_id=policy_id,
            revision=revision, threshold_quantity=quantity, unit=policy_unit)

    return _transaction(session, "review", review)
