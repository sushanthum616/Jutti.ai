"""Fresh scalar SQL mappings; the service owns both transactions."""
import hashlib

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.models import InventoryThreshold
from app.models.inventory_threshold_command import InventoryThresholdCommand
from app.models.inventory_threshold_configuration_event import InventoryThresholdConfigurationEvent
from app.repositories.inventory_opening import lock_opening_actor as lock_configuration_actor
from app.repositories.inventory_opening import lock_opening_ingredient as lock_configuration_ingredient


def configuration_advisory_lock_key(restaurant_id, key):
    payload = f"restropilot:inventory-threshold-configuration:v1:{restaurant_id}:{key}"
    return int.from_bytes(hashlib.sha256(payload.encode("utf-8")).digest()[:8], "big", signed=True)


def lock_command_key(session, restaurant_id, key):
    session.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {
        "lock_key": configuration_advisory_lock_key(restaurant_id, key),
    })


def get_registered_command(session, restaurant_id, key):
    return session.execute(select(InventoryThresholdCommand.__table__).where(
        InventoryThresholdCommand.restaurant_id == restaurant_id,
        InventoryThresholdCommand.idempotency_key == key,
    ).with_for_update(read=True)).mappings().one_or_none()


def insert_registered_command(session, **values):
    return session.execute(insert(InventoryThresholdCommand).values(**values)
                           .returning(*InventoryThresholdCommand.__table__.c)).mappings().one()


def get_configuration_event(session, command_id):
    return session.execute(select(InventoryThresholdConfigurationEvent.__table__).where(
        InventoryThresholdConfigurationEvent.command_id == command_id,
    ).with_for_update(read=True)).mappings().one_or_none()


def get_ingredient_thresholds(session, ingredient_id):
    return list(session.execute(select(InventoryThreshold.__table__).where(
        InventoryThreshold.ingredient_id == ingredient_id,
    ).order_by(InventoryThreshold.id).with_for_update(read=True)).mappings())


def insert_threshold(session, **values):
    return session.execute(insert(InventoryThreshold).values(**values)
                           .returning(*InventoryThreshold.__table__.c)).mappings().one()


def insert_configuration_event(session, **values):
    return session.execute(insert(InventoryThresholdConfigurationEvent).values(**values)
                           .returning(*InventoryThresholdConfigurationEvent.__table__.c)).mappings().one()
