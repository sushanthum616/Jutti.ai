"""Controlled TLS evidence for the real fetcher, never public-network tests.

DNS is replaced by an exact issuer-host fixture route. Real HTTPX, HTTP/1.1 and
certificate verification run against owned ephemeral IPv4 loopback listeners.
Total time is a result-acceptance budget, not DNS/OS cancellation evidence.
"""
from base64 import urlsafe_b64encode
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import shutil
import socket
import ssl
import tempfile
import threading
import time
from urllib.parse import urlsplit

import httpx
import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from sqlalchemy.engine import Engine

import app.core.cognito_jwks_http as adapter
from app.core.cognito_key_provider import (
    CognitoIssuerProfile, CognitoKeyProviderLimits, CognitoKeyProvider, JwksFetchRequest,
)
from app.core.cognito_token_verifier import (
    CognitoTokenPolicy, KeyProviderUnavailable, verify_cognito_access_token,
)
# Import only the finite server class; no historical fixtures or tests are reused.
from test_cognito_jwks_transport_feasibility import LocalServer


PROFILE = CognitoIssuerProfile("us-east-1", "us-east-1_Synthetic", "original")
HOST = urlsplit(PROFILE.jwks_url).hostname
PATH = urlsplit(PROFILE.jwks_url).path


def limits(**changes):
    # Explicit synthetic values only. No deployment policy is supplied by tests.
    return CognitoKeyProviderLimits(**(dict(
        connect_timeout=0.75, read_timeout=0.75, total_timeout=3.0,
        cache_ttl=20, refresh_cooldown=1, failure_backoff=1, absence_window=1,
        wait_timeout=0.1, max_waiters=1, max_response_bytes=8192,
        max_keys=4, max_rsa_bits=4096) | changes))


def fetch(fetcher, configured):
    return fetcher(JwksFetchRequest(
        PROFILE.jwks_url, configured.connect_timeout, configured.read_timeout,
        configured.total_timeout, time.monotonic() + configured.total_timeout,
        configured.max_response_bytes))


def unavailable(operation):
    with pytest.raises(KeyProviderUnavailable) as caught:
        operation()
    assert str(caught.value) == "verification unavailable"
    assert caught.value.__cause__ is None


@pytest.fixture(autouse=True)
def guard():
    """Validate every destination before invoking any real socket connection."""
    boundary = pytest.MonkeyPatch()
    ports, routes, attempts, forbidden, resolutions = set(), {}, [], [], []
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_create = socket.create_connection

    def owned(address):
        return (isinstance(address, tuple) and len(address) == 2
                and address[0] == "127.0.0.1" and address[1] in ports)

    def allowed(address):
        if not owned(address):
            forbidden.append(address)
            raise AssertionError("destination outside owned loopback ports")

    def connect(connection, address):
        if connection.family != socket.AF_INET:
            forbidden.append(address)
            raise AssertionError("only IPv4 fixtures allowed")
        allowed(address)
        attempts.append(address)
        return original_connect(connection, address)

    def connect_ex(connection, address):
        if connection.family != socket.AF_INET:
            forbidden.append(address)
            raise AssertionError("only IPv4 fixtures allowed")
        allowed(address)
        attempts.append(address)
        return original_connect_ex(connection, address)

    def create(address, *args, **kwargs):
        if address != (HOST, 443) or routes.get(HOST) not in ports:
            allowed(address)
        return original_create(address, *args, **kwargs)

    def resolve(host, port, family=0, type=0, proto=0, flags=0):
        resolutions.append((host, port))
        if host == HOST and port == 443 and routes.get(HOST) in ports:
            destination = ("127.0.0.1", routes[HOST])
        else:
            forbidden.append((host, port))
            raise AssertionError("destination outside owned loopback route")
        if (family not in (0, socket.AF_INET) or type not in (0, socket.SOCK_STREAM)
                or proto not in (0, socket.IPPROTO_TCP)):
            forbidden.append(("resolver-options", family, type, proto))
            raise AssertionError("unsupported resolver options")
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", destination)]

    def no_database(*args, **kwargs):
        forbidden.append("database")
        raise AssertionError("database access prohibited")

    boundary.setattr(socket.socket, "connect", connect)
    boundary.setattr(socket.socket, "connect_ex", connect_ex)
    boundary.setattr(socket, "create_connection", create)
    boundary.setattr(socket, "getaddrinfo", resolve)
    boundary.setattr(Engine, "connect", no_database)
    boundary.setattr(Engine, "raw_connection", no_database)
    try:
        yield ports, routes, attempts, forbidden, resolutions
    finally:
        # Own these patches independently of pytest's shared monkeypatch fixture.
        # On failed shutdown, never restore unrestricted socket access. Stop the
        # bounded run rather than executing another test with live fixture work.
        if ports:
            pytest.exit("fixture shutdown failed; connection guards retained", returncode=1)
        boundary.undo()
        if forbidden:
            pytest.exit("unexpected blocked connection/database attempt; stop", returncode=1)


@pytest.fixture
def certificates(guard):
    directory = Path(tempfile.mkdtemp(prefix="jwks-fetcher-tls-"))
    try:
        directory.chmod(0o700)
        now = datetime.now(timezone.utc)
        ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Synthetic JWKS CA")])
        ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
              .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now - timedelta(minutes=1))
              .not_valid_after(now + timedelta(hours=1))
              .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
              .sign(ca_key, hashes.SHA256()))
        ca_path = directory / "ca.pem"
        ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
        contexts, names = {}, []
        for label, hostname in (("valid", HOST), ("wrong", "wrong.synthetic.invalid")):
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
            leaf = (x509.CertificateBuilder().subject_name(subject).issuer_name(ca_name)
                    .public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now - timedelta(minutes=1))
                    .not_valid_after(now + timedelta(hours=1))
                    .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
                    .sign(ca_key, hashes.SHA256()))
            cert_path, key_path = directory / f"{label}.pem", directory / f"{label}.key"
            cert_path.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
            key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                 serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            key_path.chmod(0o600)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert_path, key_path)
            context.set_servername_callback(lambda connection, name, selected: names.append(name))
            contexts[label] = context
        trust = ssl.create_default_context(cafile=str(ca_path))
        assert trust.verify_mode == ssl.CERT_REQUIRED and trust.check_hostname
        yield trust, contexts, names, directory
    finally:
        if guard[0]:
            pytest.exit("fixture shutdown failed; retain private TLS files and guards for diagnosis", returncode=1)
        shutil.rmtree(directory)
        assert not directory.exists(), "generated private certificate material retained"


class OwnedServer(LocalServer):
    """Keep the port registered through every thread join and cleanup assertion."""
    def close(self):
        try:
            self.stop.set()
            self.listener.close()
            self.thread.join(3.0)
            with self.lock:
                for connection in self.connections:
                    connection.close()
            for worker in self.workers:
                worker.join(3.0)
            assert not self.thread.is_alive(), "accept thread did not stop"
            assert all(not worker.is_alive() for worker in self.workers), "handler did not stop"
            assert not self.errors, f"unexpected server errors: {self.errors}"
        finally:
            # A failed join retains registration, making the resource failure visible.
            if not self.thread.is_alive() and all(not worker.is_alive() for worker in self.workers):
                self.ports.discard(self.port)


@pytest.fixture
def servers(guard, certificates):
    ports, routes = guard[:2]
    active = []

    def start(responder, *, certificate="valid", **kwargs):
        instance = OwnedServer(ports, certificates[1][certificate], responder, **kwargs)
        active.append(instance)
        routes[HOST] = instance.port
        return instance

    yield start
    failures = []
    try:
        for instance in reversed(active):
            try:
                instance.close()
            except BaseException as error:
                failures.append(error)
    finally:
        routes.clear()
    if failures:
        raise failures[0]


@pytest.fixture
def real_fetcher(monkeypatch, certificates):
    """Only adapter seam replaced: real transport with explicit generated trust."""
    records = []

    def configure(configured=None, *, trust=None):
        configured = configured or limits()
        context = trust if trust is not None else certificates[0]
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname

        def build():
            record = {"closed": False, "responses": [], "errors": []}

            class ObservedStream(httpx.SyncByteStream):
                def __init__(self, stream):
                    self.stream = stream

                def __iter__(self):
                    try:
                        yield from self.stream
                    except Exception as error:
                        record["errors"].append(type(error))
                        raise

                def close(self):
                    self.stream.close()

            class ObservedTransport(httpx.HTTPTransport):
                def handle_request(self, request):
                    try:
                        response = super().handle_request(request)
                    except Exception as error:
                        record["errors"].append(type(error))
                        raise
                    response.stream = ObservedStream(response.stream)
                    record["responses"].append(response)
                    return response

                def close(self):
                    super().close()
                    record["closed"] = True

            transport = ObservedTransport(verify=context, trust_env=False, retries=0, proxy=None)
            record["transport"] = transport
            records.append(record)
            return transport

        monkeypatch.setattr(adapter, "_build_transport", build)
        return adapter.HttpxJwksFetcher(PROFILE, configured, clock=time.monotonic), configured

    configure.records = records
    yield configure
    assert all(record["closed"] for record in records), "real transport not closed"
    assert all(response.is_closed for record in records for response in record["responses"]), "real response not closed"


def reply(body=b'{"keys":[]}', *, status=200, headers=b""):
    def respond(stream, stop):
        stream.sendall(f"HTTP/1.1 {status} Fixture\r\n".encode() + headers
                       + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
    return respond


@pytest.fixture(scope="module")
def signed_material():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = key.public_key().public_numbers()

    def integer(value):
        return urlsafe_b64encode(value.to_bytes((value.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()

    body = json.dumps({"keys": [dict(kty="RSA", alg="RS256", use="sig", kid="first",
                                   n=integer(numbers.n), e=integer(numbers.e))]}).encode()
    timestamp = 1800000000
    token = jwt.encode(dict(iss=PROFILE.issuer, sub="synthetic-subject", token_use="access",
                            client_id="synthetic-client", scope="inventory/read",
                            iat=timestamp-1, exp=timestamp+60), key,
                       algorithm="RS256", headers={"kid": "first"})
    return body, token, timestamp


def test_real_fetcher_provider_signed_jwt(servers, certificates, real_fetcher, signed_material):
    body, token, timestamp = signed_material
    server = servers(reply(body))
    fetcher, configured = real_fetcher()
    provider = CognitoKeyProvider(PROFILE, configured, fetcher, clock=time.monotonic)
    policy = CognitoTokenPolicy(PROFILE.issuer, frozenset({"synthetic-client"}),
                               "ordinary", frozenset({"inventory/read"}))
    identity = verify_cognito_access_token(token, policy, provider,
        clock=lambda: datetime.fromtimestamp(timestamp, timezone.utc))
    assert identity.subject == "synthetic-subject"
    assert provider._snapshot is not None and not provider._inflight
    assert server.paths == [PATH]
    assert server.requests[0][b"host"] == HOST.encode()
    assert certificates[2] == [HOST]


@pytest.mark.parametrize("certificate,trusted", [("valid", False), ("wrong", True)])
def test_actual_tls_certificate_failure(servers, real_fetcher, certificates, monkeypatch, certificate, trusted):
    server = servers(reply(), certificate=certificate, expected_abort=True)
    context = certificates[0] if trusted else ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    observed = []
    original_wrap = context.wrap_socket

    def wrap(*args, **kwargs):
        try:
            return original_wrap(*args, **kwargs)
        except ssl.SSLCertVerificationError as error:
            observed.append(error)
            raise

    monkeypatch.setattr(context, "wrap_socket", wrap)
    fetcher, configured = real_fetcher(trust=context)
    unavailable(lambda: fetch(fetcher, configured))
    assert observed, "must fail at actual certificate validation"
    if trusted:
        assert "hostname mismatch" in observed[0].verify_message.lower()
    assert server.paths == [] and certificates[2] == [HOST]


@pytest.mark.parametrize("location", [b"/target", b"https://unowned.synthetic.invalid/keys"])
def test_redirect_no_second_request(servers, real_fetcher, guard, location):
    server = servers(reply(status=302, headers=b"Location: " + location + b"\r\n"), expected_abort=True)
    fetcher, configured = real_fetcher()
    unavailable(lambda: fetch(fetcher, configured))
    assert server.paths == [PATH] and len(guard[2]) == 1
    assert guard[4] == [(HOST, 443)] and not guard[3]


def test_503_no_retry(servers, real_fetcher, guard):
    server = servers(reply(status=503), expected_abort=True)
    fetcher, configured = real_fetcher()
    unavailable(lambda: fetch(fetcher, configured))
    assert server.paths == [PATH] and len(guard[2]) == 1
    assert guard[4] == [(HOST, 443)] and not guard[3]


@pytest.mark.parametrize("scenario", ["gzip", "declared", "chunked", "truncated"])
def test_real_response_boundaries(servers, real_fetcher, scenario):
    responses = {
        "gzip": b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: 1\r\n\r\nx",
        "declared": b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n",
        "chunked": b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\n12345\r\n5\r\n67890\r\n0\r\n\r\n",
        "truncated": b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nx",
    }
    server = servers(lambda stream, stop: stream.sendall(responses[scenario]), expected_abort=True)
    fetcher, configured = real_fetcher(limits(max_response_bytes=8))
    unavailable(lambda: fetch(fetcher, configured))
    assert server.paths == [PATH]


@pytest.mark.parametrize("body", [b"", b"12345678"])
def test_empty_and_exact_cap_transport_success_provider_rejects(servers, real_fetcher, body):
    server = servers(reply(body))
    fetcher, configured = real_fetcher(limits(max_response_bytes=8))
    assert fetch(fetcher, configured).body == body
    provider = CognitoKeyProvider(PROFILE, configured, fetcher, clock=time.monotonic)
    unavailable(lambda: provider(PROFILE.issuer, "first"))
    assert provider._snapshot is None and not provider._inflight
    assert server.paths == [PATH, PATH]


@pytest.mark.parametrize("phase", ["headers", "body", "tls"])
def test_phase_stalls_fail_with_finite_fixture_wait(servers, real_fetcher, phase):
    def stall(stream, stop):
        if phase == "body":
            stream.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\n\r\n")
        stop.wait(1.5)

    server = servers(stall, handshake_stall=phase == "tls", expected_abort=True)
    fetcher, configured = real_fetcher(limits(connect_timeout=0.25, read_timeout=0.25, total_timeout=1))
    start = time.monotonic()
    unavailable(lambda: fetch(fetcher, configured))
    assert len(server.paths) == (0 if phase == "tls" else 1)
    expected = httpx.ConnectTimeout if phase == "tls" else httpx.ReadTimeout
    assert real_fetcher.records[-1]["errors"] == [expected]
    print(f"observation real_fetcher_phase={phase} outcome={expected.__name__} elapsed_seconds={time.monotonic()-start:.3f}")


def test_continuous_trickle_late_result_never_published(servers, real_fetcher, signed_material):
    body = signed_material[0]
    sent = []

    def trickle(stream, stop):
        stream.sendall(f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\n\r\n".encode())
        # Every active inter-chunk gap is below the phase read timeout; the
        # complete valid JWKS takes longer than the acceptance budget.
        for offset in range(0, len(body), 20):
            if stop.wait(0.1):
                return
            stream.sendall(body[offset:offset+20])
            sent.append(True)

    server = servers(trickle, expected_abort=True)
    fetcher, configured = real_fetcher(limits(connect_timeout=0.75, read_timeout=0.75, total_timeout=1))
    provider = CognitoKeyProvider(PROFILE, configured, fetcher, clock=time.monotonic)
    start = time.monotonic()
    unavailable(lambda: provider(PROFILE.issuer, "first"))
    elapsed = time.monotonic() - start
    assert elapsed >= configured.total_timeout and len(sent) > 1
    assert real_fetcher.records[-1]["errors"] == [], "late rejection must not be a phase timeout"
    assert server.paths == [PATH] and provider._snapshot is None and not provider._inflight
    print(f"observation real_fetcher_trickle unavailable elapsed_seconds={elapsed:.3f}")


def test_finite_resolver_delay_late_result_releases_leader(servers, real_fetcher, monkeypatch, signed_material):
    server = servers(reply(signed_material[0]), expected_abort=True)
    guarded_resolve = socket.getaddrinfo
    calls, released = [], threading.Event()

    def delayed(*args, **kwargs):
        result = guarded_resolve(*args, **kwargs)  # Validate before the finite wait.
        calls.append(True)
        released.wait(0.8)
        released.set()
        return result

    monkeypatch.setattr(socket, "getaddrinfo", delayed)
    fetcher, configured = real_fetcher(limits(connect_timeout=0.3, read_timeout=0.3, total_timeout=0.5))
    provider = CognitoKeyProvider(PROFILE, configured, fetcher, clock=time.monotonic)
    start = time.monotonic()
    try:
        unavailable(lambda: provider(PROFILE.issuer, "first"))
    finally:
        released.set()
    elapsed = time.monotonic() - start
    assert calls == [True] and released.is_set() and elapsed >= 0.8
    record = real_fetcher.records[-1]
    assert record["errors"] == [], "late refusal must not be a TLS/protocol error"
    assert len(record["responses"]) == 1 and record["responses"][0].status_code == 200
    assert record["responses"][0].headers["content-length"] == str(len(signed_material[0]))
    assert server.paths == [PATH]
    assert provider._snapshot is None and not provider._inflight and provider._waiters == 0
    assert len(server.paths) <= 1
    print(f"observation finite_resolver_stub unavailable elapsed_seconds={elapsed:.3f}; not real DNS cancellation")


def test_ambient_proxy_ca_and_cookie_auth_ignored(servers, real_fetcher, monkeypatch):
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy"):
        monkeypatch.setenv(name, "http://unowned.synthetic.invalid:3128")
    monkeypatch.setenv("NO_PROXY", "")
    monkeypatch.setenv("no_proxy", "")
    monkeypatch.setenv("SSL_CERT_FILE", "/nonexistent/synthetic-ca.pem")
    monkeypatch.setenv("SSL_CERT_DIR", "/nonexistent/synthetic-ca-dir")
    server = servers(reply(headers=b"Set-Cookie: synthetic=value; Secure; Path=/\r\n"))
    fetcher, configured = real_fetcher()
    for _ in range(2):
        assert fetch(fetcher, configured).body == b'{"keys":[]}'
    assert len(server.requests) == 2
    for headers in server.requests:
        assert headers[b"host"] == HOST.encode() and headers[b"accept-encoding"] == b"identity"
        assert b"authorization" not in headers and b"cookie" not in headers


def test_egress_and_database_guards(guard, servers):
    servers(reply())
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        for operation, address in ((connection.connect, ("127.0.0.1", 1)),
                                   (connection.connect_ex, ("192.0.2.1", 443)),
                                   (socket.create_connection, ("unowned.synthetic.invalid", 443)),
                                   (socket.getaddrinfo, ("unowned.synthetic.invalid", 443))):
            with pytest.raises(AssertionError, match="owned loopback"):
                operation(*address) if operation is socket.getaddrinfo else operation(address)
            assert guard[3] == [address]
            guard[3].clear()  # Explicitly consume this expected guard rejection.
    with pytest.raises(AssertionError, match="database"):
        Engine.connect(None)
    assert guard[3] == ["database"]
    guard[3].clear()
    with pytest.raises(AssertionError, match="database"):
        Engine.raw_connection(None)
    assert guard[3] == ["database"]
    guard[3].clear()
    for option, value in (("family", socket.AF_INET6), ("type", socket.SOCK_DGRAM),
                          ("proto", socket.IPPROTO_UDP)):
        with pytest.raises(AssertionError, match="resolver options"):
            socket.getaddrinfo(HOST, 443, **{option: value})
        assert len(guard[3]) == 1 and guard[3][0][0] == "resolver-options"
        guard[3].clear()
    assert guard[2] == []


def test_server_cleanup_without_request(servers, guard):
    server = servers(reply())
    server.close()
    assert server.port not in guard[0]
    assert not server.thread.is_alive() and not server.workers and not server.paths
