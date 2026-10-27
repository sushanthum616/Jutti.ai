"""Offline runtime assembly acceptance using synthetic configuration and JWTs."""
from base64 import urlsafe_b64encode
from dataclasses import FrozenInstanceError, fields, replace
from datetime import datetime, timezone
import builtins
import json
import os
from pathlib import Path
import socket
from unittest.mock import Mock

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import app.core.cognito_jwks_http as http_module
import app.core.cognito_runtime as module
from app.core.cognito_key_provider import CognitoIssuerProfile, CognitoKeyProviderLimits
from app.core.cognito_token_verifier import (
    InvalidCredential, KeyProviderUnavailable, TokenPolicyInvalid,
    VerificationUnavailable, VerifiedCognitoIdentity,
)


PROFILE = CognitoIssuerProfile("us-east-1", "us-east-1_Synthetic", "original")
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def forbid_network_and_database(monkeypatch):
    from sqlalchemy.engine import Engine

    def forbidden(*args, **kwargs):
        pytest.fail("Runtime tests cannot open network/database connections")

    for owner, name in ((socket, "socket"), (socket, "create_connection"),
                        (Engine, "connect"), (Engine, "raw_connection")):
        monkeypatch.setattr(owner, name, forbidden)


class Clock:
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.value


def inputs(**changes):
    # All twelve limits are synthetic inputs, not approved deployment settings.
    configured = CognitoKeyProviderLimits(
        connect_timeout=1, read_timeout=2, total_timeout=3, cache_ttl=20,
        refresh_cooldown=4, failure_backoff=6, absence_window=2,
        wait_timeout=0.1, max_waiters=1, max_response_bytes=8192,
        max_keys=4, max_rsa_bits=4096)
    return dict(
        profile=replace(PROFILE), limits=configured, token_issuer=PROFILE.issuer,
        interactive_client_ids=["synthetic-client"], audience_mode="ordinary",
        resource_audience=None, required_scopes=[], leeway=0,
        monotonic_clock=Clock(100.0), wall_clock=Clock(NOW)) | changes


def invalid(supplied):
    with pytest.raises(TokenPolicyInvalid) as caught:
        module.build_cognito_runtime(**supplied)
    assert str(caught.value) == "invalid token verification policy"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("name", tuple(inputs()))
def test_every_input_is_required(name):
    supplied = inputs()
    del supplied[name]
    invalid(supplied)


def test_all_inputs_omitted():
    invalid({})


@pytest.mark.parametrize("changes", [
    {"profile": None}, {"limits": {}}, {"token_issuer": PROFILE.issuer + "/"},
    {"interactive_client_ids": []}, {"interactive_client_ids": "synthetic-client"},
    {"audience_mode": None}, {"audience_mode": "ordinary", "resource_audience": "resource"},
    {"audience_mode": "resource_bound", "resource_audience": None},
    {"required_scopes": None}, {"required_scopes": ["bad scope"]},
    {"leeway": None}, {"leeway": True}, {"leeway": -1}, {"leeway": 61},
    {"monotonic_clock": None}, {"wall_clock": 1},
])
def test_invalid_explicit_inputs(changes):
    invalid(inputs(**changes))


@pytest.mark.parametrize("issuer_type", ["original", "updated"])
@pytest.mark.parametrize("leeway", [0, 60])
def test_valid_explicit_choices_and_component_binding(issuer_type, leeway):
    profile = CognitoIssuerProfile("us-east-1", "us-east-1_Synthetic", issuer_type)
    supplied = inputs(profile=profile, token_issuer=profile.issuer, leeway=leeway)
    runtime = module.build_cognito_runtime(**supplied)
    provider = runtime.key_provider
    fetcher = provider._fetcher
    assert runtime.policy.issuer == provider._profile.issuer == fetcher._profile.issuer
    assert provider._profile == fetcher._profile == profile
    assert provider._profile is not profile and fetcher._profile is not profile
    assert provider._limits == fetcher._limits == supplied["limits"]
    assert provider._limits is not supplied["limits"]
    assert fetcher._limits is not supplied["limits"]
    assert provider._clock is fetcher._clock is supplied["monotonic_clock"]
    assert runtime.wall_clock is supplied["wall_clock"]
    assert not runtime.policy.required_scopes
    assert runtime.policy.resource_audience is None
    assert runtime.policy.leeway == leeway
    assert supplied["monotonic_clock"].calls == supplied["wall_clock"].calls == 0


def test_resource_bound_policy_and_caller_collection_copies():
    clients, scopes = ["synthetic-client"], {"orders/read"}
    runtime = module.build_cognito_runtime(**inputs(
        interactive_client_ids=clients, required_scopes=scopes,
        audience_mode="resource_bound", resource_audience="synthetic-resource"))
    clients.clear()
    scopes.clear()
    assert runtime.policy.interactive_client_ids == frozenset({"synthetic-client"})
    assert runtime.policy.required_scopes == frozenset({"orders/read"})
    assert runtime.policy.resource_audience == "synthetic-resource"


@pytest.mark.parametrize("field,value", [
    ("issuer", "https://untrusted.invalid"), ("jwks_url", "https://untrusted.invalid"),
    ("region", "bad"), ("user_pool_id", "bad"), ("issuer_type", "bad"),
    ("unexpected", "must-not-be-erased"),
])
def test_tampered_profile_is_rejected(field, value):
    supplied = inputs()
    object.__setattr__(supplied["profile"], field, value)
    invalid(supplied)


@pytest.mark.parametrize("name", [item.name for item in fields(CognitoKeyProviderLimits)] + ["unexpected"])
def test_all_twelve_limits_and_extra_fields_are_revalidated(name):
    supplied = inputs()
    object.__setattr__(supplied["limits"], name, 0)
    invalid(supplied)


def test_bindings_are_frozen_and_no_alternate_unchecked_constructor():
    runtime = module.build_cognito_runtime(**inputs())
    for name in ("policy", "key_provider", "wall_clock"):
        with pytest.raises(FrozenInstanceError):
            setattr(runtime, name, None)
        with pytest.raises(FrozenInstanceError):
            delattr(runtime, name)
    with pytest.raises(FrozenInstanceError):
        runtime.policy.leeway = 60
    with pytest.raises(TypeError):
        type(runtime)()
    with pytest.raises(TypeError):
        type(runtime)(runtime.policy, runtime.key_provider, runtime.wall_clock)


def test_construction_does_no_io_and_does_not_sample_clocks(monkeypatch):
    supplied = inputs()

    def forbidden(*args, **kwargs):
        pytest.fail("Construction must not read configuration, create transport or sample clocks")

    supplied["monotonic_clock"] = supplied["wall_clock"] = forbidden
    # Restore process-wide guards before pytest's reporting/teardown hooks run.
    with monkeypatch.context() as guard:
        for owner, name in ((builtins, "open"), (Path, "read_text"), (Path, "read_bytes"),
                            (os, "getenv"), (os, "environ"),
                            (http_module, "_build_transport"), (httpx, "Client")):
            guard.setattr(owner, name, forbidden)
        runtime = module.build_cognito_runtime(**supplied)
        assert runtime.wall_clock is forbidden


@pytest.mark.parametrize("constructor", ["HttpxJwksFetcher", "CognitoKeyProvider", "CognitoTokenPolicy"])
@pytest.mark.parametrize("failure", [RuntimeError("sensitive supplied value"), KeyboardInterrupt(), SystemExit()])
def test_constructor_failure_boundary(monkeypatch, constructor, failure):
    monkeypatch.setattr(module, constructor, Mock(side_effect=failure))
    if isinstance(failure, Exception):
        invalid(inputs())
    else:
        with pytest.raises(type(failure)) as caught:
            module.build_cognito_runtime(**inputs())
        assert caught.value is failure


@pytest.mark.parametrize("failure", [InvalidCredential(), KeyProviderUnavailable(),
                                     VerificationUnavailable(), TokenPolicyInvalid(), KeyboardInterrupt()])
def test_verify_delegates_without_remapping_errors(monkeypatch, failure):
    runtime = module.build_cognito_runtime(**inputs())
    verify = Mock(side_effect=failure)
    monkeypatch.setattr(module, "verify_cognito_access_token", verify)
    with pytest.raises(type(failure)) as caught:
        runtime.verify("synthetic-token")
    assert caught.value is failure
    verify.assert_called_once_with("synthetic-token", runtime.policy, runtime.key_provider,
                                   clock=runtime.wall_clock)


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def signed_token(key, **changes):
    timestamp = int(NOW.timestamp())
    claims = dict(iss=PROFILE.issuer, sub="synthetic-subject", token_use="access",
                  client_id="synthetic-client", iat=timestamp - 10, exp=timestamp + 60)
    return jwt.encode(claims | changes, key, algorithm="RS256", headers={"kid": "synthetic-key"})


def jwks(key):
    public = key.public_key().public_numbers()

    def encoded(number):
        return urlsafe_b64encode(number.to_bytes((number.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()

    return json.dumps({"keys": [dict(kty="RSA", alg="RS256", use="sig", kid="synthetic-key",
                                    n=encoded(public.n), e=encoded(public.e))]}).encode()


def install_transport(monkeypatch, key):
    seen = []
    state = {"status": 200}

    def handle(request):
        seen.append(request)
        assert str(request.url) == PROFILE.jwks_url
        assert "authorization" not in request.headers
        return httpx.Response(state["status"], stream=httpx.ByteStream(jwks(key)))

    build = Mock(side_effect=lambda: httpx.MockTransport(handle))
    monkeypatch.setattr(http_module, "_build_transport", build)
    return seen, state, build


def test_real_fetcher_cache_reuse_and_each_verification_checks_wall_clock(monkeypatch, signing_key):
    seen, _, build = install_transport(monkeypatch, signing_key)
    supplied = inputs()
    runtime = module.build_cognito_runtime(**supplied)
    token = signed_token(signing_key)
    expected = VerifiedCognitoIdentity(PROFILE.issuer, "synthetic-subject")
    assert runtime.verify(token) == runtime.verify(token) == expected
    assert len(seen) == build.call_count == 1
    assert supplied["monotonic_clock"].calls > 0
    assert supplied["wall_clock"].calls == 2
    supplied["wall_clock"].value = datetime.fromtimestamp(int(NOW.timestamp()) + 60, timezone.utc)
    with pytest.raises(InvalidCredential):
        runtime.verify(token)
    assert len(seen) == 1
    supplied["wall_clock"].value = None
    with pytest.raises(VerificationUnavailable):
        runtime.verify(token)
    assert len(seen) == 1


def test_invalid_signature_does_not_refresh_cached_key(monkeypatch, signing_key):
    seen, _, _ = install_transport(monkeypatch, signing_key)
    runtime = module.build_cognito_runtime(**inputs())
    runtime.verify(signed_token(signing_key))
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(InvalidCredential):
        runtime.verify(signed_token(other))
    assert len(seen) == 1


def test_failed_refresh_cooldown_and_recovery_reuse_same_provider(monkeypatch, signing_key):
    seen, state, _ = install_transport(monkeypatch, signing_key)
    supplied = inputs()
    runtime = module.build_cognito_runtime(**supplied)
    provider = runtime.key_provider
    token = signed_token(signing_key)
    runtime.verify(token)
    supplied["monotonic_clock"].value = 121
    state["status"] = 503
    with pytest.raises(KeyProviderUnavailable):
        runtime.verify(token)
    state["status"] = 200
    supplied["monotonic_clock"].value = 122
    with pytest.raises(KeyProviderUnavailable):
        runtime.verify(token)
    assert len(seen) == 2
    supplied["monotonic_clock"].value = 127
    assert runtime.verify(token).subject == "synthetic-subject"
    assert runtime.key_provider is provider
    assert len(seen) == 3


def test_malformed_token_never_creates_transport(monkeypatch):
    build = Mock(side_effect=AssertionError("unexpected transport"))
    monkeypatch.setattr(http_module, "_build_transport", build)
    runtime = module.build_cognito_runtime(**inputs())
    with pytest.raises(InvalidCredential):
        runtime.verify("malformed")
    build.assert_not_called()
