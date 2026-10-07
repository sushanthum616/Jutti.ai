"""Internal threshold commands on an explicitly owned empty PostgreSQL scratch DB."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from ipaddress import ip_address
import os
from pathlib import Path
from threading import Barrier, Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, event, func, insert, inspect, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, DBAPIError, OperationalError
from sqlalchemy.orm import Session

from app.models import (Base, Ingredient, Inventory, InventoryThreshold, Restaurant, User,
    InventoryThresholdCommand, InventoryThresholdConfigurationEvent)
from app.seed import seed_demo
from app.schemas.inventory_threshold_configuration import InventoryThresholdConfigurationRequest
import app.services.inventory_threshold_configuration as service
from app.services.inventory_threshold_configuration import (
    InventoryThresholdConfigurationError, configure_inventory_threshold)
from app.services.inventory_low_stock import get_inventory_low_stock

HEAD = "9eaf31c8d742"
TRIGGERS = {
    "inventory_threshold_commands": "trg_threshold_commands_immutable",
    "inventory_threshold_configuration_events": "trg_threshold_events_immutable",
}


def guarded_url(raw):
    try:
        url = make_url(raw)
    except (ArgumentError, TypeError):
        raise ValueError("Invalid scratch target") from None
    if (url.drivername != "postgresql+psycopg" or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_") or url.query):
        raise ValueError("Unsafe scratch target")
    return url


def verify_peer(connection, unused_record):
    address = getattr(connection.info, "hostaddr", None)
    if not isinstance(address, str) or not ip_address(address).is_loopback:
        raise ValueError("Unverified scratch peer")


@pytest.mark.parametrize("raw", [None, "invalid", "postgresql://localhost/restropilot_seed_test_guard",
    "postgresql+psycopg://localhost/restropilot", "postgresql+psycopg://remote.example/restropilot_seed_test_guard",
    "postgresql+psycopg://localhost/restropilot_seed_test_guard?hostaddr=203.0.113.1"])
def test_configuration_fixture_refuses_unsafe_targets(raw):
    with pytest.raises(ValueError):
        guarded_url(raw)


@pytest.fixture
def db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local scratch PostgreSQL database.")
    try:
        url = guarded_url(raw)
    except ValueError:
        pytest.fail("Refusing unsafe database target", pytrace=False)
    assert ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))).get_current_head() == HEAD
    engine = create_engine(url, hide_parameters=True, connect_args={"options": "-c lock_timeout=8000 -c statement_timeout=15000"})
    event.listen(engine, "connect", verify_peer)
    owned = False
    try:
        with engine.connect() as c:
            assert c.scalar(text("SELECT current_database()")) == url.database
            assert c.scalar(text("SELECT version_num FROM alembic_version")) == HEAD
            assert set(inspect(c).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert len(Base.metadata.tables) == 17
            assert all(c.scalar(select(func.count()).select_from(t)) == 0 for t in Base.metadata.sorted_tables)
        owned = True
        with Session(engine) as s, s.begin():
            seed_demo(s)
        with engine.begin() as c:
            restaurant = c.scalar(select(Restaurant.id))
            actor = c.scalar(select(User.id))
            ingredients = dict(c.execute(select(Ingredient.name, Ingredient.id)).tuples().all())
            manager = c.scalar(insert(User).values(restaurant_id=restaurant, name="Synthetic threshold manager",
                email="threshold-manager@example.test", role="manager", is_active=True).returning(User.id))
            foreign = c.scalar(insert(Restaurant).values(name="Synthetic foreign threshold scope", currency="USD", timezone="UTC").returning(Restaurant.id))
            foreign_actor = c.scalar(insert(User).values(restaurant_id=foreign,name="Synthetic foreign owner",
                email="threshold-foreign@example.test",role="owner",is_active=True).returning(User.id))
            foreign_ingredient = c.scalar(insert(Ingredient).values(restaurant_id=foreign,name="Foreign ingredient",
                unit="grams",unit_cost=Decimal("1"),is_active=True).returning(Ingredient.id))
        yield dict(engine=engine, restaurant=restaurant, actor=actor, manager=manager,
            ingredients=ingredients, ingredient=ingredients["Rice"], foreign=foreign,
            foreign_actor=foreign_actor, foreign_ingredient=foreign_ingredient, key=uuid4())
    finally:
        if owned:
            # Test-only exception: exact named guards in this verified owned DB.
            # FK enforcement stays active; trigger restoration is transactional.
            with engine.begin() as c:
                assert c.scalar(text("SELECT current_database()")) == url.database
                assert c.scalar(text("SELECT version_num FROM alembic_version")) == HEAD
                for table, trigger in TRIGGERS.items():
                    c.exec_driver_sql(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}")
                for table in reversed(Base.metadata.sorted_tables):
                    c.execute(delete(table))
                for table, trigger in TRIGGERS.items():
                    c.exec_driver_sql(f"ALTER TABLE {table} ENABLE TRIGGER {trigger}")
            with engine.connect() as c:
                assert all(c.scalar(select(func.count()).select_from(t)) == 0 for t in Base.metadata.sorted_tables)
                assert c.scalar(text("SELECT count(*) FROM pg_trigger WHERE tgname IN ('trg_threshold_commands_immutable','trg_threshold_events_immutable') AND tgenabled='O'")) == 2
        engine.dispose()


def request(db, **changes):
    return InventoryThresholdConfigurationRequest(ingredient_id=db["ingredient"],
        idempotency_key=db["key"], threshold_quantity=Decimal("10"), unit="grams").model_copy(update=changes)


def invoke(db, value=None, actor=None, session=None):
    args = (db["restaurant"], db["actor"] if actor is None else actor, value or request(db))
    if session is not None:
        return configure_inventory_threshold(session, *args)
    with Session(db["engine"]) as s:
        return configure_inventory_threshold(s, *args)


def rows(db, model):
    with db["engine"].connect() as c:
        return [dict(r) for r in c.execute(select(model.__table__).order_by(model.id)).mappings()]


def snapshot(db):
    with db["engine"].connect() as c:
        return {table.name: list(c.execute(select(table).order_by(table.c.id)).tuples()) for table in Base.metadata.sorted_tables}


def reject(db, code, action):
    with pytest.raises(InventoryThresholdConfigurationError) as error:
        action()
    assert error.value.code == code
    assert str(error.value) == code and error.value.__cause__ is None


def test_initial_configuration_records_full_evidence_and_preserves_stock(db):
    before = snapshot(db)
    result = invoke(db)
    assert result.outcome == "created"
    commands, events, policies = rows(db, InventoryThresholdCommand), rows(db, InventoryThresholdConfigurationEvent), rows(db, InventoryThreshold)
    assert len(commands) == len(events) == len(policies) == 1
    command, audit, policy = commands[0], events[0], policies[0]
    assert command["requested_ingredient_id"] == result.ingredient_id == db["ingredient"]
    assert command["recorded_by_user_id"] == audit["recorded_by_user_id"] == result.recorded_by_user_id == db["actor"]
    assert command["idempotency_key"] == result.idempotency_key == db["key"]
    assert command["id"] == result.command_id == audit["command_id"]
    assert audit["id"] == result.event_id and audit["threshold_id"] == result.threshold_id == policy["id"]
    assert audit["previous_quantity"] is audit["previous_unit"] is None
    assert audit["new_quantity"] == command["threshold_quantity"] == policy["threshold_quantity"] == Decimal("10")
    assert audit["new_unit"] == policy["unit"] == "grams"
    assert result.registered_at == command["registered_at"] and result.configured_at == audit["configured_at"]
    assert result.registered_at.utcoffset() is not None and result.configured_at.utcoffset() is not None
    assert result.model_dump(mode="json")["threshold_quantity"] == "10.0000"
    after = snapshot(db)
    for name in before.keys() - {"inventory_thresholds", *TRIGGERS}:
        assert after[name] == before[name]


def test_lost_response_and_many_retries_return_original_with_no_duplicate_evidence(db):
    original = invoke(db)
    before = snapshot(db)
    statements = []
    def capture(conn, cursor, statement, params, context, many):
        statements.append(statement.lower().lstrip())
    event.listen(db["engine"], "before_cursor_execute", capture)
    try:
        for _ in range(12):
            assert invoke(db) == original
    finally:
        event.remove(db["engine"], "before_cursor_execute", capture)
    assert snapshot(db) == before
    assert not any(s.startswith(("insert", "update", "delete")) for s in statements)


@pytest.mark.parametrize("change", ["quantity", "unit", "ingredient", "actor"])
def test_successful_key_changed_input_conflicts(db, change):
    invoke(db)
    before = snapshot(db)
    value = request(db)
    actor = None
    if change == "quantity":value = request(db, threshold_quantity=Decimal("11"))
    elif change == "unit":value = request(db, unit="Gram")
    elif change == "ingredient":value = request(db, ingredient_id=db["ingredients"]["Chickpeas"])
    else:actor = db["manager"]
    reject(db, "idempotency_conflict", lambda: invoke(db, value, actor=actor))
    assert snapshot(db) == before


@pytest.mark.parametrize("quantity", [Decimal("10.0"), Decimal("10.00000"), "10.0000"])
def test_equivalent_numeric_input_replays_original(db, quantity):
    original = invoke(db)
    assert invoke(db, request(db, threshold_quantity=quantity)) == original


@pytest.mark.parametrize("case,code", [("inactive", "ingredient_inactive"),("missing", "ingredient_not_found"),
    ("foreign", "ingredient_not_found"),("unit", "unit_mismatch")])
def test_rejected_domain_execution_retains_binding_and_changed_input_conflicts(db, case, code):
    value = request(db)
    if case == "inactive":
        with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(is_active=False))
    elif case == "missing":value = request(db, ingredient_id=2147483647)
    elif case == "foreign":value = request(db, ingredient_id=db["foreign_ingredient"])
    else:value = request(db, unit="kg")
    reject(db, code, lambda: invoke(db,value))
    assert len(rows(db,InventoryThresholdCommand)) == 1
    assert rows(db,InventoryThresholdConfigurationEvent) == rows(db,InventoryThreshold) == []
    reject(db,"idempotency_conflict",lambda:invoke(db,value.model_copy(update={"threshold_quantity":Decimal("12")})))


def test_reactivation_retries_registered_command_and_retains_existing_policy(db):
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(is_active=False))
    reject(db,"ingredient_inactive",lambda:invoke(db))
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(is_active=True))
    original = invoke(db)
    policies = rows(db,InventoryThreshold)
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(is_active=False))
    assert rows(db,InventoryThreshold) == policies
    assert invoke(db) == original
    reject(db,"ingredient_inactive",lambda:invoke(db,request(db,idempotency_key=uuid4())))
    with Session(db["engine"]) as s:
        item = next(i for i in get_inventory_low_stock(s,db["restaurant"]).ingredients if i.ingredient_id==db["ingredient"])
        assert item.status == "inactive" and item.threshold_quantity == Decimal("10")
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(is_active=True))
    with Session(db["engine"]) as s:
        item = next(i for i in get_inventory_low_stock(s,db["restaurant"]).ingredients if i.ingredient_id==db["ingredient"])
        assert item.status == "above_threshold"
    assert rows(db,InventoryThreshold) == policies


@pytest.mark.parametrize("change", ["unit", "policy"])
def test_history_replay_does_not_restore_current_policy_or_require_current_unit(db, change):
    original = invoke(db)
    with db["engine"].begin() as c:
        if change=="unit":c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(unit="kg"))
        else:c.execute(update(InventoryThreshold).values(threshold_quantity=Decimal("11")))
    before = snapshot(db)
    assert invoke(db) == original
    assert snapshot(db) == before


def test_new_key_same_value_records_unchanged_command_and_previous_value(db):
    created = invoke(db)
    value = request(db,idempotency_key=uuid4())
    result = invoke(db,value,actor=db["manager"])
    assert result.outcome=="unchanged" and result.threshold_id==created.threshold_id
    assert result.command_id!=created.command_id and result.event_id!=created.event_id
    audit = rows(db,InventoryThresholdConfigurationEvent)[1]
    assert audit["previous_quantity"]==audit["new_quantity"]==Decimal("10")
    assert audit["previous_unit"]==audit["new_unit"]=="grams"
    assert invoke(db,value,actor=db["manager"]) == result
    assert len(rows(db,InventoryThresholdCommand)) == len(rows(db,InventoryThresholdConfigurationEvent)) == 2
    assert len(rows(db,InventoryThreshold)) == 1


def test_different_key_different_value_rejects_replacement_but_keeps_registration(db):
    invoke(db)
    policy = rows(db,InventoryThreshold)
    reject(db,"threshold_already_configured",lambda:invoke(db,request(db,idempotency_key=uuid4(),threshold_quantity=Decimal("11"))))
    assert rows(db,InventoryThreshold)==policy
    assert len(rows(db,InventoryThresholdCommand))==2 and len(rows(db,InventoryThresholdConfigurationEvent))==1


@pytest.mark.parametrize("replay", [False,True])
@pytest.mark.parametrize("case", ["inactive","staff","foreign","missing"])
def test_ineligible_actor_cannot_register_or_replay(db,replay,case):
    if replay:invoke(db)
    actor=db["actor"]
    with db["engine"].begin() as c:
        if case=="inactive":c.execute(update(User).where(User.id==actor).values(is_active=False))
        elif case=="staff":c.execute(update(User).where(User.id==actor).values(role="staff"))
        elif case=="foreign":actor=db["foreign_actor"]
        else:actor=2147483647
    before=snapshot(db)
    reject(db,"actor_not_eligible",lambda:invoke(db,actor=actor))
    assert snapshot(db)==before


def test_actor_revocation_between_registration_and_execution_rejects(db,monkeypatch):
    original=service.lock_configuration_actor
    calls=0
    def second_phase(session,actor):
        nonlocal calls
        calls+=1
        if calls==2:
            with db["engine"].begin() as c:c.execute(update(User).where(User.id==actor).values(is_active=False))
        return original(session,actor)
    monkeypatch.setattr(service,"lock_configuration_actor",second_phase)
    reject(db,"actor_not_eligible",lambda:invoke(db))
    assert len(rows(db,InventoryThresholdCommand))==1
    assert rows(db,InventoryThreshold)==rows(db,InventoryThresholdConfigurationEvent)==[]


def test_execution_failure_rolls_back_policy_and_success_evidence_but_keeps_key(db,monkeypatch):
    original=service.insert_configuration_event
    def fail(*args,**kwargs):raise OperationalError("synthetic",{},Exception("Synthetic failure"))
    monkeypatch.setattr(service,"insert_configuration_event",fail)
    with pytest.raises(InventoryThresholdConfigurationError):invoke(db)
    assert len(rows(db,InventoryThresholdCommand))==1
    assert rows(db,InventoryThreshold)==rows(db,InventoryThresholdConfigurationEvent)==[]
    monkeypatch.setattr(service,"insert_configuration_event",original)
    assert invoke(db).outcome=="created"
    assert len(rows(db,InventoryThresholdCommand))==len(rows(db,InventoryThresholdConfigurationEvent))==1


@pytest.mark.parametrize("phase",[1,2])
@pytest.mark.parametrize("timing",["before_commit","after_commit"])
def test_uncertain_commit_is_resolved_by_same_key_fresh_invocation(db,phase,timing):
    completed=0
    with Session(db["engine"]) as s:
        def failure(session):
            nonlocal completed
            completed+=1
            if completed==phase:raise OperationalError("synthetic commit",{},Exception("Synthetic connection loss"))
        event.listen(s,timing,failure)
        with pytest.raises(InventoryThresholdConfigurationError) as failure:invoke(db,session=s)
        assert failure.value.code=="commit_outcome_unknown"
        assert failure.value.phase==("registration" if phase==1 else "execution")
    original_events=rows(db,InventoryThresholdConfigurationEvent)
    result=invoke(db)
    assert len(rows(db,InventoryThresholdCommand))==len(rows(db,InventoryThresholdConfigurationEvent))==len(rows(db,InventoryThreshold))==1
    if original_events:assert result.event_id==original_events[0]["id"] and result.configured_at==original_events[0]["configured_at"]


@pytest.mark.parametrize("model",[InventoryThresholdCommand,InventoryThresholdConfigurationEvent])
@pytest.mark.parametrize("operation",["update","delete"])
def test_registered_and_success_evidence_reject_update_and_delete(db,model,operation):
    invoke(db)
    before=snapshot(db)
    with pytest.raises(DBAPIError) as failure:
        with db["engine"].begin() as c:
            c.execute(update(model).values(recorded_by_user_id=db["manager"]) if operation=="update" else delete(model))
    assert failure.value.orig.sqlstate=="55000"
    assert snapshot(db)==before


def race(db,values,actors=None):
    barrier=Barrier(2)
    def attempt(index):
        barrier.wait(timeout=10)
        try:return invoke(db,values[index],actor=None if actors is None else actors[index])
        except InventoryThresholdConfigurationError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(attempt,i) for i in range(2)]
        return [f.result(timeout=30) for f in futures]


def test_concurrent_matching_command_has_one_success_and_original_replay(db):
    results=race(db,[request(db),request(db)])
    assert results[0]==results[1] and results[0].outcome=="created"
    assert len(rows(db,InventoryThresholdCommand))==len(rows(db,InventoryThresholdConfigurationEvent))==len(rows(db,InventoryThreshold))==1


@pytest.mark.parametrize("change",["quantity","ingredient","actor"])
def test_concurrent_same_key_changed_input_has_exactly_one_winner(db,change):
    second=request(db,threshold_quantity=Decimal("11")) if change=="quantity" else request(db)
    if change=="ingredient":second=request(db,ingredient_id=db["ingredients"]["Chickpeas"])
    actors=[db["actor"],db["manager"]] if change=="actor" else None
    results=race(db,[request(db),second],actors)
    assert sum(result=="idempotency_conflict" for result in results)==1
    assert len(rows(db,InventoryThresholdCommand))==len(rows(db,InventoryThresholdConfigurationEvent))==len(rows(db,InventoryThreshold))==1


@pytest.mark.parametrize("different",[False,True])
def test_concurrent_different_keys_serialize_same_ingredient(db,different):
    second=request(db,idempotency_key=uuid4(),threshold_quantity=Decimal("11" if different else "10"))
    results=race(db,[request(db),second],[db["actor"],db["manager"]])
    assert len(rows(db,InventoryThresholdCommand))==2 and len(rows(db,InventoryThreshold))==1
    if different:
        assert sum(result=="threshold_already_configured" for result in results)==1
        assert len(rows(db,InventoryThresholdConfigurationEvent))==1
    else:
        assert sorted(result.outcome for result in results)==["created","unchanged"]
        assert len(rows(db,InventoryThresholdConfigurationEvent))==2


def test_missing_balance_does_not_initialize_stock(db):
    with db["engine"].begin() as c:c.execute(delete(Inventory).where(Inventory.ingredient_id==db["ingredient"]))
    before=snapshot(db)
    invoke(db)
    after=snapshot(db)
    for name in before.keys()-{"inventory_thresholds",*TRIGGERS}:assert after[name]==before[name]
    with Session(db["engine"]) as s:
        item=next(i for i in get_inventory_low_stock(s,db["restaurant"]).ingredients if i.ingredient_id==db["ingredient"])
        assert item.status=="unknown_stock" and item.threshold_quantity==Decimal("10")


def test_inclusive_zero_boundary_uses_preserved_exact_threshold(db):
    with db["engine"].begin() as c:c.execute(update(Inventory).where(Inventory.ingredient_id==db["ingredient"]).values(quantity_on_hand=Decimal("0")))
    invoke(db,request(db,threshold_quantity=Decimal("-0.0000")))
    with Session(db["engine"]) as s:
        item=next(i for i in get_inventory_low_stock(s,db["restaurant"]).ingredients if i.ingredient_id==db["ingredient"])
        assert item.status=="low_stock" and item.threshold_quantity==Decimal("0")


@pytest.mark.parametrize("case", ["fingerprint", "registered_at", "version", "unit", "quantity"])
def test_corrupt_registry_is_rejected_before_incoming_input_conflict(db, monkeypatch, case):
    invoke(db)
    original=service.get_registered_command
    def corrupt(*args):
        row=dict(original(*args))
        row.update({"fingerprint":{"request_fingerprint":"0"*64},"registered_at":{"registered_at":1},
            "version":{"version":True},"unit":{"unit":" "},"quantity":{"threshold_quantity":Decimal("NaN")}}[case])
        return row
    monkeypatch.setattr(service,"get_registered_command",corrupt)
    before=snapshot(db)
    reject(db,"threshold_command_inconsistent",lambda:invoke(db,request(db,threshold_quantity=Decimal("11"))))
    assert snapshot(db)==before


@pytest.mark.parametrize("case", ["timestamp", "new_value", "outcome", "paired_previous", "identity"])
def test_corrupt_success_evidence_never_fabricates_replay(db,monkeypatch,case):
    invoke(db)
    original=service.get_configuration_event
    def corrupt(*args):
        row=dict(original(*args))
        row.update({"timestamp":{"configured_at":1},"new_value":{"new_quantity":Decimal("11")},
            "outcome":{"outcome":"updated"},"paired_previous":{"previous_quantity":Decimal("10")},
            "identity":{"ingredient_id":db["ingredients"]["Chickpeas"]}}[case])
        return row
    monkeypatch.setattr(service,"get_configuration_event",corrupt)
    before=snapshot(db)
    reject(db,"threshold_command_inconsistent",lambda:invoke(db))
    assert snapshot(db)==before


def test_malformed_stored_ingredient_unit_rejects_even_without_policy(db):
    with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(unit=" "))
    reject(db,"threshold_state_inconsistent",lambda:invoke(db))
    assert len(rows(db,InventoryThresholdCommand))==1
    assert rows(db,InventoryThreshold)==rows(db,InventoryThresholdConfigurationEvent)==[]


def test_policy_unit_corruption_rejects_fresh_key_without_repair(db):
    invoke(db)
    with db["engine"].begin() as c:c.execute(update(InventoryThreshold).values(unit="kg"))
    before=rows(db,InventoryThreshold)
    reject(db,"threshold_state_inconsistent",lambda:invoke(db,request(db,idempotency_key=uuid4())))
    assert rows(db,InventoryThreshold)==before
    assert len(rows(db,InventoryThresholdCommand))==2 and len(rows(db,InventoryThresholdConfigurationEvent))==1


def test_migration_roundtrip_in_owned_scratch_preserves_existing_business_rows(db):
    from alembic.operations import Operations
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    original=invoke(db)
    before=snapshot(db)
    with db["engine"].connect() as c:
        transaction=c.begin()
        try:
            cfg=Config(str(Path(__file__).resolve().parents[1]/"alembic.ini"))
            module=ScriptDirectory.from_config(cfg).get_revision(HEAD).module
            with Operations.context(MigrationContext.configure(c)):
                module.downgrade()
            assert c.execute(text("UPDATE alembic_version SET version_num=:parent WHERE version_num=:head"),{
                "parent":"66026180a7bf","head":HEAD}).rowcount==1
            assert c.scalar(text("SELECT version_num FROM alembic_version"))=="66026180a7bf"
            assert not set(TRIGGERS)&set(inspect(c).get_table_names())
            for name,values in before.items():
                if name not in TRIGGERS:
                    assert list(c.execute(select(Base.metadata.tables[name]).order_by(Base.metadata.tables[name].c.id)).tuples())==values
            with Operations.context(MigrationContext.configure(c)):
                module.upgrade()
            assert c.execute(text("UPDATE alembic_version SET version_num=:head WHERE version_num=:parent"),{
                "parent":"66026180a7bf","head":HEAD}).rowcount==1
            assert c.scalar(text("SELECT version_num FROM alembic_version"))==HEAD
            assert set(inspect(c).get_table_names())==set(Base.metadata.tables)|{"alembic_version"}
            assert not compare_metadata(MigrationContext.configure(c,opts={"compare_type":True,"compare_server_default":True}),Base.metadata)
            assert c.scalar(text("SELECT count(*) FROM pg_trigger WHERE tgname IN ('trg_threshold_commands_immutable','trg_threshold_events_immutable') AND tgenabled='O'"))==2
        finally:
            transaction.rollback()
    # The intentional isolated downgrade discards new audit tables; rollback
    # restores them. No downgrade is applied to development or shared databases.
    assert snapshot(db)==before
    assert invoke(db)==original


@pytest.mark.parametrize("case,sqlstate",[("version","23514"),("kind","23514"),
    ("fingerprint","23514"),("quantity","23514"),("unit","23514"),("duplicate_key","23505")])
def test_database_command_insert_guards_are_independent(db,case,sqlstate):
    from sqlalchemy.exc import IntegrityError
    invoke(db)
    saved=rows(db,InventoryThresholdCommand)[0]
    values={k:v for k,v in saved.items() if k not in {"id","registered_at"}}
    values["idempotency_key"]=uuid4()
    values.update({"version":{"version":2},"kind":{"kind":"update"},"fingerprint":{"request_fingerprint":"g"*64},
        "quantity":{"threshold_quantity":Decimal("NaN")},"unit":{"unit":" "},
        "duplicate_key":{"idempotency_key":saved["idempotency_key"]}}[case])
    before=snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        with db["engine"].begin() as c:c.execute(insert(InventoryThresholdCommand).values(**values))
    assert failure.value.orig.sqlstate==sqlstate
    assert snapshot(db)==before


@pytest.mark.parametrize("case,sqlstate",[("created_previous","23514"),("unchanged_partial","23514"),
    ("unchanged_nulls","23514"),("unchanged_different","23514"),("actor_scope","23503"),
    ("ingredient_scope","23503"),("policy_scope","23503"),("duplicate_event","23505")])
def test_database_audit_insert_guards_are_independent(db,case,sqlstate):
    from sqlalchemy.exc import IntegrityError
    invoke(db)
    registry=rows(db,InventoryThresholdCommand)[0]
    audit=rows(db,InventoryThresholdConfigurationEvent)[0]
    values={k:v for k,v in audit.items() if k not in {"id","configured_at"}}
    with db["engine"].begin() as c:
        if case!="duplicate_event":
            command_values={k:v for k,v in registry.items() if k not in {"id","registered_at"}}
            command_values["idempotency_key"]=uuid4()
            values["command_id"]=c.scalar(insert(InventoryThresholdCommand).values(**command_values).returning(InventoryThresholdCommand.id))
        if case=="policy_scope":
            other=c.scalar(insert(InventoryThreshold).values(restaurant_id=db["restaurant"],
                ingredient_id=db["ingredients"]["Chickpeas"],threshold_quantity=Decimal("10"),unit="grams").returning(InventoryThreshold.id))
            values["threshold_id"]=other
    values.update({"created_previous":{"previous_quantity":Decimal("10"),"previous_unit":"grams"},
        "unchanged_partial":{"outcome":"unchanged","previous_quantity":Decimal("10"),"previous_unit":None},
        "unchanged_nulls":{"outcome":"unchanged"},
        "unchanged_different":{"outcome":"unchanged","previous_quantity":Decimal("11"),"previous_unit":"grams"},
        "actor_scope":{"recorded_by_user_id":db["manager"]},
        "ingredient_scope":{"ingredient_id":db["ingredients"]["Chickpeas"]},
        "policy_scope":{},"duplicate_event":{}}[case])
    before=snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        with db["engine"].begin() as c:c.execute(insert(InventoryThresholdConfigurationEvent).values(**values))
    assert failure.value.orig.sqlstate==sqlstate
    assert snapshot(db)==before


@pytest.mark.parametrize("model,key",[(User,"actor"),(Ingredient,"ingredient"),(InventoryThreshold,"threshold")])
def test_referenced_parents_restrict_deletion(db,model,key):
    from sqlalchemy.exc import IntegrityError
    result=invoke(db)
    identifier=result.threshold_id if key=="threshold" else db[key]
    before=snapshot(db)
    with pytest.raises(IntegrityError) as failure:
        with db["engine"].begin() as c:c.execute(delete(model).where(model.id==identifier))
    assert failure.value.orig.sqlstate=="23503"
    # Other seeded dependencies can also restrict user/ingredient deletion.
    # The policy parent specifically proves the new audit-history reference.
    if model is InventoryThreshold:
        assert failure.value.orig.diag.constraint_name=="fk_threshold_events_scope_policy"
    assert snapshot(db)==before


def wait_for_database_lock(db,query):
    deadline=monotonic()+10
    while monotonic()<deadline:
        with db["engine"].connect() as c:
            if c.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND wait_event_type='Lock' AND query ILIKE :query)"),{"query":"%"+query+"%"}):return
        sleep(0.02)
    pytest.fail("Expected owned database lock waiter was not observed")


def test_same_key_waiter_sees_committed_binding_after_advisory_wait(db,monkeypatch):
    held=Event();release=Event()
    original=service.insert_registered_command
    def hold(*args,**kwargs):
        row=original(*args,**kwargs)
        held.set()
        assert release.wait(15)
        return row
    monkeypatch.setattr(service,"insert_registered_command",hold)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(invoke,db)
        try:
            assert held.wait(10)
            second=pool.submit(invoke,db)
            wait_for_database_lock(db,"pg_advisory_xact_lock")
            assert not second.done()
        finally:release.set()
        results=[first.result(timeout=20),second.result(timeout=20)]
    assert results[0]==results[1]
    assert len(rows(db,InventoryThresholdCommand))==len(rows(db,InventoryThresholdConfigurationEvent))==1


def test_actor_deactivation_waits_for_execution_share_lock(db,monkeypatch):
    held=Event();release=Event()
    original=service.get_configuration_event
    def hold(*args,**kwargs):
        result=original(*args,**kwargs)
        if result is None:
            held.set();assert release.wait(15)
        return result
    monkeypatch.setattr(service,"get_configuration_event",hold)
    def deactivate():
        with db["engine"].begin() as c:c.execute(update(User).where(User.id==db["actor"]).values(is_active=False))
    with ThreadPoolExecutor(max_workers=2) as pool:
        execution=pool.submit(invoke,db)
        try:
            assert held.wait(10)
            change=pool.submit(deactivate)
            wait_for_database_lock(db,"UPDATE users")
            assert not change.done()
        finally:release.set()
        result=execution.result(timeout=20);change.result(timeout=20)
    assert result.outcome=="created"
    reject(db,"actor_not_eligible",lambda:invoke(db))
    assert len(rows(db,InventoryThresholdConfigurationEvent))==1


@pytest.mark.parametrize("change",["activity","unit"])
def test_ingredient_mutation_waits_for_execution_parent_lock(db,monkeypatch,change):
    held=Event();release=Event()
    original=service.lock_configuration_ingredient
    def hold(*args,**kwargs):
        row=original(*args,**kwargs)
        held.set();assert release.wait(15)
        return row
    monkeypatch.setattr(service,"lock_configuration_ingredient",hold)
    def mutate():
        with db["engine"].begin() as c:c.execute(update(Ingredient).where(Ingredient.id==db["ingredient"]).values(**({"is_active":False} if change=="activity" else {"unit":"kg"})))
    with ThreadPoolExecutor(max_workers=2) as pool:
        execution=pool.submit(invoke,db)
        try:
            assert held.wait(10)
            change_future=pool.submit(mutate)
            wait_for_database_lock(db,"UPDATE ingredients")
            assert not change_future.done()
        finally:release.set()
        result=execution.result(timeout=20);change_future.result(timeout=20)
    assert result.outcome=="created" and rows(db,InventoryThreshold)[0]["unit"]=="grams"
    assert invoke(db)==result


def test_direct_policy_update_waits_for_existing_policy_share_lock(db,monkeypatch):
    invoke(db)
    held=Event();release=Event()
    original=service.get_ingredient_thresholds
    def hold(*args,**kwargs):
        result=original(*args,**kwargs)
        held.set();assert release.wait(15)
        return result
    monkeypatch.setattr(service,"get_ingredient_thresholds",hold)
    value=request(db,idempotency_key=uuid4())
    def mutate():
        with db["engine"].begin() as c:c.execute(update(InventoryThreshold).values(threshold_quantity=Decimal("11")))
    with ThreadPoolExecutor(max_workers=2) as pool:
        execution=pool.submit(invoke,db,value)
        try:
            assert held.wait(10)
            change=pool.submit(mutate)
            wait_for_database_lock(db,"UPDATE inventory_thresholds")
            assert not change.done()
        finally:release.set()
        result=execution.result(timeout=20);change.result(timeout=20)
    assert result.outcome=="unchanged" and result.threshold_quantity==Decimal("10")
    assert rows(db,InventoryThreshold)[0]["threshold_quantity"]==Decimal("11")
    assert invoke(db,value)==result
