"""Synthetic-file acceptance tests for explicit offline Cognito configuration."""
from base64 import urlsafe_b64encode
from datetime import datetime, timezone
import io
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
import app.core.cognito_runtime_config as module
from app.core.cognito_key_provider import CognitoIssuerProfile
from app.core.cognito_token_verifier import TokenPolicyInvalid


NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def forbid_network_and_database(monkeypatch):
    from sqlalchemy.engine import Engine

    def forbidden(*args, **kwargs):
        pytest.fail("Configuration tests cannot open network/database connections")

    for owner, name in ((socket, "socket"), (socket, "create_connection"),
                        (Engine, "connect"), (Engine, "raw_connection")):
        monkeypatch.setattr(owner, name, forbidden)


def configuration(issuer_type="original", audience_mode="ordinary"):
    profile = CognitoIssuerProfile("us-east-1", "us-east-1_Synthetic", issuer_type)
    return dict(
        profile=dict(region=profile.region, user_pool_id=profile.user_pool_id,
                     issuer_type=issuer_type),
        token_policy=dict(issuer=profile.issuer, interactive_client_ids=["synthetic-client"],
                          audience_mode=audience_mode,
                          resource_audience="synthetic-resource" if audience_mode == "resource_bound" else None,
                          required_scopes=[], leeway=0),
        limits=dict(connect_timeout=1, read_timeout=2, total_timeout=3, cache_ttl=20,
                    refresh_cooldown=4, failure_backoff=6, absence_window=2,
                    wait_timeout=0.1, max_waiters=1, max_response_bytes=8192,
                    max_keys=4, max_rsa_bits=4096))


def save(tmp_path, document=None, *, body=None):
    path = tmp_path / "synthetic.json"
    path.write_bytes(json.dumps(configuration() if document is None else document).encode()
                     if body is None else body)
    return path


def load(path, **changes):
    return module.load_cognito_runtime(path, **(dict(
        monotonic_clock=lambda: 100.0, wall_clock=lambda: NOW) | changes))


def invalid(path, **changes):
    with pytest.raises(TokenPolicyInvalid) as caught:
        load(path, **changes)
    assert str(caught.value) == "invalid token verification policy"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("issuer_type", ["original", "updated"])
@pytest.mark.parametrize("audience_mode", ["ordinary", "resource_bound"])
def test_explicit_choices_and_factory_called_once(tmp_path, monkeypatch, issuer_type, audience_mode):
    document = configuration(issuer_type, audience_mode)
    factory = Mock(wraps=module.build_cognito_runtime)
    monkeypatch.setattr(module, "build_cognito_runtime", factory)
    monotonic, wall = Mock(return_value=100.0), Mock(return_value=NOW)
    runtime = load(save(tmp_path, document), monotonic_clock=monotonic, wall_clock=wall)
    factory.assert_called_once()
    supplied = factory.call_args.kwargs
    assert set(supplied) == {"profile", "limits", "token_issuer", "interactive_client_ids",
                             "audience_mode", "resource_audience", "required_scopes", "leeway",
                             "monotonic_clock", "wall_clock"}
    assert supplied["token_issuer"] == document["token_policy"]["issuer"]
    assert vars(supplied["limits"]) == document["limits"]
    assert runtime.policy.audience_mode == audience_mode
    assert runtime.policy.resource_audience == document["token_policy"]["resource_audience"]
    assert runtime.policy.required_scopes == frozenset()
    assert runtime.policy.leeway == 0
    assert runtime.key_provider._clock is monotonic
    assert runtime.wall_clock is wall
    monotonic.assert_not_called()
    wall.assert_not_called()


@pytest.mark.parametrize("section", [None, "profile", "token_policy", "limits"])
@pytest.mark.parametrize("mutation", ["missing", "unknown", "duplicate", "nonobject"])
def test_exact_objects_at_every_level(tmp_path, section, mutation):
    document = configuration()
    target = document if section is None else document[section]
    if mutation == "missing":
        del target[next(iter(target))]
    elif mutation == "unknown":
        target["unexpected"] = "sensitive"
    elif mutation == "nonobject":
        if section is None:
            document = []
        else:
            document[section] = []
    else:
        key = next(iter(target))
        marker = json.dumps(key) + ":"
        body = json.dumps(document)
        body = body.replace(marker, marker + json.dumps(target[key]) + ", " + marker, 1)
        invalid(save(tmp_path, body=body.encode()))
        return
    invalid(save(tmp_path, document))


@pytest.mark.parametrize("body", [b"", b"not JSON", b"{} trailing", b"\xff", b"\xef\xbb\xbf{}",
                                   b"null", b"true", b"1", b"{\"x\":NaN}",
                                   b"{\"x\":Infinity}", b"{\"x\":-Infinity}"])
def test_invalid_encoding_and_standard_json(tmp_path, body):
    invalid(save(tmp_path, body=body))


@pytest.mark.parametrize("section,field,value", [
    ("profile", "region", 1), ("profile", "user_pool_id", None),
    ("profile", "issuer_type", True), ("profile", "region", "bad"),
    ("token_policy", "issuer", None), ("token_policy", "issuer", "https://untrusted.invalid"),
    ("token_policy", "interactive_client_ids", "synthetic-client"),
    ("token_policy", "interactive_client_ids", []), ("token_policy", "interactive_client_ids", [1]),
    ("token_policy", "audience_mode", True), ("token_policy", "resource_audience", "resource"),
    ("token_policy", "required_scopes", None), ("token_policy", "required_scopes", ""),
    ("token_policy", "required_scopes", ["bad scope"]),
    ("token_policy", "leeway", True), ("token_policy", "leeway", "0"),
    ("token_policy", "leeway", None), ("token_policy", "leeway", -1),
    ("token_policy", "leeway", 61),
])
def test_existing_profile_and_policy_validation(tmp_path, section, field, value):
    document = configuration()
    document[section][field] = value
    invalid(save(tmp_path, document))


@pytest.mark.parametrize("field", list(configuration()["limits"]))
@pytest.mark.parametrize("value", [0, True, None, "1"])
def test_each_limit_is_required_numeric_and_validated(tmp_path, field, value):
    document = configuration()
    document["limits"][field] = value
    invalid(save(tmp_path, document))


@pytest.mark.parametrize("changes", [
    {"max_keys": 1.5}, {"max_rsa_bits": 1024}, {"absence_window": 21},
    {"connect_timeout": 4}, {"read_timeout": 4}, {"wait_timeout": 1e100},
    {"cache_ttl": -1}, {"total_timeout": 1e400},
])
def test_limit_relationships_and_nonfinite_numbers(tmp_path, changes):
    document = configuration()
    document["limits"].update(changes)
    invalid(save(tmp_path, document))


@pytest.mark.parametrize("field", ["issuer", "jwks_url"])
def test_profile_cannot_override_derived_endpoints(tmp_path, field):
    document = configuration()
    document["profile"][field] = "https://untrusted.invalid"
    invalid(save(tmp_path, document))


def test_resource_mode_requires_explicit_nonempty_audience(tmp_path):
    document = configuration(audience_mode="resource_bound")
    for value in (None, "", 1):
        document["token_policy"]["resource_audience"] = value
        invalid(save(tmp_path, document))


@pytest.mark.parametrize("extra", [0, 1])
def test_byte_limit_before_parsing_and_bounded_read(tmp_path, monkeypatch, extra):
    body = json.dumps(configuration()).encode()
    body += b" " * (65536 + extra - len(body))
    path = save(tmp_path, body=body)
    opened = Path.open
    reads, sources = [], []

    class TrackedFile:
        def __enter__(self):
            self.source = opened(path, "rb")
            sources.append(self.source)
            return self

        def read(self, size):
            reads.append(size)
            return self.source.read(size)

        def __exit__(self, *args):
            self.source.close()

    parse = Mock(wraps=module.json.loads)
    monkeypatch.setattr(module.json, "loads", parse)
    with monkeypatch.context() as guard:
        guard.setattr(Path, "open", lambda *args, **kwargs: TrackedFile())
        if extra:
            invalid(path)
        else:
            load(path)
    assert reads == [65537]
    assert sources[0].closed
    assert parse.call_count == (0 if extra else 1)


@pytest.mark.parametrize("path", [None, 42, "missing-sensitive-path", "bad\x00path"])
def test_path_failures_are_sanitized(path):
    invalid(path)


def test_directory_is_rejected(tmp_path):
    invalid(tmp_path)


@pytest.mark.parametrize("stage", ["open", "read", "decode", "factory"])
@pytest.mark.parametrize("failure", [OSError("secret config path/content"), KeyboardInterrupt(), SystemExit()])
def test_failure_cleanup_sanitization_and_controls(tmp_path, monkeypatch, caplog, stage, failure):
    path = save(tmp_path)
    source = io.BytesIO(b"synthetic")
    if stage == "open":
        monkeypatch.setattr(Path, "open", Mock(side_effect=failure))
    elif stage == "read":
        source.read = Mock(side_effect=failure)
        monkeypatch.setattr(Path, "open", Mock(return_value=source))
    elif stage == "decode":
        class FailingBytes(bytes):
            def decode(self, *args):
                raise failure
        source.read = Mock(return_value=FailingBytes())
        monkeypatch.setattr(Path, "open", Mock(return_value=source))
    else:
        monkeypatch.setattr(module, "build_cognito_runtime", Mock(side_effect=failure))
    if isinstance(failure, Exception):
        invalid(path)
    else:
        with pytest.raises(type(failure)) as caught:
            load(path)
        assert caught.value is failure
    if stage in {"read", "decode"}:
        assert source.closed
    assert not caplog.records


@pytest.mark.parametrize("clock_name", ["monotonic_clock", "wall_clock"])
def test_clock_validation_without_defaults(tmp_path, clock_name):
    invalid(save(tmp_path), **{clock_name: None})


def test_only_selected_file_no_ambient_configuration_or_transport(tmp_path, monkeypatch):
    path = save(tmp_path)
    opened = Path.open
    seen = []

    def selected_only(selected, *args, **kwargs):
        seen.append(selected)
        assert selected == path
        assert args == ("rb",)
        return opened(selected, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Loader cannot consult ambient configuration or create transport/sample clocks")

    with monkeypatch.context() as guard:
        guard.setattr(Path, "open", selected_only)
        for owner, name in ((os, "getenv"), (os, "environ"), (Path, "expanduser"),
                            (os.path, "expandvars"), (http_module, "_build_transport"),
                            (httpx, "Client")):
            guard.setattr(owner, name, forbidden)
        load(path, monotonic_clock=forbidden, wall_clock=forbidden)
    assert seen == [path]


def test_loaded_runtime_verifies_rs256_and_reuses_provider(tmp_path, monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = key.public_key().public_numbers()

    def encoded(value):
        return urlsafe_b64encode(value.to_bytes((value.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()

    profile = CognitoIssuerProfile(**configuration()["profile"])
    body = json.dumps({"keys": [dict(kty="RSA", alg="RS256", use="sig", kid="synthetic-key",
                                    n=encoded(public.n), e=encoded(public.e))]}).encode()
    requests = []

    def handle(request):
        requests.append(request)
        assert str(request.url) == profile.jwks_url
        return httpx.Response(200, stream=httpx.ByteStream(body))

    transport = Mock(side_effect=lambda: httpx.MockTransport(handle))
    monkeypatch.setattr(http_module, "_build_transport", transport)
    runtime = load(save(tmp_path))
    provider = runtime.key_provider
    timestamp = int(NOW.timestamp())
    token = jwt.encode(dict(iss=profile.issuer, sub="synthetic-subject", token_use="access",
                            client_id="synthetic-client", iat=timestamp - 10, exp=timestamp + 60),
                       key, algorithm="RS256", headers={"kid": "synthetic-key"})
    assert runtime.verify(token).subject == runtime.verify(token).subject == "synthetic-subject"
    assert runtime.key_provider is provider
    assert len(requests) == transport.call_count == 1

@pytest.mark.parametrize("section,field", [
    (section, field) for section, values in configuration().items() for field in values
])
def test_every_nested_field_must_be_present(tmp_path, section, field):
    document = configuration()
    del document[section][field]
    invalid(save(tmp_path, document))


@pytest.mark.parametrize("section", ["profile", "token_policy", "limits"])
@pytest.mark.parametrize("value", [None, "object", 1, True])
def test_nested_objects_have_no_type_coercion(tmp_path, section, value):
    document = configuration()
    document[section] = value
    invalid(save(tmp_path, document))


@pytest.mark.parametrize("constant", [b"NaN", b"Infinity", b"-Infinity", b"1e400"])
def test_nested_nonfinite_numeric_limits_rejected(tmp_path, constant):
    body = json.dumps(configuration()).encode().replace(b'"cache_ttl": 20', b'"cache_ttl": ' + constant)
    invalid(save(tmp_path, body=body))
