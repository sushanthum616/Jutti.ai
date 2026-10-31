"""Offline composition boundaries for explicitly configured Cognito applications."""
from unittest.mock import Mock

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

import app.core.cognito_jwks_http as http_module
import app.main as module
from app.core.config import CorsSettings
from app.core.cognito_token_verifier import TokenPolicyInvalid
from test_cognito_runtime import install_transport, signed_token, NOW
from test_cognito_runtime_config import save
from test_current_user_api import (
    PATH, check, no_network_or_database, setup as account_setup,
)


def arguments(path, factory=None):
    return dict(config_path=path,
                auth_session_factory=Mock() if factory is None else factory,
                monotonic_clock=Mock(return_value=100.0),
                wall_clock=Mock(return_value=NOW))


def invalid(supplied):
    with pytest.raises(TokenPolicyInvalid) as caught:
        module.create_app_from_auth_config(**supplied)
    assert str(caught.value) == "invalid token verification policy"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.mark.parametrize("factory", [None, 1, object()])
def test_noncallable_factory_rejected_before_loading(monkeypatch, factory):
    loader = Mock(side_effect=AssertionError("must not load"))
    assemble = Mock(side_effect=AssertionError("must not assemble"))
    monkeypatch.setattr(module, "load_cognito_runtime", loader)
    monkeypatch.setattr(module, "create_app", assemble)
    invalid(arguments("unused") | {"auth_session_factory": factory})
    loader.assert_not_called()
    assemble.assert_not_called()


def test_one_load_preserves_explicit_dependencies_and_cors(monkeypatch):
    supplied = arguments(object())
    cors, runtime, application = object(), object(), object()
    loader = Mock(return_value=runtime)
    assemble = Mock(return_value=application)
    monkeypatch.setattr(module, "load_cognito_runtime", loader)
    monkeypatch.setattr(module, "create_app", assemble)
    assert module.create_app_from_auth_config(**supplied, cors_settings=cors) is application
    loader.assert_called_once_with(supplied["config_path"],
        monotonic_clock=supplied["monotonic_clock"], wall_clock=supplied["wall_clock"])
    assemble.assert_called_once_with(cors, auth_runtime=runtime,
                                    auth_session_factory=supplied["auth_session_factory"])
    for name in ("auth_session_factory", "monotonic_clock", "wall_clock"):
        supplied[name].assert_not_called()


def test_real_assembly_does_not_probe_factory_clocks_or_transport(tmp_path, monkeypatch):
    supplied = arguments(save(tmp_path))
    transport = Mock(side_effect=AssertionError("no transport during assembly"))
    monkeypatch.setattr(http_module, "_build_transport", transport)
    application = module.create_app_from_auth_config(**supplied)
    assert application is not module.app
    transport.assert_not_called()
    for name in ("auth_session_factory", "monotonic_clock", "wall_clock"):
        supplied[name].assert_not_called()


@pytest.mark.parametrize("missing", ["config_path", "auth_session_factory", "monotonic_clock", "wall_clock"])
def test_required_keywords_use_native_type_error(monkeypatch, missing):
    loader = Mock()
    monkeypatch.setattr(module, "load_cognito_runtime", loader)
    supplied = arguments("unused")
    del supplied[missing]
    with pytest.raises(TypeError):
        module.create_app_from_auth_config(**supplied)
    loader.assert_not_called()


def test_arguments_are_keyword_only():
    with pytest.raises(TypeError):
        module.create_app_from_auth_config("unused", Mock(), Mock(), Mock())


@pytest.mark.parametrize("stage", ["load_cognito_runtime", "create_app"])
def test_ordinary_assembly_failures_are_sanitized_without_fallback(monkeypatch, caplog, stage):
    loader = Mock(return_value=object())
    assemble = Mock(return_value=object())
    monkeypatch.setattr(module, "load_cognito_runtime", loader)
    monkeypatch.setattr(module, "create_app", assemble)
    failing = loader if stage == "load_cognito_runtime" else assemble
    failing.side_effect = RuntimeError("sensitive path/config/dependency")
    original = module.app
    state, routes = dict(original.state._state), list(original.routes)
    supplied = arguments("private-selected-file")
    invalid(supplied)
    loader.assert_called_once()
    assert assemble.call_count == (stage == "create_app")
    supplied["auth_session_factory"].assert_not_called()
    assert module.app is original
    assert original.state._state == state and original.routes == routes
    assert not caplog.records


@pytest.mark.parametrize("stage", ["load_cognito_runtime", "create_app"])
@pytest.mark.parametrize("failure", [KeyboardInterrupt("signal"), SystemExit("signal")])
def test_process_controls_preserve_identity(monkeypatch, stage, failure):
    loader, assemble = Mock(return_value=object()), Mock(return_value=object())
    monkeypatch.setattr(module, "load_cognito_runtime", loader)
    monkeypatch.setattr(module, "create_app", assemble)
    (loader if stage == "load_cognito_runtime" else assemble).side_effect = failure
    with pytest.raises(type(failure)) as caught:
        module.create_app_from_auth_config(**arguments("unused"))
    assert caught.value is failure
    assert assemble.call_count == (stage == "create_app")


@pytest.mark.parametrize("missing", [False, True])
def test_missing_or_invalid_selected_file_fails_closed(tmp_path, missing):
    path = tmp_path / "missing.json" if missing else save(tmp_path, body=b"private invalid JSON")
    supplied = arguments(path)
    invalid(supplied)
    supplied["auth_session_factory"].assert_not_called()


def test_real_http_cache_is_per_app_and_file_is_loaded_once(tmp_path, monkeypatch,
                                                          account_setup, signing_key):
    seen, _, transport = install_transport(monkeypatch, signing_key)
    path = save(tmp_path)
    first = module.create_app_from_auth_config(**arguments(path, account_setup.factory))
    second = module.create_app_from_auth_config(**arguments(path, account_setup.factory))
    headers = {"Authorization": "Bearer " + signed_token(signing_key)}
    with TestClient(first) as client:
        response = client.get(PATH, headers=headers)
        check(response, 200)
        assert response.json() == {
            "user": {"id": 1, "name": " Alice ", "role": "manager"},
            "restaurant": {"id": 2, "name": " Cafe ", "currency": "USD", "timezone": "UTC"}}
        # Existing app keeps its policy/provider; a new construction re-reads the file.
        path.write_text("private invalid replacement", encoding="utf-8")
        invalid(arguments(path, account_setup.factory))
        account_setup.rows[0] = dict(account_setup.rows[0], role="staff")
        response = client.get(PATH, headers=headers)
        check(response, 200)
        assert response.json()["user"]["role"] == "staff"
        assert len(seen) == transport.call_count == 1
    with TestClient(second) as client:
        check(client.get(PATH, headers=headers), 200)
    assert len(seen) == transport.call_count == 2
    assert len(account_setup.sessions) == 3
    assert len({id(session) for session in account_setup.sessions}) == 3
    assert [name for name, _ in account_setup.events] == ["factory", "read", "rollback", "close"] * 3
    for session in account_setup.sessions:
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()
        session.commit.assert_not_called()
        session.flush.assert_not_called()


def test_verification_rejection_precedes_session_factory(tmp_path, monkeypatch, account_setup,
                                                       signing_key):
    install_transport(monkeypatch, signing_key)
    application = module.create_app_from_auth_config(**arguments(save(tmp_path), account_setup.factory))
    headers = {"Authorization": "Bearer " + signed_token(signing_key, exp=1)}
    with TestClient(application) as client:
        check(client.get(PATH, headers=headers), 401)
    assert not account_setup.sessions and not account_setup.events


def test_context_denial_precedes_unsupported_input_and_cleanup_still_runs(
        tmp_path, monkeypatch, account_setup, signing_key):
    install_transport(monkeypatch, signing_key)
    account_setup.rows[0] = dict(account_setup.rows[0], state="disabled")
    application = module.create_app_from_auth_config(**arguments(save(tmp_path), account_setup.factory))
    headers = {"Authorization": "Bearer " + signed_token(signing_key)}
    with TestClient(application) as client:
        check(client.request("GET", PATH + "?private=x", headers=headers, content=b"private"), 403)
    assert [name for name, _ in account_setup.events] == ["factory", "read", "rollback", "close"]


def test_callable_factory_is_lazy_and_borrowed_session_is_not_cleaned(
        tmp_path, monkeypatch, account_setup, signing_key):
    install_transport(monkeypatch, signing_key)
    borrowed = account_setup.factory()
    transaction = borrowed.begin()  # Logical only; no database connection.
    factory = Mock(return_value=borrowed)
    application = module.create_app_from_auth_config(**arguments(save(tmp_path), factory))
    factory.assert_not_called()
    try:
        with TestClient(application) as client:
            check(client.get(PATH, headers={"Authorization": "Bearer " + signed_token(signing_key)}), 500)
        factory.assert_called_once_with()
        borrowed.rollback.assert_not_called()
        borrowed.close.assert_not_called()
        assert borrowed.in_transaction()
        assert not any(name == "read" for name, _ in account_setup.events)
    finally:
        transaction.rollback()  # Test owner releases its own logical transaction.


def test_failed_assembly_keeps_default_and_prior_app_usable(tmp_path, monkeypatch,
                                                         account_setup, signing_key):
    install_transport(monkeypatch, signing_key)
    path = save(tmp_path)
    prior = module.create_app_from_auth_config(**arguments(path, account_setup.factory))
    path.write_text("invalid replacement", encoding="utf-8")
    invalid(arguments(path, account_setup.factory))
    headers = {"Authorization": "Bearer " + signed_token(signing_key)}
    with TestClient(prior) as client:
        check(client.get(PATH, headers=headers), 200)
        assert client.get("/health").json() == {"status": "ok"}
    with TestClient(module.app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        check(client.get(PATH, headers=headers), 503)
    assert len(account_setup.sessions) == 1


def test_configured_cors_and_health_preserve_existing_app_behavior(tmp_path):
    supplied = arguments(save(tmp_path))
    origin = "https://synthetic.invalid"
    settings = CorsSettings(_env_file=None, cors_allowed_origins=[origin])
    application = module.create_app_from_auth_config(**supplied, cors_settings=settings)
    with TestClient(application) as client:
        response = client.get("/health", headers={"Origin": origin})
        assert response.status_code == 200 and response.json() == {"status": "ok"}
        assert response.headers["access-control-allow-origin"] == origin
        response = client.options("/api/v1/restaurants", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type"})
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-credentials" not in response.headers
    for name in ("auth_session_factory", "monotonic_clock", "wall_clock"):
        supplied[name].assert_not_called()
