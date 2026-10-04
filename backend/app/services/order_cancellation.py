"""Internal atomic open-order cancellation; no inventory writes or public route."""

from collections.abc import Mapping
from datetime import datetime
import hashlib
import json
import re

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.repositories.order_cancellation import (
    claim_cancellation, get_cancellation_items, get_cancellation_order,
    get_existing_cancellation, get_order_cancellations, lock_cancellation_actor,
    lock_cancellation_menu, mark_order_cancelled, order_has_stock_history,
)
from app.schemas import MenuItemRead, OrderItemRead, OrderRead
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.order_cancellation import OrderCancellationRequest, OrderCancellationResult


class OrderCancellationError(Exception):
    """Credential-free execution rejection; saved records are never disclosed."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def cancellation_request_fingerprint(restaurant_id, cancelled_by_user_id, request) -> str:
    identifier = TypeAdapter(IngredientIdentifier)
    request = OrderCancellationRequest.model_validate(request)
    payload = {
        "version": 1, "kind": "order_cancellation",
        "restaurant_id": identifier.validate_python(restaurant_id),
        "cancelled_by_user_id": identifier.validate_python(cancelled_by_user_id),
        **request.model_dump(mode="json", exclude={"idempotency_key"}),
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()


def _saved_record(schema, row):
    if not isinstance(row, Mapping):
        raise ValueError("Loaded record mapping required")
    return schema.model_validate(dict(row))


def _saved_evidence(row):
    """Validate the evidence against its own canonical input before comparison."""
    try:
        if not isinstance(row, Mapping):
            raise ValueError("Loaded evidence mapping required")
        result = OrderCancellationResult(
            cancellation_id=row["id"], restaurant_id=row["restaurant_id"],
            order_id=row["order_id"], cancelled_by_user_id=row["cancelled_by_user_id"],
            cancellation_reason=row["cancellation_reason"], cancelled_at=row["cancelled_at"],
            status="cancelled",
        )
        request = OrderCancellationRequest(
            order_id=row["order_id"], idempotency_key=row["idempotency_key"],
            reason=row["cancellation_reason"],
        )
        digest = row["request_fingerprint"]
        if (
            not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or digest != cancellation_request_fingerprint(
                result.restaurant_id, result.cancelled_by_user_id, request,
            )
        ):
            raise ValueError("Invalid saved digest")
        return result, request, digest
    except (ValidationError, ValueError, TypeError, KeyError, OverflowError):
        raise OrderCancellationError("order_state_inconsistent") from None


def _matches_evidence(evidence, restaurant_id, actor_id, request, fingerprint):
    result, saved_request, digest = evidence
    return (
        result.restaurant_id == restaurant_id and result.cancelled_by_user_id == actor_id
        and result.order_id == request.order_id and saved_request.reason == request.reason
        and saved_request.idempotency_key == request.idempotency_key and digest == fingerprint
    )


def _validate_current_order(session, restaurant_id, order):
    try:
        # AwareDatetime alone accepts numeric timestamps. Saved lifecycle times
        # must instead have an explicit datetime/ISO representation.
        for field in ("created_at", "completed_at"):
            value = order[field]
            if value is not None and not isinstance(value, (datetime, str)):
                raise ValueError("Explicit saved timestamp required")
        saved = _saved_record(OrderRead, order)
        line_ids = set()
        menu_ids = set()
        for row in get_cancellation_items(session, saved.id):
            line = _saved_record(OrderItemRead, row)
            if (
                line.restaurant_id != restaurant_id or line.order_id != saved.id
                or line.id in line_ids
            ):
                raise ValueError("Inconsistent order line")
            line_ids.add(line.id)
            menu_ids.add(line.menu_item_id)
        for menu_id in sorted(menu_ids):
            menu = _saved_record(MenuItemRead, lock_cancellation_menu(session, menu_id))
            if menu.id != menu_id or menu.restaurant_id != restaurant_id:
                raise ValueError("Inconsistent menu link")
        return saved
    except (ValidationError, ValueError, TypeError, KeyError, OverflowError):
        raise OrderCancellationError("order_state_inconsistent") from None


def _record_order_cancellation(
    session: Session, restaurant_id: int, cancelled_by_user_id: int,
    request: OrderCancellationRequest,
) -> OrderCancellationResult:
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise OrderCancellationError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        raise OrderCancellationError("engine_bound_session_required")
    if bind.dialect.name != "postgresql":
        raise OrderCancellationError("postgresql_required")
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    cancelled_by_user_id = identifier.validate_python(cancelled_by_user_id)
    request = OrderCancellationRequest.model_validate(request)
    fingerprint = cancellation_request_fingerprint(restaurant_id, cancelled_by_user_id, request)

    with session.begin():
        connection = session.connection()
        if (
            connection.connection.driver_connection.autocommit
            or connection.get_isolation_level() != "READ COMMITTED"
        ):
            raise OrderCancellationError("read_committed_transaction_required")
        actor = lock_cancellation_actor(session, cancelled_by_user_id)
        if (
            actor is None or actor["restaurant_id"] != restaurant_id
            or actor["is_active"] is not True or actor["role"] not in {"owner", "manager"}
        ):
            raise OrderCancellationError("actor_not_eligible")
        order = get_cancellation_order(session, request.order_id, lock=True)
        if order is None or order["restaurant_id"] != restaurant_id:
            raise OrderCancellationError("order_not_found")
        saved_order = _validate_current_order(session, restaurant_id, order)
        rows = get_order_cancellations(session, request.order_id)
        if len(rows) > 1:
            raise OrderCancellationError("order_state_inconsistent")
        evidence = _saved_evidence(rows[0]) if rows else None
        if evidence is not None and (
            evidence[0].restaurant_id != restaurant_id
            or evidence[0].order_id != request.order_id
        ):
            raise OrderCancellationError("order_state_inconsistent")
        history = order_has_stock_history(session, request.order_id)
        if (
            saved_order.status == "open"
            and (saved_order.completed_at is not None or evidence is not None or history)
        ) or (saved_order.status == "completed" and evidence is not None) or (
            saved_order.status == "cancelled" and evidence is not None
            and (saved_order.completed_at is not None or history)
        ):
            raise OrderCancellationError("order_state_inconsistent")

        keyed = get_existing_cancellation(session, restaurant_id, request.idempotency_key)
        keyed_evidence = _saved_evidence(keyed) if keyed is not None else None
        if keyed_evidence is not None and not _matches_evidence(
            keyed_evidence, restaurant_id, cancelled_by_user_id, request, fingerprint,
        ):
            raise OrderCancellationError("idempotency_conflict")
        if saved_order.status == "completed":
            raise OrderCancellationError("already_completed")
        if saved_order.status == "cancelled":
            if evidence is None or evidence[1].idempotency_key != request.idempotency_key:
                raise OrderCancellationError("already_cancelled")
            if not _matches_evidence(
                evidence, restaurant_id, cancelled_by_user_id, request, fingerprint,
            ):
                raise OrderCancellationError("idempotency_conflict")
            result = evidence[0]
        else:
            # Matching keyed evidence for an open order contradicts status/history.
            if keyed_evidence is not None:
                raise OrderCancellationError("order_state_inconsistent")
            claimed = claim_cancellation(
                session, restaurant_id=restaurant_id, order_id=request.order_id,
                cancelled_by_user_id=cancelled_by_user_id, cancellation_reason=request.reason,
                idempotency_key=request.idempotency_key, request_fingerprint=fingerprint,
            )
            if claimed is None:
                # A separate READ COMMITTED statement sees the winning key claim.
                winner = get_existing_cancellation(session, restaurant_id, request.idempotency_key)
                if winner is not None:
                    winner_evidence = _saved_evidence(winner)
                    if not _matches_evidence(
                        winner_evidence, restaurant_id, cancelled_by_user_id, request, fingerprint,
                    ):
                        raise OrderCancellationError("idempotency_conflict")
                # A compatible writer cannot commit evidence while we hold an
                # open Order lock. Fail closed rather than inventing a replay.
                raise OrderCancellationError("order_state_inconsistent")
            claimed_evidence = _saved_evidence(claimed)
            result = claimed_evidence[0]
            if not _matches_evidence(
                claimed_evidence, restaurant_id, cancelled_by_user_id, request, fingerprint,
            ):
                raise OrderCancellationError("order_state_inconsistent")
            if mark_order_cancelled(session, request.order_id) != 1:
                raise OrderCancellationError("order_state_inconsistent")
    return result


def record_order_cancellation(
    session: Session, restaurant_id: int, cancelled_by_user_id: int,
    request: OrderCancellationRequest,
) -> OrderCancellationResult:
    """Own a fresh PostgreSQL READ COMMITTED transaction and return after commit.

    Trusted context is not authentication. Compatible line writers must lock the
    Order parent before editing; evidence is immutable. No automatic retry occurs.
    """
    try:
        return _record_order_cancellation(session, restaurant_id, cancelled_by_user_id, request)
    except DBAPIError as error:
        code = (
            "transaction_retry_required"
            if getattr(error.orig, "sqlstate", None) in {"40P01", "40001", "55P03"}
            else "database_error"
        )
        raise OrderCancellationError(code) from None
