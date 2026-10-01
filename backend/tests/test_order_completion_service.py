"""Completion fingerprint and session guards, without a database."""

from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.schemas import OrderCompletionRequest
from app.services.order_completion import (
    OrderCompletionError, completion_request_fingerprint, record_order_completion,
)


@pytest.fixture
def value():
    return OrderCompletionRequest(order_id=1,idempotency_key=uuid4(),reason="Reviewed completion")


def test_fingerprint_excludes_retry_key_and_binds_context(value):
    first=completion_request_fingerprint(1,2,value)
    assert len(first)==64 and all(c in "0123456789abcdef" for c in first)
    assert completion_request_fingerprint(1,2,value.model_copy(update={"idempotency_key":str(uuid4()).upper()}))==first
    assert completion_request_fingerprint(2,2,value)!=first
    assert completion_request_fingerprint(1,3,value)!=first


@pytest.mark.parametrize("change",[{"order_id":2},{"reason":"Reviewed completion "}])
def test_fingerprint_binds_exact_request(value,change):
    assert completion_request_fingerprint(1,2,value)!=completion_request_fingerprint(1,2,value.model_copy(update=change))


@pytest.mark.parametrize("bad",[True,"1",1.0,0,-1,2147483648,None])
@pytest.mark.parametrize("field",["restaurant","actor","order"])
def test_invalid_context_and_constructed_request_fail(value,bad,field):
    with pytest.raises(ValidationError):
        completion_request_fingerprint(bad if field=="restaurant" else 1,
            bad if field=="actor" else 2,value.model_copy(update={"order_id":bad}) if field=="order" else value)


def test_non_postgres_bind_rejects_without_connection(value):
    engine=create_engine("sqlite://");calls=[]
    event.listen(engine,"connect",lambda *a:calls.append(True))
    try:
        with Session(engine) as s:
            with pytest.raises(OrderCompletionError,match="postgresql_required"):
                record_order_completion(s,1,2,value)
        assert not calls
    finally:engine.dispose()


@pytest.mark.parametrize("sqlstate,expected", [
    ("40P01","transaction_retry_required"), ("40001","transaction_retry_required"),
    ("55P03","transaction_retry_required"), ("23503","database_error"),
])
def test_database_errors_expose_only_safe_codes(value,monkeypatch,sqlstate,expected):
    from sqlalchemy.exc import OperationalError
    import app.services.order_completion as service
    class DatabaseFailure(Exception):
        pass
    failure=DatabaseFailure("private database details")
    failure.sqlstate=sqlstate
    def fail(*args,**kwargs):
        raise OperationalError("private SQL",{},failure)
    monkeypatch.setattr(service,"_record_order_completion",fail)
    with pytest.raises(OrderCompletionError) as error:
        service.record_order_completion(None,1,2,value)
    assert str(error.value)==expected
    assert error.value.__suppress_context__ is True
