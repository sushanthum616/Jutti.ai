"""In-memory synthetic signatures only: no AWS, database, or network fixtures."""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from unittest.mock import Mock, PropertyMock
import socket
import json

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa, ec
from sqlalchemy.engine import Engine

from app.core.cognito_token_verifier import (
    CognitoTokenPolicy, TrustedVerificationKey, VerifiedCognitoIdentity,
    InvalidCredential, KeyProviderUnavailable, VerificationUnavailable,
    TokenPolicyInvalid, UnknownSigningKey, verify_cognito_access_token,
)

ISSUER = "https://synthetic.example.test/pool"
NOW = 1800000000
KID = "synthetic-key"
CLIENT = "interactive-demo-client"


@pytest.fixture(scope="module")
def keys():
    return (
        rsa.generate_private_key(public_exponent=65537, key_size=2048),
        rsa.generate_private_key(public_exponent=65537, key_size=2048),
        rsa.generate_private_key(public_exponent=65537, key_size=1024),
    )


def policy(**changes):
    return CognitoTokenPolicy(**(dict(issuer=ISSUER, interactive_client_ids=frozenset({CLIENT}),
                                     audience_mode="ordinary", required_scopes=frozenset()) | changes))


def claims(**changes):
    return dict(iss=ISSUER, sub="opaque-subject:demo", token_use="access",
                client_id=CLIENT, iat=NOW - 60, exp=NOW + 600) | changes


def signed(keys, payload=None, headers=None):
    return jwt.api_jws.encode(json.dumps(payload if payload is not None else claims()).encode(),
                              keys[0], algorithm="RS256", headers={"kid": KID} | (headers or {}))


def verify(token, keys, configured=None, provider=None, now=NOW):
    return verify_cognito_access_token(
        token, configured or policy(), provider or (lambda issuer, kid: keys[0].public_key()),
        clock=lambda: datetime.fromtimestamp(now, timezone.utc))


def assert_invalid(token, keys, **kwargs):
    with pytest.raises(InvalidCredential) as failure:
        verify(token, keys, **kwargs)
    assert str(failure.value) == "invalid credential"
    assert failure.value.__cause__ is None


def test_signature_verified_and_identity_only_frozen(keys):
    result = verify(signed(keys, claims(role="owner", restaurant_id=999,
                                     **{"cognito:groups": ["administrators"]})), keys)
    assert result == VerifiedCognitoIdentity(ISSUER, "opaque-subject:demo")
    assert set(vars(result)) == {"issuer", "subject"}
    with pytest.raises(FrozenInstanceError):
        result.subject = "changed"


def test_key_lookup_always_pinned_issuer_and_header_kid(keys):
    provider = Mock(return_value=TrustedVerificationKey(keys[0].public_key(), KID))
    assert verify(signed(keys), keys, provider=provider).issuer == ISSUER
    provider.assert_called_once_with(ISSUER, KID)
    assert_invalid(signed(keys, claims(iss="https://attacker.test")), keys, provider=provider)
    assert provider.call_args.args == (ISSUER, KID)


def test_wrong_signing_key_and_tampered_signature(keys):
    assert_invalid(signed(keys), keys, provider=lambda *_: keys[1].public_key())
    token = signed(keys)
    start, payload, signature = token.split(".")
    altered = ("A" if signature[0] != "A" else "B") + signature[1:]
    assert_invalid(".".join((start, payload, altered)), keys)


@pytest.mark.parametrize("algorithm", ["none", "HS256"])
def test_algorithm_confusion_rejected_before_provider(keys, algorithm):
    token = jwt.encode(claims(), "" if algorithm == "none" else "synthetic-hmac-secret-longer-than-32-bytes",
                       algorithm=algorithm, headers={"kid": KID})
    provider = Mock()
    assert_invalid(token, keys, provider=provider)
    provider.assert_not_called()


@pytest.mark.parametrize("headers", [
    {"crit": ["custom"]}, {"crit": []}, {"jku": "https://attacker.test/key"},
    {"x5u": "https://attacker.test/cert"}, {"jwk": {"kty": "RSA"}},
    {"x5c": []}, {"b64": True}, {"kid": ""}, {"kid": " "},
    {"kid": "x" * 129}, {"kid": True}, {"kid": None},
])
def test_untrusted_key_header_or_bad_kid_rejected(keys, headers):
    if type(headers.get("kid", "")) is not str or "b64" in headers:
        # Encode an unsafe header literally; rejection must precede key lookup.
        import base64, json
        token = signed(keys)
        header = base64.urlsafe_b64encode(json.dumps({"alg": "RS256"} | headers).encode()).rstrip(b"=").decode()
        token = header + "." + ".".join(token.split(".")[1:])
    else:
        token = signed(keys, headers=headers)
    provider = Mock()
    assert_invalid(token, keys, provider=provider)
    provider.assert_not_called()


def test_missing_kid(keys):
    assert_invalid(jwt.encode(claims(), keys[0], algorithm="RS256"), keys)


@pytest.mark.parametrize("token", [None, True, b"token", "", "a", "a.b.c.d", "a..c",
                                  "a.b.c\n", "é.b.c", "x" * (16 * 1024 + 1),
                                  "x" * 4097 + ".b.c", "!!!.!!!.!!!"])
def test_malformed_or_oversize_token(keys, token):
    provider = Mock()
    assert_invalid(token, keys, provider=provider)
    provider.assert_not_called()


def test_unknown_key_and_provider_failure_are_separate_sanitized(keys):
    assert_invalid(signed(keys), keys, provider=lambda *_: None)
    def unknown(*_):
        raise UnknownSigningKey("private key details")
    assert_invalid(signed(keys), keys, provider=unknown)
    def unavailable(*_):
        raise RuntimeError("private connection details")
    with pytest.raises(KeyProviderUnavailable) as failure:
        verify(signed(keys), keys, provider=unavailable)
    assert str(failure.value) == "verification unavailable" and failure.value.__cause__ is None


@pytest.mark.parametrize("kind", ["private", "weak", "ec", "bytes", "wrongkid", "wrongalg", "wronguse"])
def test_unacceptable_provider_keys(keys, kind):
    provided = {
        "private": keys[0], "weak": keys[2].public_key(),
        "ec": ec.generate_private_key(ec.SECP256R1()).public_key(), "bytes": b"synthetic",
        "wrongkid": TrustedVerificationKey(keys[0].public_key(), "different"),
        "wrongalg": TrustedVerificationKey(keys[0].public_key(), KID, algorithm="HS256"),
        "wronguse": TrustedVerificationKey(keys[0].public_key(), KID, use="enc"),
    }[kind]
    with pytest.raises(KeyProviderUnavailable) as failure:
        verify(signed(keys), keys, provider=lambda *_: provided)
    assert str(failure.value) == "verification unavailable"
    assert failure.value.__cause__ is None


def test_key_validation_failure_is_sanitized_unavailability(keys):
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
    import traceback

    broken = Mock(spec=RSAPublicKey)
    assert isinstance(broken, RSAPublicKey)
    type(broken).key_size = PropertyMock(side_effect=RuntimeError("private-provider-diagnostic"))
    with pytest.raises(KeyProviderUnavailable) as failure:
        verify(signed(keys), keys, provider=lambda *_: broken)
    rendered = "".join(traceback.format_exception(failure.type, failure.value, failure.tb))
    assert str(failure.value) == "verification unavailable"
    assert "private-provider-diagnostic" not in rendered
    assert failure.value.__cause__ is None


@pytest.mark.parametrize("name", ["exp", "iat", "iss", "sub", "token_use", "client_id"])
def test_required_claim_missing(keys, name):
    payload = claims()
    del payload[name]
    assert_invalid(signed(keys, payload), keys)


@pytest.mark.parametrize("change", [
    {"iss": ISSUER + "/"}, {"iss": "https://other.test/pool"}, {"iss": None},
    {"sub": ""}, {"sub": " "}, {"sub": "two words"}, {"sub": "x" * 129},
    {"sub": True}, {"sub": ["subject"]}, {"sub": "bad\x00subject"},
    {"token_use": "id"}, {"token_use": ""}, {"token_use": None},
    {"client_id": "machine-to-machine-client"}, {"client_id": ""}, {"client_id": True},
    {"iat": True}, {"iat": str(NOW - 60)}, {"iat": float(NOW - 60)},
    {"exp": True}, {"exp": str(NOW + 600)}, {"exp": float(NOW + 600)},
    {"exp": NOW}, {"exp": NOW - 1}, {"iat": NOW + 1},
    {"exp": NOW - 60}, {"nbf": True}, {"nbf": str(NOW)}, {"nbf": float(NOW)},
    {"nbf": NOW + 1}, {"nbf": NOW + 600},
])
def test_claim_types_binding_and_temporal_rules(keys, change):
    assert_invalid(signed(keys, claims(**change)), keys)


def test_time_boundary_and_explicit_leeway(keys):
    relaxed = policy(leeway=10)
    assert verify(signed(keys, claims(iat=NOW + 10, nbf=NOW + 10)), keys, configured=relaxed)
    assert_invalid(signed(keys, claims(iat=NOW + 11)), keys, configured=relaxed)
    assert verify(signed(keys, claims(exp=NOW - 9)), keys, configured=relaxed)
    assert_invalid(signed(keys, claims(exp=NOW - 10)), keys, configured=relaxed)


@pytest.mark.parametrize("aud", [None, "resource", ["resource"], 1, []])
def test_ordinary_mode_rejects_any_audience_claim(keys, aud):
    assert_invalid(signed(keys, claims(aud=aud)), keys)


@pytest.mark.parametrize("aud", [None, ["resource"], 1, "other", [], ""])
def test_resource_mode_requires_exact_single_audience(keys, aud):
    configured = policy(audience_mode="resource_bound", resource_audience="resource")
    assert_invalid(signed(keys, claims(aud=aud)), keys, configured=configured)


def test_resource_audience_and_client_are_independent(keys):
    configured = policy(audience_mode="resource_bound", resource_audience="resource")
    assert verify(signed(keys, claims(aud="resource")), keys, configured=configured)
    assert_invalid(signed(keys), keys, configured=configured)
    assert_invalid(signed(keys, claims(aud="resource", client_id="M2M")), keys, configured=configured)


@pytest.mark.parametrize("scope", [None, True, [], "", "read  write", " read", "read ",
                                   "read\twrite", 'read"bad', "read\\bad", "réad", "write"])
def test_scope_claim_format_and_required_scope(keys, scope):
    assert_invalid(signed(keys, claims(scope=scope)), keys,
                   configured=policy(required_scopes=frozenset({"read"})))


def test_required_scopes_and_explicit_empty_policy(keys):
    configured = policy(required_scopes=frozenset({"read", "write"}))
    assert verify(signed(keys, claims(scope="write read")), keys, configured=configured)
    assert_invalid(signed(keys), keys, configured=configured)
    assert verify(signed(keys), keys, configured=policy(required_scopes=frozenset()))


@pytest.mark.parametrize("change", [
    {"issuer": "http://synthetic.test"}, {"issuer": "https://user@synthetic.test"},
    {"issuer": "https://synthetic.test?x"}, {"issuer": "https://synthetic.test#x"},
    {"issuer": "https://synthetic.test?"}, {"issuer": "https://synthetic.test#"},
    {"issuer": "https://synthetic.test/a b"}, {"issuer": "x" * 513},
    {"issuer": None}, {"issuer": "https://"}, {"issuer": "https://synthetic.test:invalid"},
    {"interactive_client_ids": frozenset()}, {"interactive_client_ids": "client"},
    {"interactive_client_ids": {True}}, {"interactive_client_ids": {" "}},
    {"required_scopes": None}, {"required_scopes": "read"}, {"required_scopes": {"bad scope"}},
    {"audience_mode": None}, {"audience_mode": "unknown"},
    {"audience_mode": "resource_bound"}, {"resource_audience": "unexpected"},
    {"leeway": True}, {"leeway": -1}, {"leeway": 61}, {"leeway": 1.1},
])
def test_invalid_or_ambiguous_policy(change):
    with pytest.raises(TokenPolicyInvalid) as failure:
        policy(**change)
    assert str(failure.value) == "invalid token verification policy"
    assert failure.value.__cause__ is None


def test_policy_deepfreezes_collections_and_rejects_constructor_bypass(keys):
    clients, scopes = {CLIENT}, ["read"]
    configured = policy(interactive_client_ids=clients, required_scopes=scopes)
    clients.add("M2M")
    scopes.append("write")
    assert configured.interactive_client_ids == frozenset({CLIENT})
    assert configured.required_scopes == frozenset({"read"})
    with pytest.raises(FrozenInstanceError):
        configured.leeway = 60
    object.__setattr__(configured, "leeway", 100)
    with pytest.raises(TokenPolicyInvalid):
        verify(signed(keys), keys, configured=configured)


@pytest.mark.parametrize("clock", [
    lambda: datetime(2026, 1, 1), lambda: None, lambda: 1800000000,
])
def test_unavailable_or_naive_trusted_clock(keys, clock):
    with pytest.raises(VerificationUnavailable) as failure:
        verify_cognito_access_token(signed(keys), policy(), lambda *_: keys[0].public_key(), clock=clock)
    assert str(failure.value) == "verification unavailable" and failure.value.__cause__ is None


def test_failed_clock_is_not_a_bad_credential(keys):
    def clock():
        raise RuntimeError("private clock diagnostics")
    with pytest.raises(VerificationUnavailable) as failure:
        verify_cognito_access_token(signed(keys), policy(), lambda *_: keys[0].public_key(), clock=clock)
    assert "private" not in str(failure.value) and failure.value.__cause__ is None


def test_actual_default_path_has_no_network_or_database_access(keys, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("external access is prohibited")
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(Engine, "connect", forbidden)
    actual = int(datetime.now(timezone.utc).timestamp())
    token = signed(keys, claims(iat=actual - 60, exp=actual + 600))
    assert verify_cognito_access_token(token, policy(), lambda *_: keys[0].public_key()).subject == "opaque-subject:demo"


def test_invalid_provider_and_clock_configuration(keys):
    with pytest.raises(TokenPolicyInvalid):
        verify_cognito_access_token(signed(keys), policy(), None)
    with pytest.raises(TokenPolicyInvalid):
        verify_cognito_access_token(signed(keys), policy(), lambda *_: keys[0].public_key(), clock=None)


def test_nbf_may_precede_iat_when_both_temporal_bounds_are_valid(keys):
    assert verify(signed(keys, claims(nbf=NOW - 120)), keys)


@pytest.mark.parametrize("offset,accepted", [(-1, True), (0, False), (1, False)])
def test_expiry_exact_boundary_with_fractional_trusted_clock(keys, offset, accepted):
    token = signed(keys, claims(exp=NOW))
    clock = lambda: datetime.fromtimestamp(NOW + offset / 1000, timezone.utc)
    if accepted:
        assert verify_cognito_access_token(token, policy(), lambda *_: keys[0].public_key(), clock=clock)
    else:
        with pytest.raises(InvalidCredential):
            verify_cognito_access_token(token, policy(), lambda *_: keys[0].public_key(), clock=clock)


def test_maximum_leeway_and_clock_called_once(keys):
    configured = policy(leeway=60)
    clock = Mock(return_value=datetime.fromtimestamp(NOW, timezone.utc))
    token = signed(keys, claims(iat=NOW + 60, nbf=NOW + 60, exp=NOW + 600))
    assert verify_cognito_access_token(token, configured, lambda *_: keys[0].public_key(), clock=clock)
    clock.assert_called_once_with()
    assert verify(signed(keys, claims(exp=NOW - 59)), keys, configured=configured)
    assert_invalid(signed(keys, claims(exp=NOW - 60)), keys, configured=configured)
    assert_invalid(signed(keys, claims(iat=NOW + 61)), keys, configured=configured)


def test_payload_tampering_rejected_by_real_signature(keys):
    import base64
    token = signed(keys)
    header, _, signature = token.split(".")
    altered = base64.urlsafe_b64encode(json.dumps(claims(sub="changed-subject")).encode()).rstrip(b"=").decode()
    assert_invalid(".".join((header, altered, signature)), keys)


def test_rendered_provider_exception_contains_no_private_details(keys):
    import traceback
    def unavailable(*_):
        raise RuntimeError("PRIVATE_PROVIDER_DETAIL_SENTINEL")
    with pytest.raises(KeyProviderUnavailable) as failure:
        verify(signed(keys), keys, provider=unavailable)
    rendered = "".join(traceback.format_exception(failure.value))
    assert "PRIVATE_PROVIDER_DETAIL_SENTINEL" not in rendered
    assert "verification unavailable" in rendered
