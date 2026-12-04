"""Storage and legacy compatibility only in an explicitly owned scratch DB.

Future-update records are fixture SQL, not an implemented update executor.
"""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import insert, inspect, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import Base, InventoryThreshold, InventoryThresholdCommand, InventoryThresholdConfigurationEvent
from app.schemas.inventory_threshold_update import InventoryThresholdUpdateRequest
from app.services.inventory_threshold_configuration import (
    InventoryThresholdConfigurationError, threshold_update_request_fingerprint,
    threshold_configuration_request_fingerprint,
)
from test_inventory_threshold_configuration_postgres import (
    db, invoke, request as initial_request, rows, snapshot, wait_for_database_lock,
)

HEAD = "c82d9f1a640e"
REVISION = "54e79c2ab610"
PARENT = "9eaf31c8d742"


def module():
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    return ScriptDirectory.from_config(config).get_revision(REVISION).module


def raw_rows(c):
    quote = c.dialect.identifier_preparer.quote
    return {name: [json.loads(row) for row in c.execute(text(
        f"SELECT row_to_json(t)::text FROM public.{quote(name)} t ORDER BY row_to_json(t)::text"
    )).scalars()] for name in sorted(inspect(c).get_table_names(schema="public"))}


def sequences(c):
    quote = c.dialect.identifier_preparer.quote
    return {name: tuple(c.exec_driver_sql(
        f"SELECT last_value,is_called FROM public.{quote(name)}").one())
        for name in sorted(inspect(c).get_sequence_names(schema="public"))}


def without_added_columns(records):
    excluded = {
        "inventory_thresholds": {"revision"},
        "inventory_threshold_commands": {"expected_threshold_id", "expected_revision"},
        "inventory_threshold_configuration_events": {"evidence_version", "previous_revision", "new_revision"},
    }
    return {name: [{key: value for key, value in row.items()
                   if key not in excluded.get(name, set())} for row in entries]
            for name, entries in records.items()}


def install_populated_legacy(db):
    """One scratch-only transaction: unwind foundation, insert old evidence, upgrade."""
    value = initial_request(db)
    with db["engine"].begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            module().downgrade()
        c.execute(text("UPDATE alembic_version SET version_num=:revision"), {"revision": PARENT})
        policy = c.scalar(text(
            "INSERT INTO inventory_thresholds (restaurant_id,ingredient_id,threshold_quantity,unit) "
            "VALUES (:restaurant,:ingredient,10,'grams') RETURNING id"
        ), {"restaurant": db["restaurant"], "ingredient": db["ingredient"]})
        command = c.scalar(text(
            "INSERT INTO inventory_threshold_commands "
            "(restaurant_id,recorded_by_user_id,requested_ingredient_id,idempotency_key,"
            "request_fingerprint,version,kind,threshold_quantity,unit) "
            "VALUES (:restaurant,:actor,:ingredient,:key,:fingerprint,1,'initial_configuration',10,'grams') RETURNING id"
        ), {"restaurant": db["restaurant"], "actor": db["actor"], "ingredient": db["ingredient"],
            "key": value.idempotency_key,
            "fingerprint": threshold_configuration_request_fingerprint(db["restaurant"], db["actor"], value)})
        event = c.scalar(text(
            "INSERT INTO inventory_threshold_configuration_events "
            "(restaurant_id,command_id,recorded_by_user_id,ingredient_id,threshold_id,"
            "previous_quantity,previous_unit,new_quantity,new_unit,outcome) "
            "VALUES (:restaurant,:command,:actor,:ingredient,:policy,NULL,NULL,10,'grams','created') RETURNING id"
        ), {"restaurant": db["restaurant"], "command": command, "actor": db["actor"],
            "ingredient": db["ingredient"], "policy": policy})
        before, before_sequences = raw_rows(c), sequences(c)
        with Operations.context(MigrationContext.configure(c)):
            module().upgrade()
        # Compare original values before changing Alembic's bookkeeping.
        assert without_added_columns(raw_rows(c)) == before
        assert sequences(c) == before_sequences
        c.execute(text("UPDATE alembic_version SET version_num=:revision"), {"revision": HEAD})
        assert compare_metadata(MigrationContext.configure(c, opts={
            "compare_type": True, "compare_server_default": True}), Base.metadata) == []
    return value, policy, command, event


def update_intent(db, policy=2147483647, revision=1, quantity=Decimal("11"), key=None, **changes):
    value = InventoryThresholdUpdateRequest(
        ingredient_id=db["ingredient"], idempotency_key=key or uuid4(),
        threshold_quantity=quantity, unit="grams",
        expected_threshold_id=policy, expected_revision=revision)
    data = dict(restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"],
        requested_ingredient_id=value.ingredient_id, idempotency_key=value.idempotency_key,
        request_fingerprint=threshold_update_request_fingerprint(db["restaurant"], db["actor"], value),
        version=1, kind="threshold_update", threshold_quantity=value.threshold_quantity, unit=value.unit,
        expected_threshold_id=value.expected_threshold_id, expected_revision=value.expected_revision)
    with db["engine"].begin() as c:
        return dict(c.execute(insert(InventoryThresholdCommand).values(**(data | changes))
            .returning(*InventoryThresholdCommand.__table__.c)).mappings().one())


def event_values(db, original, command, **changes):
    # Initial commands have no expected revision; this helper also builds their
    # deliberately invalid update-kind evidence for the INSERT guard test.
    revision = command["expected_revision"] if command["expected_revision"] is not None else 1
    return dict(restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"],
        ingredient_id=db["ingredient"], threshold_id=original.threshold_id,
        command_id=command["id"], previous_quantity=Decimal("10"), previous_unit="grams",
        new_quantity=command["threshold_quantity"], new_unit="grams", outcome="updated",
        evidence_version=2, previous_revision=revision,
        new_revision=revision + 1) | changes


def test_populated_legacy_upgrade_preserves_fields_sequences_and_original_replay(db):
    value, policy, command, audit = install_populated_legacy(db)
    stored = rows(db, InventoryThresholdConfigurationEvent)[0]
    assert stored["evidence_version"] == 1
    assert stored["previous_revision"] is stored["new_revision"] is None
    assert rows(db, InventoryThreshold)[0]["revision"] == 1
    before = snapshot(db)
    original = invoke(db, value)
    assert (original.threshold_id, original.command_id, original.event_id) == (policy, command, audit)
    assert invoke(db, value) == original
    assert snapshot(db) == before
    # New success uses v2; historical creation still replays unchanged afterward.
    same = invoke(db, initial_request(db, idempotency_key=uuid4()))
    saved = next(row for row in rows(db, InventoryThresholdConfigurationEvent) if row["id"] == same.event_id)
    assert saved["evidence_version"] == 2
    assert saved["previous_revision"] == saved["new_revision"] == 1
    assert invoke(db, value) == original


def test_legacy_only_safe_downgrade_reupgrade_preserves_original_evidence(db):
    install_populated_legacy(db)
    before = snapshot(db)
    with db["engine"].connect() as c:
        transaction = c.begin()
        try:
            old = without_added_columns(raw_rows(c)); before_sequences = sequences(c)
            with Operations.context(MigrationContext.configure(c)):
                module().downgrade()
            assert raw_rows(c) == old
            assert sequences(c) == before_sequences
            with Operations.context(MigrationContext.configure(c)):
                module().upgrade()
            assert without_added_columns(raw_rows(c)) == old
            assert sequences(c) == before_sequences
            assert compare_metadata(MigrationContext.configure(c, opts={
                "compare_type": True, "compare_server_default": True}), Base.metadata) == []
        finally:
            transaction.rollback()
    assert snapshot(db) == before


@pytest.mark.parametrize("blocking", ["new_initial_event", "admitted_update", "changed_revision"])
def test_downgrade_refuses_every_information_loss_case(db, blocking):
    if blocking == "new_initial_event":
        invoke(db)
    elif blocking == "admitted_update":
        update_intent(db)  # No success event or policy is required for refusal.
    else:
        with db["engine"].begin() as c:
            c.execute(insert(InventoryThreshold).values(restaurant_id=db["restaurant"],
                ingredient_id=db["ingredient"], threshold_quantity=Decimal("10"), unit="grams", revision=2))
    before = snapshot(db)
    with db["engine"].connect() as c:
        transaction = c.begin()
        try:
            with pytest.raises(DBAPIError) as failure:
                with Operations.context(MigrationContext.configure(c)):
                    module().downgrade()
            assert failure.value.orig.sqlstate == "55000"
        finally:
            transaction.rollback()
    assert snapshot(db) == before
    with db["engine"].connect() as c:
        assert c.scalar(text("SELECT version_num FROM alembic_version")) == HEAD
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []


def test_valid_future_command_reserves_key_and_initial_call_conflicts_safely(db):
    update_intent(db, key=db["key"], quantity=Decimal("10"))
    assert not rows(db, InventoryThreshold)
    before = snapshot(db)
    with pytest.raises(InventoryThresholdConfigurationError) as failure:
        invoke(db)
    assert failure.value.code == "idempotency_conflict"
    assert snapshot(db) == before


def test_invalid_future_fingerprint_is_corrupt_not_valid_conflicting_intent(db):
    update_intent(db, key=db["key"], request_fingerprint="0" * 64)
    before = snapshot(db)
    with pytest.raises(InventoryThresholdConfigurationError) as failure:
        invoke(db)
    assert failure.value.code == "threshold_command_inconsistent"
    assert snapshot(db) == before


@pytest.mark.parametrize("changes", [
    {"expected_threshold_id": None}, {"expected_revision": None},
    {"expected_threshold_id": 0}, {"expected_revision": 0}, {"expected_revision": -1},
    {"kind": "initial_configuration"}, {"kind": "unknown"},
])
def test_expected_state_binding_constraints_reject_invalid_commands(db, changes):
    before = snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        update_intent(db, **changes)
    assert failure.value.orig.sqlstate == "23514"
    assert snapshot(db) == before


def test_cross_kind_database_key_uniqueness_prevents_duplicate_admission(db):
    invoke(db)
    before = snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        update_intent(db, key=db["key"])
    assert failure.value.orig.sqlstate == "23505"
    assert snapshot(db) == before


@pytest.mark.parametrize("changes", [
    {"evidence_version": 1}, {"evidence_version": 3},
    {"new_quantity": Decimal("12")}, {"new_unit": "kg"},
    {"outcome": "created", "previous_quantity": None, "previous_unit": None,
        "previous_revision": None, "new_revision": 1},
    {"previous_revision": 2, "new_revision": 3},
    {"previous_revision": None}, {"new_revision": None},
    {"new_revision": 1}, {"previous_quantity": None}, {"previous_unit": None},
    {"previous_quantity": Decimal("11")}, {"previous_unit": "kg"},
])
def test_future_event_shape_and_command_binding_reject_invalid_evidence(db, changes):
    original = invoke(db)
    command = update_intent(db, policy=original.threshold_id)
    before = snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        with db["engine"].begin() as c:
            c.execute(insert(InventoryThresholdConfigurationEvent).values(**event_values(db, original, command, **changes)))
    assert failure.value.orig.sqlstate == "23514"
    assert snapshot(db) == before


def test_update_event_must_reference_exact_expected_policy(db):
    original = invoke(db)
    command = update_intent(db)  # Bind a different, missing policy identity.
    before = snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        with db["engine"].begin() as c:
            c.execute(insert(InventoryThresholdConfigurationEvent).values(**event_values(db, original, command)))
    assert failure.value.orig.sqlstate == "23514"
    assert snapshot(db) == before


def test_initial_command_cannot_claim_updated_event(db):
    original = invoke(db)
    value = initial_request(db, idempotency_key=uuid4(), threshold_quantity=Decimal("11"))
    with db["engine"].begin() as c:
        command = dict(c.execute(insert(InventoryThresholdCommand).values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"],
            requested_ingredient_id=db["ingredient"], idempotency_key=value.idempotency_key,
            request_fingerprint=threshold_configuration_request_fingerprint(db["restaurant"], db["actor"], value),
            version=1, kind="initial_configuration", threshold_quantity=value.threshold_quantity, unit=value.unit)
            .returning(*InventoryThresholdCommand.__table__.c)).mappings().one())
    before = snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        with db["engine"].begin() as c:
            c.execute(insert(InventoryThresholdConfigurationEvent).values(**event_values(
                db, original, command, previous_revision=1, new_revision=2)))
    assert failure.value.orig.sqlstate == "23514"
    assert snapshot(db) == before


def test_fixture_sql_can_represent_updated_evidence_without_implementing_executor(db):
    original = invoke(db)
    command = update_intent(db, policy=original.threshold_id)
    before = snapshot(db)
    with db["engine"].begin() as c:
        c.execute(update(InventoryThreshold).where(InventoryThreshold.id == original.threshold_id)
            .values(threshold_quantity=Decimal("11"), revision=2))
        c.execute(insert(InventoryThresholdConfigurationEvent).values(**event_values(db, original, command)))
    after = snapshot(db)
    for name in before.keys() - {"inventory_thresholds", "inventory_threshold_configuration_events"}:
        assert after[name] == before[name]
    # Old creation replays original evidence, never the live changed quantity.
    assert invoke(db) == original
    assert snapshot(db) == after
    stored = rows(db, InventoryThresholdConfigurationEvent)[-1]
    assert (stored["previous_revision"], stored["new_revision"], stored["outcome"]) == (1, 2, "updated")
    assert rows(db, InventoryThreshold)[0]["threshold_quantity"] == Decimal("11")


def test_same_value_initial_command_at_max_revision_records_no_increment(db):
    original = invoke(db)
    with db["engine"].begin() as c:
        c.execute(update(InventoryThreshold).values(revision=2147483647))
    before = rows(db, InventoryThreshold)
    result = invoke(db, initial_request(db, idempotency_key=uuid4()))
    audit = next(row for row in rows(db, InventoryThresholdConfigurationEvent) if row["id"] == result.event_id)
    assert audit["previous_revision"] == audit["new_revision"] == 2147483647
    assert result.outcome == "unchanged" and rows(db, InventoryThreshold) == before
    assert invoke(db) == original


def test_exhausted_changed_revision_fails_constraint_without_integer_overflow(db):
    original = invoke(db)
    command = update_intent(db, policy=original.threshold_id, revision=2147483647)
    before = snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        with db["engine"].begin() as c:
            c.execute(insert(InventoryThresholdConfigurationEvent).values(**event_values(
                db, original, command, new_revision=2147483647)))
    assert failure.value.orig.sqlstate == "23514"
    assert snapshot(db) == before


@pytest.mark.parametrize("model", [InventoryThresholdCommand, InventoryThresholdConfigurationEvent])
@pytest.mark.parametrize("mutation", ["update", "delete"])
def test_new_evidence_retains_existing_immutability_guards(db, model, mutation):
    original = invoke(db)
    update_intent(db, policy=original.threshold_id)
    before = snapshot(db)
    with pytest.raises(DBAPIError) as failure:
        with db["engine"].begin() as c:
            statement = update(model).values(unit="grams") if mutation == "update" and model is InventoryThresholdCommand else (
                update(model).values(new_unit="grams") if mutation == "update" else model.__table__.delete())
            c.execute(statement)
    assert failure.value.orig.sqlstate == "55000"
    assert snapshot(db) == before


def test_downgrade_waits_for_uncommitted_update_admission_then_refuses(db):
    value = InventoryThresholdUpdateRequest(ingredient_id=db["ingredient"],
        idempotency_key=uuid4(), threshold_quantity=Decimal("11"), unit="grams",
        expected_threshold_id=2147483647, expected_revision=1)
    def downgrade():
        with db["engine"].connect() as c:
            transaction = c.begin()
            try:
                with Operations.context(MigrationContext.configure(c)):
                    module().downgrade()
            except DBAPIError as error:
                return error.orig.sqlstate
            finally:
                transaction.rollback()
        return "unexpected_success"
    with db["engine"].connect() as c:
        transaction = c.begin()
        c.execute(insert(InventoryThresholdCommand).values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"],
            requested_ingredient_id=value.ingredient_id, idempotency_key=value.idempotency_key,
            request_fingerprint=threshold_update_request_fingerprint(db["restaurant"], db["actor"], value),
            version=1, kind="threshold_update", threshold_quantity=value.threshold_quantity, unit=value.unit,
            expected_threshold_id=value.expected_threshold_id, expected_revision=value.expected_revision))
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(downgrade)
            try:
                wait_for_database_lock(db, "LOCK TABLE inventory_threshold_commands")
                assert not future.done()
            finally:
                transaction.commit()
            assert future.result(timeout=20) == "55000"
    assert len(rows(db, InventoryThresholdCommand)) == 1
    assert not rows(db, InventoryThresholdConfigurationEvent)
    with db["engine"].connect() as c:
        assert c.scalar(text("SELECT version_num FROM alembic_version")) == HEAD
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []


def initial_intent(db, ingredient=None):
    value = initial_request(db, ingredient_id=ingredient or db["ingredient"], idempotency_key=uuid4())
    with db["engine"].begin() as c:
        return dict(c.execute(insert(InventoryThresholdCommand).values(
            restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"],
            requested_ingredient_id=value.ingredient_id, idempotency_key=value.idempotency_key,
            request_fingerprint=threshold_configuration_request_fingerprint(db["restaurant"], db["actor"], value),
            version=1, kind="initial_configuration", threshold_quantity=value.threshold_quantity, unit=value.unit)
            .returning(*InventoryThresholdCommand.__table__.c)).mappings().one())


@pytest.mark.parametrize("outcome", ["created", "unchanged"])
def test_insert_guard_independently_rejects_new_valid_legacy_shaped_evidence(db, outcome):
    original = invoke(db)
    command = initial_intent(db)
    values = event_values(db, original, command, outcome=outcome,
        evidence_version=1, previous_revision=None, new_revision=None,
        previous_quantity=None if outcome == "created" else Decimal("10"),
        previous_unit=None if outcome == "created" else "grams")
    before = snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        with db["engine"].begin() as c:
            c.execute(insert(InventoryThresholdConfigurationEvent).values(**values))
    assert failure.value.orig.sqlstate == "23514"
    assert failure.value.orig.diag.constraint_name == "ck_threshold_events_command_evidence"
    assert snapshot(db) == before


@pytest.mark.parametrize("parent", ["command", "policy"])
def test_uncommitted_parent_is_rejected_before_parent_commit(db, parent):
    original = invoke(db)
    command = initial_intent(db, db["ingredients"]["Chickpeas"]) if parent == "policy" else None
    with db["engine"].connect() as holder:
        transaction = holder.begin()
        if parent == "command":
            value = InventoryThresholdUpdateRequest(ingredient_id=db["ingredient"],
                idempotency_key=uuid4(), threshold_quantity=Decimal("11"), unit="grams",
                expected_threshold_id=original.threshold_id, expected_revision=1)
            command = dict(holder.execute(insert(InventoryThresholdCommand).values(
                restaurant_id=db["restaurant"], recorded_by_user_id=db["actor"],
                requested_ingredient_id=value.ingredient_id, idempotency_key=value.idempotency_key,
                request_fingerprint=threshold_update_request_fingerprint(db["restaurant"], db["actor"], value),
                version=1, kind="threshold_update", threshold_quantity=value.threshold_quantity, unit=value.unit,
                expected_threshold_id=value.expected_threshold_id, expected_revision=value.expected_revision)
                .returning(*InventoryThresholdCommand.__table__.c)).mappings().one())
            # If validation were skipped, the later FK could accept this after
            # parent commit despite the quantity not matching registered intent.
            values = event_values(db, original, command, new_quantity=Decimal("12"))
            expected_constraint = "fk_threshold_events_command_snapshot"
        else:
            policy = holder.scalar(insert(InventoryThreshold).values(
                restaurant_id=db["restaurant"], ingredient_id=db["ingredients"]["Chickpeas"],
                threshold_quantity=Decimal("10"), unit="grams").returning(InventoryThreshold.id))
            # The legacy shape itself passes CHECK; INSERT admission must not be
            # skipped merely because the scoped policy is not visible yet.
            values = event_values(db, original, command,
                ingredient_id=db["ingredients"]["Chickpeas"], threshold_id=policy,
                outcome="created", evidence_version=1,
                previous_quantity=None, previous_unit=None, previous_revision=None, new_revision=None)
            expected_constraint = "fk_threshold_events_scope_policy"
        def insert_event():
            try:
                with db["engine"].begin() as c:
                    c.execute(insert(InventoryThresholdConfigurationEvent).values(**values))
            except IntegrityError as error:
                return error.orig.sqlstate, error.orig.diag.constraint_name
            return "unexpected_success", None
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(insert_event)
            try:
                # Verify rejection before parent commit. This does not reproduce
                # the separate lookup-to-FK visibility change from source review.
                result = future.result(timeout=5)
            finally:
                transaction.commit()
            assert result == ("23503", expected_constraint)
    assert len(rows(db, InventoryThresholdConfigurationEvent)) == 1
    assert rows(db, InventoryThreshold)[0]["threshold_quantity"] == Decimal("10")
