"""Offline synthetic key-provider acceptance; no AWS, HTTP or database fixtures."""
from base64 import urlsafe_b64encode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
import json
import socket
import threading
from unittest.mock import Mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.cognito_key_provider import (
    CognitoIssuerProfile, CognitoKeyProviderLimits, CognitoKeyProvider,
    JwksFetchResponse,
)
from app.core.cognito_token_verifier import (
    CognitoTokenPolicy, InvalidCredential, KeyProviderUnavailable,
    TokenPolicyInvalid, TrustedVerificationKey, UnknownSigningKey,
    verify_cognito_access_token,
)

PROFILE = CognitoIssuerProfile("us-east-1", "us-east-1_Synthetic", "original")


@pytest.fixture(autouse=True)
def forbid_network_and_database(monkeypatch):
    from sqlalchemy.engine import Engine

    def forbidden(*args, **kwargs):
        pytest.fail("Offline key-provider tests must not open network or database connections")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(Engine, "connect", forbidden)
    monkeypatch.setattr(Engine, "raw_connection", forbidden)


def limits(**changes):
    # Synthetic test values only; no approved deployment defaults are implied.
    return CognitoKeyProviderLimits(**(dict(
        connect_timeout=1, read_timeout=2, total_timeout=3, cache_ttl=20,
        refresh_cooldown=4, failure_backoff=6, absence_window=2,
        wait_timeout=0.1, max_waiters=1, max_response_bytes=8192,
        max_keys=4, max_rsa_bits=4096) | changes))


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture(scope="module")
def keys():
    return tuple(rsa.generate_private_key(public_exponent=65537, key_size=2048)
                 for _ in range(2))


def integer(value):
    return urlsafe_b64encode(value.to_bytes((value.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()


def jwk(key, kid="first", **changes):
    numbers = key.public_key().public_numbers()
    return dict(kty="RSA", alg="RS256", use="sig", kid=kid,
                n=integer(numbers.n), e=integer(numbers.e)) | changes


def body(*items):
    return json.dumps({"keys": list(items)}).encode()


def response(payload, **changes):
    return JwksFetchResponse(**(dict(status=200, url=PROFILE.jwks_url, body=payload) | changes))


def provider(fetcher, clock=None, **changes):
    return CognitoKeyProvider(PROFILE, limits(**changes), fetcher, clock=clock or Clock())


def lookup(instance, kid="first"):
    return instance(PROFILE.issuer, kid)


@pytest.mark.parametrize("field,value", [
    (name, value) for name in ("connect_timeout", "read_timeout", "total_timeout",
                              "cache_ttl", "refresh_cooldown", "failure_backoff",
                              "absence_window", "wait_timeout")
    for value in (0, -1, True, float("nan"), float("inf"), "1", None)
] + [(name, value) for name in ("max_waiters", "max_response_bytes", "max_keys", "max_rsa_bits")
     for value in (0, -1, True, 1.5, None)] + [
         ("max_rsa_bits", 1024), ("absence_window", 21),
         ("connect_timeout", 4), ("read_timeout", 4)])
def test_limits_require_explicit_strict_bounds(field, value):
    with pytest.raises(TokenPolicyInvalid):
        limits(**{field: value})


def test_profile_fixed_binding_and_immutability():
    updated = CognitoIssuerProfile("us-east-1", "us-east-1_Synthetic", "updated")
    assert updated.issuer == "https://issuer-cognito-idp.us-east-1.amazonaws.com/us-east-1_Synthetic"
    assert updated.jwks_url == updated.issuer + "/.well-known/jwks.json"
    for configured in (PROFILE, limits()):
        with pytest.raises(FrozenInstanceError):
            configured.issuer = "https://attacker.test"
    for region, pool, kind in (("cn-north-1", "cn-north-1_test", "original"),
                               ("us-gov-west-1", "us-gov-west-1_test", "original"),
                               ("us-east-1", "eu-west-1_test", "original"),
                               ("us-east-1", "us-east-1_test/evil", "original"),
                               ("us-east-1", "us-east-1_test", "custom")):
        with pytest.raises(TokenPolicyInvalid):
            CognitoIssuerProfile(region, pool, kind)


def test_signed_token_whole_path_and_invalid_signature_no_refresh(keys):
    fetcher = Mock(return_value=response(body(jwk(keys[0]))))
    instance = provider(fetcher)
    policy = CognitoTokenPolicy(PROFILE.issuer, frozenset({"synthetic-client"}),
                               "ordinary", frozenset({"inventory/read"}))
    now = 1800000000
    claims = dict(iss=PROFILE.issuer, sub="synthetic-subject", token_use="access",
                  client_id="synthetic-client", scope="inventory/read", iat=now-1, exp=now+60)
    verify_clock = lambda: datetime.fromtimestamp(now, timezone.utc)
    token = jwt.encode(claims, keys[0], algorithm="RS256", headers={"kid": "first"})
    assert verify_cognito_access_token(token, policy, instance, clock=verify_clock).subject == "synthetic-subject"
    wrong_signature = jwt.encode(claims, keys[1], algorithm="RS256", headers={"kid": "first"})
    wrong_claims = jwt.encode(claims | {"token_use": "id"}, keys[0], algorithm="RS256", headers={"kid": "first"})
    for invalid in (wrong_signature, wrong_claims):
        with pytest.raises(InvalidCredential):
            verify_cognito_access_token(invalid, policy, instance, clock=verify_clock)
    assert fetcher.call_count == 1
    request = fetcher.call_args.args[0]
    assert request.url == PROFILE.jwks_url
    assert request.deadline == 103
    assert request.max_response_bytes == 8192
    with pytest.raises(FrozenInstanceError):
        request.url = "https://attacker.test"


def test_rotation_absence_cooldown_and_removed_key(keys):
    clock = Clock()
    fetcher = Mock(side_effect=[response(body(jwk(keys[0]))), response(body(jwk(keys[1], "second")))])
    instance = provider(fetcher, clock)
    assert isinstance(lookup(instance), TrustedVerificationKey)
    for n in range(100):
        with pytest.raises(UnknownSigningKey):
            lookup(instance, f"missing-{n}")
    clock.now += 2
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance, "second")
    clock.now += 2
    assert lookup(instance, "second").key.public_numbers() == keys[1].public_key().public_numbers()
    with pytest.raises(UnknownSigningKey):
        lookup(instance)
    assert fetcher.call_count == 2


def test_outage_fresh_known_key_and_no_expired_fallback(keys):
    clock = Clock()
    fetcher = Mock(side_effect=[response(body(jwk(keys[0]))), RuntimeError("private detail"), RuntimeError()])
    instance = provider(fetcher, clock)
    lookup(instance)
    clock.now += 4
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance, "new")
    assert lookup(instance).kid == "first"
    clock.now += 16
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    assert fetcher.call_count == 3
    assert instance._snapshot.fetched_at == 100


@pytest.mark.parametrize("error", [RuntimeError(), UnknownSigningKey(), ValueError()])
def test_cold_failure_backoff_and_exception_sanitization(error):
    clock = Clock()
    fetcher = Mock(side_effect=error)
    instance = provider(fetcher, clock)
    for kid in ("first", "second", "third"):
        with pytest.raises(KeyProviderUnavailable) as failure:
            lookup(instance, kid)
        assert str(failure.value) == "verification unavailable"
        assert failure.value.__cause__ is None
    assert fetcher.call_count == 1
    clock.now += 6
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    assert fetcher.call_count == 2
    assert not instance._inflight


@pytest.mark.parametrize("change", [
    {"kty": "EC"}, {"alg": "RS512"}, {"use": "enc"}, {"kid": ""},
    {"kid": "x" * 129}, {"d": "secret"}, {"p": "secret"}, {"k": "secret"},
    {"jku": "https://attacker.test"}, {"x5u": "https://attacker.test"},
    {"key_ops": ["sign"]}, {"key_ops": "verify"}, {"e": "Ag"},
    {"e": "AAEAAQ"}, {"n": "AQ"}, {"n": "_" * 1000}, {"n": "???"},
    {"n": "AA"}, {"n": ""}, {"n": None},
])
def test_malformed_or_ineligible_key_never_proves_absence(keys, change):
    instance = provider(Mock(return_value=response(body(jwk(keys[0], **change)))))
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance, "missing")
    assert instance._snapshot is None


@pytest.mark.parametrize("payload", [b"invalid", b'{"keys":[],"keys":[]}',
    b'{"keys":[]}', b'{"keys":null}', b'[]', b'{"keys":[NaN]}', b'\xff'])
def test_strict_json_and_nonempty_keys(payload):
    instance = provider(Mock(return_value=response(payload)))
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)


def test_duplicate_kids_fields_keycount_and_no_partial_replacement(keys):
    valid = body(jwk(keys[0]))
    duplicate = body(jwk(keys[0]), jwk(keys[1]))
    duplicate_field = valid.replace(b'"kty": "RSA"', b'"kty":"RSA","kty":"RSA"')
    too_many = body(*(jwk(keys[0], str(n)) for n in range(5)))
    for invalid in (duplicate, duplicate_field, too_many):
        clock = Clock()
        fetcher = Mock(side_effect=[response(valid), response(invalid)])
        instance = provider(fetcher, clock)
        original = lookup(instance)
        clock.now += 4
        with pytest.raises(KeyProviderUnavailable):
            lookup(instance, "missing")
        assert lookup(instance) is original
        assert instance._snapshot.fetched_at == 100


@pytest.mark.parametrize("change", [{"status": 302}, {"status": True}, {"url": "https://attacker.test"},
                                    {"body": "text"}, {"body": b"x" * 8193}])
def test_response_boundary(change):
    with pytest.raises(KeyProviderUnavailable):
        lookup(provider(Mock(return_value=response(b"{}", **change))))


def test_late_response_and_parse_completion_deadline(keys):
    clock = Clock()
    def late(request):
        clock.now = request.deadline
        return response(body(jwk(keys[0])))
    instance = provider(late, clock)
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    assert instance._snapshot is None
    assert not instance._inflight


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1, True, "100", None, 99])
def test_clock_failure_permanently_fails_closed(keys, bad):
    clock = Clock()
    instance = provider(Mock(return_value=response(body(jwk(keys[0])))), clock)
    lookup(instance)
    clock.now = bad
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    clock.now = 101
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)


def test_wrong_issuer_and_unbounded_kid_do_not_fetch():
    fetcher = Mock()
    instance = provider(fetcher)
    for issuer, kid in (("https://attacker.test", "first"), (PROFILE.issuer, "x" * 129)):
        with pytest.raises(KeyProviderUnavailable):
            instance(issuer, kid)
    fetcher.assert_not_called()


def test_singleflight_fresh_reads_saturation_and_recovery(keys):
    clock = Clock()
    entered, release, admitted = threading.Event(), threading.Event(), threading.Event()
    fetcher = Mock()
    def fetch(request):
        if fetcher.call_count == 1:
            return response(body(jwk(keys[0])))
        entered.set()
        assert release.wait(3)
        return response(body(jwk(keys[0]), jwk(keys[1], "second")))
    fetcher.side_effect = fetch
    instance = provider(fetcher, clock, wait_timeout=2)
    lookup(instance)
    clock.now += 4
    real_wait_for = instance._condition.wait_for
    def wait_for(*args, **kwargs):
        admitted.set()
        return real_wait_for(*args, **kwargs)
    instance._condition.wait_for = wait_for
    with ThreadPoolExecutor(max_workers=2) as pool:
        refresh = pool.submit(lookup, instance, "second")
        try:
            assert entered.wait(3)
            assert lookup(instance).kid == "first"
            waiter = pool.submit(lookup, instance, "second")
            assert admitted.wait(3)
            with pytest.raises(KeyProviderUnavailable):
                lookup(instance, "second")
            assert instance._waiters == 1
        finally:
            release.set()
        assert refresh.result(timeout=3).kid == "second"
        assert waiter.result(timeout=3).kid == "second"
    assert fetcher.call_count == 2
    assert instance._waiters == 0
    assert not instance._inflight


def test_wait_timeout_releases_admission_and_failure_wakes_waiter():
    entered, release = threading.Event(), threading.Event()
    def fetch(request):
        entered.set()
        assert release.wait(3)
        raise RuntimeError()
    instance = provider(fetch, wait_timeout=0.02)
    with ThreadPoolExecutor(max_workers=1) as pool:
        refresh = pool.submit(lookup, instance)
        try:
            assert entered.wait(3)
            for _ in range(2):
                with pytest.raises(KeyProviderUnavailable):
                    lookup(instance)
                assert instance._waiters == 0
        finally:
            release.set()
        with pytest.raises(KeyProviderUnavailable):
            refresh.result(timeout=3)
    assert not instance._inflight
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)


def test_oversized_numeric_limits_and_tampered_input_are_policy_errors():
    with pytest.raises(TokenPolicyInvalid):
        limits(cache_ttl=10**1000)
    configured = limits()
    object.__setattr__(configured, "unexpected", 1)
    with pytest.raises(TokenPolicyInvalid):
        CognitoKeyProvider(PROFILE, configured, Mock())
    class PretendString:
        def __eq__(self, other):
            return True
    with pytest.raises(TokenPolicyInvalid):
        CognitoIssuerProfile("us-east-1", "us-east-1_Synthetic", PretendString())


def test_response_url_requires_exact_string(keys):
    class PretendUrl:
        def __eq__(self, other):
            return True
    for invalid_url in (PretendUrl(), True, None):
        with pytest.raises(KeyProviderUnavailable):
            lookup(provider(Mock(return_value=response(body(jwk(keys[0])), url=invalid_url))))


@pytest.mark.parametrize("control", [KeyboardInterrupt, SystemExit])
def test_process_control_propagates_and_releases_fetch_state(control):
    instance = provider(Mock(side_effect=control()))
    with pytest.raises(control):
        lookup(instance)
    assert not instance._inflight
    assert instance._waiters == 0


def test_weak_rsa_rejected_without_publication(keys):
    weak = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    instance = provider(Mock(return_value=response(body(jwk(keys[0]), jwk(weak, "weak")))))
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    assert instance._snapshot is None


def test_clock_exception_during_fetch_releases_state():
    clock = Mock(side_effect=[100, RuntimeError(), RuntimeError()])
    instance = provider(Mock(return_value=response(b"{}")), clock)
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    assert not instance._inflight
    assert instance._clock_failed


def test_deadline_rechecked_after_parsing(keys, monkeypatch):
    import app.core.cognito_key_provider as module
    clock = Clock()
    original = module._parse
    def slow_parse(*args):
        result = original(*args)
        clock.now += 3
        return result
    monkeypatch.setattr(module, "_parse", slow_parse)
    instance = provider(Mock(return_value=response(body(jwk(keys[0])))), clock)
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    assert instance._snapshot is None


def test_wait_duration_must_fit_platform_condition_timeout():
    with pytest.raises(TokenPolicyInvalid):
        limits(wait_timeout=threading.TIMEOUT_MAX * 2)


def test_malformed_response_object_is_unavailable():
    instance = provider(Mock(return_value=None))
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    assert instance._snapshot is None
    assert not instance._inflight


def test_failed_fetch_wakes_admitted_waiter_and_recovers_admission():
    entered, release, admitted = threading.Event(), threading.Event(), threading.Event()
    fetcher = Mock()
    def fetch(request):
        entered.set()
        assert release.wait(3)
        raise UnknownSigningKey("transport cannot establish absence")
    fetcher.side_effect = fetch
    instance = provider(fetcher, wait_timeout=2)
    real_wait_for = instance._condition.wait_for
    def wait_for(*args, **kwargs):
        admitted.set()
        return real_wait_for(*args, **kwargs)
    instance._condition.wait_for = wait_for
    with ThreadPoolExecutor(max_workers=2) as pool:
        leader = pool.submit(lookup, instance)
        try:
            assert entered.wait(3)
            waiter = pool.submit(lookup, instance)
            assert admitted.wait(3)
            with pytest.raises(KeyProviderUnavailable):
                lookup(instance)
        finally:
            release.set()
        for result in (leader, waiter):
            with pytest.raises(KeyProviderUnavailable):
                result.result(timeout=3)
    assert fetcher.call_count == 1
    assert instance._waiters == 0
    assert not instance._inflight
    with pytest.raises(KeyProviderUnavailable):
        lookup(instance)
    assert fetcher.call_count == 1
