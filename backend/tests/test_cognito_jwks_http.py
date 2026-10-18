"""Offline HTTP adapter acceptance: only mock transports and synthetic JWTs."""
from base64 import urlsafe_b64encode
from dataclasses import replace
from datetime import datetime, timezone
import json
import socket
from unittest.mock import Mock

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import app.core.cognito_jwks_http as module
from app.core.cognito_key_provider import (
    CognitoIssuerProfile, CognitoKeyProviderLimits, CognitoKeyProvider,
    JwksFetchRequest, JwksFetchResponse,
)
from app.core.cognito_token_verifier import (
    CognitoTokenPolicy, KeyProviderUnavailable, TokenPolicyInvalid,
    verify_cognito_access_token,
)

PROFILE = CognitoIssuerProfile("us-east-1", "us-east-1_Synthetic", "original")


@pytest.fixture(autouse=True)
def forbid_network_and_database(monkeypatch):
    from sqlalchemy.engine import Engine

    def forbidden(*args, **kwargs):
        pytest.fail("Offline HTTP adapter tests cannot open network/database connections")

    for owner, name in ((socket, "socket"), (socket, "create_connection"),
                        (Engine, "connect"), (Engine, "raw_connection")):
        monkeypatch.setattr(owner, name, forbidden)


def limits(**changes):
    # All twelve are synthetic test inputs, not deployment defaults.
    return CognitoKeyProviderLimits(**(dict(
        connect_timeout=1, read_timeout=2, total_timeout=3, cache_ttl=20,
        refresh_cooldown=4, failure_backoff=6, absence_window=2,
        wait_timeout=0.1, max_waiters=1, max_response_bytes=8192,
        max_keys=4, max_rsa_bits=4096) | changes))


def request(config=None, **changes):
    config = config or limits()
    return JwksFetchRequest(**(dict(
        url=PROFILE.jwks_url, connect_timeout=config.connect_timeout,
        read_timeout=config.read_timeout, total_timeout=config.total_timeout,
        deadline=103, max_response_bytes=config.max_response_bytes) | changes))


class Clock:
    def __init__(self):
        self.value = 100.0

    def __call__(self):
        if isinstance(self.value, BaseException):
            raise self.value
        return self.value


class Stream(httpx.SyncByteStream):
    def __init__(self, chunks=(b"{}",), *, before=None, after=None, closing=None):
        self.chunks, self.before, self.after, self.closing = chunks, before, after, closing
        self.closed = False

    def __iter__(self):
        if self.before:
            self.before()
        yield from self.chunks
        if self.after:
            self.after()

    def close(self):
        self.closed = True
        if self.closing:
            self.closing()


class Transport(httpx.MockTransport):
    def __init__(self, handler, *, closing=None):
        super().__init__(handler)
        self.closed = False
        self.closing = closing

    def close(self):
        self.closed = True
        if self.closing:
            self.closing()


def installed(monkeypatch, *, stream=None, headers=None, status=200, handler=None,
              transport_closing=None, clock=None, config=None):
    stream = stream or Stream()
    seen = []

    def respond(outbound):
        seen.append(outbound)
        if handler:
            return handler(outbound)
        return httpx.Response(status, headers=headers, stream=stream)

    transport = Transport(respond, closing=transport_closing)
    build = Mock(return_value=transport)
    monkeypatch.setattr(module, "_build_transport", build)
    return (module.HttpxJwksFetcher(PROFILE, config or limits(), clock=clock or Clock()),
            stream, transport, seen, build)


def unavailable(fetcher, supplied=None):
    with pytest.raises(KeyProviderUnavailable) as caught:
        fetcher(supplied if supplied is not None else request())
    assert str(caught.value) == "verification unavailable"
    assert caught.value.__cause__ is None


def test_construction_copies_and_revalidates():
    profile, configured = replace(PROFILE), limits()
    instance = module.HttpxJwksFetcher(profile, configured)
    assert instance._profile == profile and instance._profile is not profile
    assert instance._limits == configured and instance._limits is not configured
    for target, field, value in ((profile, "jwks_url", "https://evil.test"),
                                  (limits(), "total_timeout", float("nan")),
                                  (limits(), "unexpected", 1)):
        object.__setattr__(target, field, value)
        with pytest.raises(TokenPolicyInvalid):
            module.HttpxJwksFetcher(target if type(target) is CognitoIssuerProfile else PROFILE,
                                   target if type(target) is CognitoKeyProviderLimits else limits())
    for profile, configured, clock in ((object(), limits(), Clock()),
                                        (PROFILE, object(), Clock()),
                                        (PROFILE, limits(), None)):
        with pytest.raises(TokenPolicyInvalid):
            module.HttpxJwksFetcher(profile, configured, clock=clock)


@pytest.mark.parametrize("change", [
    {"url": "https://evil.test"}, {"url": None}, {"connect_timeout": True},
    {"connect_timeout": 0}, {"read_timeout": float("nan")}, {"total_timeout": 4},
    {"max_response_bytes": True}, {"max_response_bytes": 10},
    {"deadline": float("inf")}, {"deadline": float("nan")},
    {"deadline": True}, {"deadline": 100}, {"deadline": 104},
])
def test_bad_request_never_constructs_transport(monkeypatch, change):
    fetcher, _, _, _, build = installed(monkeypatch)
    unavailable(fetcher, request(**change))
    build.assert_not_called()


def test_exact_request_type_required(monkeypatch):
    fetcher, _, _, _, build = installed(monkeypatch)
    unavailable(fetcher, object())
    build.assert_not_called()


def test_production_transport_options(monkeypatch):
    constructor = Mock()
    monkeypatch.setattr(module.httpx, "HTTPTransport", constructor)
    assert module._build_transport() is constructor.return_value
    constructor.assert_called_once_with(verify=True, trust_env=False, retries=0, proxy=None)


def test_old_deadline_caps_all_phase_timeouts_and_preserves_body(monkeypatch):
    clock = Clock()
    clock.value = 102.5
    fetcher, stream, transport, seen, _ = installed(monkeypatch, clock=clock)
    supplied = request()
    assert fetcher(supplied) == JwksFetchResponse(200, PROFILE.jwks_url, b"{}")
    assert supplied.deadline == 103
    assert seen[0].extensions["timeout"] == dict(connect=0.5, read=0.5, write=0.5, pool=0.5)
    assert stream.closed and transport.closed
    assert len(seen) == 1 and seen[0].method == "GET"
    assert seen[0].headers["accept-encoding"] == "identity"
    assert "authorization" not in seen[0].headers and "cookie" not in seen[0].headers


@pytest.mark.parametrize("status", [201, 301, 302, 307, 401, 500])
def test_status_and_redirect_rejected_without_retry(monkeypatch, status):
    fetcher, stream, transport, seen, _ = installed(
        monkeypatch, status=status, headers={"Location": "https://evil.test"})
    unavailable(fetcher)
    assert len(seen) == 1 and stream.closed and transport.closed


def test_final_url_must_match_exactly(monkeypatch):
    fetcher, stream, transport, _, _ = installed(monkeypatch)
    real_send = module.httpx.Client.send

    def mismatched_response(client, *args, **kwargs):
        # HTTPX binds response.request after MockTransport returns. Inject the
        # impossible final URL at the client boundary to exercise our guard.
        response = real_send(client, *args, **kwargs)
        response.request = httpx.Request("GET", PROFILE.jwks_url + "?x=1")
        return response

    monkeypatch.setattr(module.httpx.Client, "send", mismatched_response)
    unavailable(fetcher)
    assert stream.closed and transport.closed


@pytest.mark.parametrize("headers", [
    [("Content-Encoding", "gzip")], [("Content-Encoding", "identity, gzip")],
    [("Content-Encoding", "identity"), ("Content-Encoding", "identity")],
    [("Content-Length", "2"), ("Content-Length", "2")],
    [("Content-Length", "2,2")], [("Content-Length", "+2")],
    [("Content-Length", "-2")], [("Content-Length", "")],
    [(b"Content-Length", b"\xb2")], [("Content-Length", "8193")],
    [("Content-Length", "9" * 5000)], [("Content-Length", "3")],
    [("Content-Length", "1")],
])
def test_rejected_headers_and_declared_length_mismatch_close_resources(monkeypatch, headers):
    fetcher, stream, transport, _, _ = installed(monkeypatch, headers=headers)
    unavailable(fetcher)
    assert stream.closed and transport.closed


@pytest.mark.parametrize("headers", [None, {"Content-Length": "0002"},
                                        {"Content-Encoding": "IDENTITY", "Content-Length": "2"}])
def test_optional_valid_headers(monkeypatch, headers):
    fetcher, _, _, _, _ = installed(monkeypatch, headers=headers)
    assert fetcher(request()).body == b"{}"


def test_raw_stream_limit_counts_chunks_even_when_length_is_absent(monkeypatch):
    configured = limits(max_response_bytes=3)
    fetcher, stream, transport, _, _ = installed(
        monkeypatch, config=configured, stream=Stream((b"12", b"34")))
    unavailable(fetcher, request(configured))
    assert stream.closed and transport.closed


@pytest.mark.parametrize("phase", ["transport", "client", "send", "chunk", "stop", "response-close", "client-close"])
def test_deadline_checked_across_all_phases(monkeypatch, phase):
    clock = Clock()

    def expire():
        clock.value = 103

    stream = Stream(before=expire if phase == "chunk" else None,
                    after=expire if phase == "stop" else None,
                    closing=expire if phase == "response-close" else None)
    fetcher, _, transport, _, build = installed(
        monkeypatch, clock=clock, stream=stream,
        transport_closing=expire if phase == "client-close" else None)
    if phase == "transport":
        build.side_effect = lambda: (expire(), transport)[1]
    if phase == "client":
        real_client = module.httpx.Client

        def delayed_client(**kwargs):
            instance = real_client(**kwargs)
            expire()
            return instance

        monkeypatch.setattr(module.httpx, "Client", delayed_client)
    if phase == "send":
        transport.handler = lambda outbound: (expire(), httpx.Response(200, stream=stream))[1]
    unavailable(fetcher)
    assert transport.closed
    if phase not in ("transport", "client"):
        assert stream.closed


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), True, None, -1, 99,
                                   RuntimeError("private clock detail")])
def test_clock_fault_during_stream_is_sanitized(monkeypatch, bad):
    clock = Clock()
    stream = Stream(before=lambda: setattr(clock, "value", bad))
    fetcher, _, transport, _, _ = installed(monkeypatch, clock=clock, stream=stream)
    unavailable(fetcher)
    assert stream.closed and transport.closed


@pytest.mark.parametrize("error", [RuntimeError("secret"), KeyboardInterrupt(), SystemExit()])
@pytest.mark.parametrize("phase", ["stream", "response-close", "client-close", "client-build"])
def test_cleanup_and_process_control(monkeypatch, error, phase):
    def fail():
        raise error

    stream = Stream(before=fail if phase == "stream" else None,
                    closing=fail if phase == "response-close" else None)
    fetcher, _, transport, _, _ = installed(
        monkeypatch, stream=stream, transport_closing=fail if phase == "client-close" else None)
    if phase == "client-build":
        monkeypatch.setattr(module.httpx, "Client", Mock(side_effect=error))
    if isinstance(error, Exception):
        unavailable(fetcher)
    else:
        with pytest.raises(type(error)):
            fetcher(request())
    assert transport.closed
    if phase != "client-build":
        assert stream.closed


def test_cleanup_error_does_not_swallow_existing_process_control(monkeypatch):
    def interrupt():
        raise KeyboardInterrupt()

    def fail():
        raise RuntimeError("cleanup secret")

    fetcher, stream, transport, _, _ = installed(
        monkeypatch, stream=Stream(before=interrupt, closing=fail), transport_closing=fail)
    with pytest.raises(KeyboardInterrupt):
        fetcher(request())
    assert stream.closed and transport.closed


def test_fresh_client_prevents_cookie_carryover(monkeypatch):
    seen, transports = [], []

    def handler(outbound):
        seen.append(outbound)
        return httpx.Response(200, headers={"Set-Cookie": "private=value; Path=/"}, stream=Stream())

    def build():
        transport = Transport(handler)
        transports.append(transport)
        return transport

    monkeypatch.setattr(module, "_build_transport", build)
    fetcher = module.HttpxJwksFetcher(PROFILE, limits(), clock=Clock())
    fetcher(request())
    fetcher(request())
    assert len(transports) == 2 and all(item.closed for item in transports)
    assert all("cookie" not in item.headers and "authorization" not in item.headers for item in seen)


@pytest.mark.parametrize("error_type", [httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError])
def test_send_failure_before_response_closes_transport(monkeypatch, error_type):
    def fail(outbound):
        raise error_type("private transport details", request=outbound)

    fetcher, _, transport, seen, _ = installed(monkeypatch, handler=fail)
    unavailable(fetcher)
    assert len(seen) == 1 and transport.closed


@pytest.mark.parametrize("body", [b"", b"1234"])
def test_empty_and_exact_limit_bodies_are_transport_results(monkeypatch, body):
    configured = limits(max_response_bytes=4)
    fetcher, stream, transport, _, _ = installed(
        monkeypatch, config=configured, stream=Stream((body,)),
        headers={"Content-Length": str(len(body))})
    assert fetcher(request(configured)).body == body
    assert stream.closed and transport.closed


def test_synthetic_jwt_provider_fetcher_verifier_and_late_publication(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = key.public_key().public_numbers()

    def integer(value):
        return urlsafe_b64encode(value.to_bytes((value.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()

    payload = json.dumps({"keys": [dict(kty="RSA", alg="RS256", use="sig", kid="first",
                                      n=integer(numbers.n), e=integer(numbers.e))]}).encode()
    clock = Clock()
    fetcher, _, _, seen, _ = installed(monkeypatch, stream=Stream((payload,)), clock=clock)
    provider = CognitoKeyProvider(PROFILE, limits(), fetcher, clock=clock)
    policy = CognitoTokenPolicy(PROFILE.issuer, frozenset({"synthetic-client"}),
                               "ordinary", frozenset({"inventory/read"}))
    timestamp = 1800000000
    token = jwt.encode(dict(iss=PROFILE.issuer, sub="synthetic-subject", token_use="access",
                            client_id="synthetic-client", scope="inventory/read",
                            iat=timestamp-1, exp=timestamp+60), key,
                       algorithm="RS256", headers={"kid": "first"})
    identity = verify_cognito_access_token(token, policy, provider,
        clock=lambda: datetime.fromtimestamp(timestamp, timezone.utc))
    assert identity.subject == "synthetic-subject" and len(seen) == 1
    clock.value = 100
    late, _, _, _, _ = installed(monkeypatch, clock=clock,
        stream=Stream((payload,), after=lambda: setattr(clock, "value", 103)))
    provider = CognitoKeyProvider(PROFILE, limits(), late, clock=clock)
    with pytest.raises(KeyProviderUnavailable):
        provider(PROFILE.issuer, "first")
    assert provider._snapshot is None and not provider._inflight
