"""Local socket evidence for phase timeouts; NOT a production HTTP adapter.

No absolute deadline is implemented here. Trickle and simulated resolver tests
intentionally demonstrate that phase timeouts do not impose a total deadline.
No provider parsing/cache behavior is tested. Every network destination is a
registered IPv4 loopback fixture port, with explicit test-CA TLS verification.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import ipaddress
from pathlib import Path
import shutil
import socket
import ssl
import tempfile
import threading
import time

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from sqlalchemy.engine import Engine


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    """Guard actual socket boundaries, including HTTPX's resolver path."""
    ports = set()
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_create = socket.create_connection

    def allowed(address):
        if (not isinstance(address, tuple) or len(address) != 2
                or address[0] != "127.0.0.1" or address[1] not in ports):
            raise AssertionError("network destination outside owned loopback ports")

    def connect(sock, address):
        assert sock.family == socket.AF_INET, "only IPv4 fixture sockets allowed"
        allowed(address)
        return original_connect(sock, address)

    def connect_ex(sock, address):
        assert sock.family == socket.AF_INET, "only IPv4 fixture sockets allowed"
        allowed(address)
        return original_connect_ex(sock, address)

    def create(address, *args, **kwargs):
        allowed(address)
        return original_create(address, *args, **kwargs)

    def resolve(host, port, family=0, type=0, proto=0, flags=0):
        allowed((host, port))
        assert family in (0, socket.AF_INET)
        assert type in (0, socket.SOCK_STREAM)
        assert proto in (0, socket.IPPROTO_TCP)
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP,
                 "", ("127.0.0.1", port))]

    def no_database(*args, **kwargs):
        raise AssertionError("database connections prohibited in transport experiment")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "create_connection", create)
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(Engine, "connect", no_database)
    monkeypatch.setattr(Engine, "raw_connection", no_database)
    return ports


@pytest.fixture
def certificates():
    # TemporaryDirectory is explicitly removed: pytest's retained tmp_path is
    # inappropriate for generated private keys. The CA private key stays in RAM.
    directory = Path(tempfile.mkdtemp(prefix="local-transport-certs-"))
    try:
        directory.chmod(0o700)
        now = datetime.now(timezone.utc)
        ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Local test CA")])
        ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
              .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now - timedelta(minutes=1))
              .not_valid_after(now + timedelta(hours=1))
              .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
              .sign(ca_key, hashes.SHA256()))
        ca_path = directory / "ca.pem"
        ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
        contexts = {}
        for label, address in (("valid", "127.0.0.1"), ("wrong", "127.0.0.2")):
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Local test leaf")])
            cert = (x509.CertificateBuilder().subject_name(name).issuer_name(ca_name)
                    .public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now - timedelta(minutes=1))
                    .not_valid_after(now + timedelta(hours=1))
                    .add_extension(x509.SubjectAlternativeName([
                        x509.IPAddress(ipaddress.ip_address(address))]), critical=False)
                    .sign(ca_key, hashes.SHA256()))
            cert_path, key_path = directory / f"{label}.pem", directory / f"{label}.key"
            cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                 serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption()))
            key_path.chmod(0o600)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert_path, key_path)
            contexts[label] = context
        trust = ssl.create_default_context(cafile=str(ca_path))
        yield trust, contexts
    finally:
        shutil.rmtree(directory)
        assert not directory.exists(), "generated certificate/key directory retained"


class LocalServer:
    """Finite socket harness: TLS handshake runs in per-connection threads."""
    def __init__(self, ports, context, responder, *, handshake_stall=False,
                 expected_abort=False):
        self.ports, self.context, self.responder = ports, context, responder
        self.handshake_stall, self.expected_abort = handshake_stall, expected_abort
        self.stop = threading.Event()
        self.paths, self.requests, self.errors, self.workers, self.connections = [], [], [], [], []
        self.lock = threading.Lock()
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        ports.add(self.port)
        self.listener.listen(8)
        self.listener.settimeout(0.1)
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return f"https://127.0.0.1:{self.port}/keys"

    def _accept(self):
        try:
            while not self.stop.is_set():
                try:
                    connection, _ = self.listener.accept()
                except socket.timeout:
                    continue
                except OSError:
                    if self.stop.is_set():
                        return
                    raise
                with self.lock:
                    self.connections.append(connection)
                worker = threading.Thread(target=self._handle, args=(connection,), daemon=True)
                self.workers.append(worker)
                worker.start()
        except Exception as exc:
            self.errors.append(type(exc).__name__)

    def _handle(self, connection):
        stream = connection
        try:
            connection.settimeout(2.0)
            if self.handshake_stall:
                self.stop.wait(1.5)
                return
            stream = self.context.wrap_socket(connection, server_side=True)
            with self.lock:
                self.connections.append(stream)
            request = b""
            while b"\r\n\r\n" not in request:
                chunk = stream.recv(4096)
                if not chunk:
                    return
                request += chunk
                if len(request) > 16384:
                    raise AssertionError("unexpected oversized fixture request")
            self.paths.append(request.split(b" ", 2)[1].decode("ascii"))
            self.requests.append({name.strip().lower(): value.strip() for name, value
                                  in (line.split(b":", 1) for line in request.split(b"\r\n")[1:] if b":" in line)})
            self.responder(stream, self.stop)
        except (ssl.SSLError, BrokenPipeError, ConnectionResetError) as exc:
            if not self.expected_abort and not self.stop.is_set():
                self.errors.append(type(exc).__name__)
        except Exception as exc:
            if not (self.stop.is_set() and isinstance(exc, OSError)):
                self.errors.append(type(exc).__name__)
        finally:
            stream.close()
            connection.close()

    def close(self):
        self.stop.set()
        self.listener.close()
        self.thread.join(3.0)
        with self.lock:
            for connection in self.connections:
                connection.close()
        for worker in self.workers:
            worker.join(3.0)
        self.ports.discard(self.port)
        assert not self.thread.is_alive(), "accept thread did not stop"
        assert all(not worker.is_alive() for worker in self.workers), "handler did not stop"
        assert not self.errors, f"unexpected server exceptions: {self.errors}"


@pytest.fixture
def servers(local_only, certificates):
    _, contexts = certificates
    active = []

    def start(responder, *, certificate="valid", **kwargs):
        server = LocalServer(local_only, contexts[certificate], responder, **kwargs)
        active.append(server)
        return server

    yield start
    for server in reversed(active):
        server.close()


def reply(body=b'{"keys":[]}', *, status=200, headers=b""):
    def respond(stream, stop):
        stream.sendall(f"HTTP/1.1 {status} Fixture\r\n".encode("ascii") + headers
                       + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("ascii")
                       + body)
    return respond


class RejectedResponse(Exception):
    pass


@contextmanager
def experimental_phase_timeout_client(trust, *, connect=1.0, read=1.0):
    """Test-only phase bounds. This deliberately provides NO total deadline."""
    transport = httpx.HTTPTransport(verify=trust, trust_env=False, retries=0)
    client = httpx.Client(transport=transport, verify=trust, trust_env=False,
                          follow_redirects=False,
                          timeout=httpx.Timeout(connect=connect, read=read,
                                                write=0.5, pool=0.5))
    try:
        yield client
    finally:
        client.close()
        assert client.is_closed


def fetch(client, server, *, limit=64):
    # Fixed local fixture URL, no credentials, no cookies, no automatic decoding.
    with client.stream("GET", server.url, headers={"Accept-Encoding": "identity"}) as response:
        try:
            if response.status_code != 200:
                raise RejectedResponse("status")
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise RejectedResponse("encoding")
            declared = response.headers.get("Content-Length")
            if declared is not None and int(declared) > limit:
                raise RejectedResponse("declared size")
            body = bytearray()
            for chunk in response.iter_raw():
                if len(body) + len(chunk) > limit:
                    raise RejectedResponse("stream size")
                body.extend(chunk)
            return bytes(body)
        finally:
            response.close()
            assert response.is_closed


def test_valid_tls_bounded_stream(servers, certificates):
    server = servers(reply())
    with experimental_phase_timeout_client(certificates[0]) as client:
        assert fetch(client, server) == b'{"keys":[]}'
    assert client.is_closed
    assert server.paths == ["/keys"]


@pytest.mark.parametrize("certificate,trusted", [("valid", False), ("wrong", True)])
def test_tls_rejects_untrusted_ca_and_wrong_ip(servers, certificates, certificate, trusted, monkeypatch):
    server = servers(reply(), certificate=certificate, expected_abort=True)
    trust = certificates[0] if trusted else ssl.create_default_context()
    # Observe the real TLS boundary: library exception wrappers may suppress causes.
    certificate_errors = []
    original_wrap = trust.wrap_socket

    def observed_wrap(*args, **kwargs):
        try:
            return original_wrap(*args, **kwargs)
        except ssl.SSLCertVerificationError as error:
            certificate_errors.append(error)
            raise

    monkeypatch.setattr(trust, "wrap_socket", observed_wrap)
    with experimental_phase_timeout_client(trust) as client:
        with pytest.raises(httpx.ConnectError):
            fetch(client, server)
        assert certificate_errors, "TLS rejection must be certificate verification, not an unrelated connection failure"
        if trusted:
            assert "IP address mismatch" in certificate_errors[0].verify_message
    assert client.is_closed
    assert server.paths == []


@pytest.mark.parametrize("status", [302, 503])
def test_redirect_and_non_200_are_rejected(servers, certificates, status):
    server = servers(reply(status=status, headers=b"Location: /target\r\n"), expected_abort=True)
    with experimental_phase_timeout_client(certificates[0]) as client:
        with pytest.raises(RejectedResponse, match="status"):
            fetch(client, server)
    assert server.paths == ["/keys"]


@pytest.mark.parametrize("scenario", ["encoding", "declared", "chunked", "truncated"])
def test_response_boundary_rejections(servers, certificates, scenario):
    responses = {
        "encoding": b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: 1\r\n\r\nx",
        "declared": b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n",
        "chunked": b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\n12345\r\n5\r\n67890\r\n0\r\n\r\n",
        "truncated": b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nx",
    }
    server = servers(lambda stream, stop: stream.sendall(responses[scenario]), expected_abort=True)
    expected = httpx.RemoteProtocolError if scenario == "truncated" else RejectedResponse
    with experimental_phase_timeout_client(certificates[0]) as client:
        with pytest.raises(expected):
            fetch(client, server, limit=8)
    assert client.is_closed


@pytest.mark.parametrize("phase", ["headers", "body"])
def test_read_stalls_timeout(servers, certificates, phase):
    def stall(stream, stop):
        if phase == "body":
            stream.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\n\r\n")
        stop.wait(1.5)
    server = servers(stall, expected_abort=True)
    with experimental_phase_timeout_client(certificates[0], read=0.25) as client:
        start = time.monotonic()
        with pytest.raises(httpx.ReadTimeout):
            fetch(client, server)
        elapsed = time.monotonic() - start
    assert client.is_closed
    print(f"observation scenario={phase}_stall outcome=ReadTimeout elapsed_seconds={elapsed:.3f}")


def test_tls_handshake_stall_times_out(servers, certificates):
    server = servers(reply(), handshake_stall=True, expected_abort=True)
    with experimental_phase_timeout_client(certificates[0], connect=0.25) as client:
        start = time.monotonic()
        with pytest.raises(httpx.ConnectTimeout):
            fetch(client, server)
        elapsed = time.monotonic() - start
    assert client.is_closed
    print(f"observation scenario=tls_handshake_stall outcome=ConnectTimeout elapsed_seconds={elapsed:.3f}")


def test_continuous_trickle_exceeds_synthetic_total_budget(servers, certificates):
    read_timeout = 0.75
    budget = 1.0  # Total budget >= phase waits, matching the provider relationship.
    payload = b"x" * 20

    def trickle(stream, stop):
        stream.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\n")
        for byte in payload:
            if stop.wait(0.1):
                return
            stream.sendall(bytes([byte]))

    server = servers(trickle)
    with experimental_phase_timeout_client(certificates[0], connect=read_timeout, read=read_timeout) as client:
        start = time.monotonic()
        assert fetch(client, server) == payload
        elapsed = time.monotonic() - start
    assert elapsed > budget >= read_timeout
    print(f"observation scenario=continuous_trickle elapsed_seconds={elapsed:.3f} synthetic_budget_seconds={budget:.3f} read_timeout_seconds={read_timeout:.3f}")


def test_simulated_resolver_delay_is_not_interrupted(servers, certificates, monkeypatch):
    # Controlled synchronous resolver stub, NOT a measurement of real DNS.
    server = servers(reply())
    guarded_resolve = socket.getaddrinfo
    calls = []
    connect_timeout = 0.2
    def delayed_resolve(*args, **kwargs):
        # Validate the destination BEFORE delaying, and preserve the port guard.
        result = guarded_resolve(*args, **kwargs)
        calls.append(True)
        threading.Event().wait(0.6)
        return result
    monkeypatch.setattr(socket, "getaddrinfo", delayed_resolve)
    with experimental_phase_timeout_client(certificates[0], connect=connect_timeout) as client:
        start = time.monotonic()
        assert fetch(client, server) == b'{"keys":[]}'
        elapsed = time.monotonic() - start
    assert calls
    assert elapsed > connect_timeout
    print(f"observation scenario=simulated_resolver_delay elapsed_seconds={elapsed:.3f} connect_timeout_seconds={connect_timeout:.3f}")


def test_shutdown_without_request(servers):
    server = servers(reply())
    # Explicit shutdown before any request; fixture close is intentionally idempotent.
    server.close()
    assert server.paths == []


def test_egress_guard_rejects_unowned_ports_and_database(local_only):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        with pytest.raises(AssertionError, match="owned loopback"):
            connection.connect(("127.0.0.1", 1))
        with pytest.raises(AssertionError, match="owned loopback"):
            connection.connect_ex(("192.0.2.1", 443))
    with pytest.raises(AssertionError, match="owned loopback"):
        socket.getaddrinfo("external.invalid", 443)
    with pytest.raises(AssertionError, match="database"):
        Engine.connect(None)
    with pytest.raises(AssertionError, match="database"):
        Engine.raw_connection(None)


def test_fresh_clients_ignore_proxy_ca_environment_and_response_cookies(servers, certificates, monkeypatch):
    # Deliberately unusable ambient settings must not override explicit test trust.
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("ALL_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    monkeypatch.setenv("SSL_CERT_FILE", "/nonexistent/fixture-only-ca.pem")
    server = servers(reply(headers=b"Set-Cookie: fixture_session=synthetic; Secure; Path=/\r\n"))
    for _ in range(2):
        with experimental_phase_timeout_client(certificates[0]) as client:
            assert fetch(client, server) == b'{"keys":[]}'
    assert len(server.requests) == 2
    for headers in server.requests:
        assert headers[b"accept-encoding"] == b"identity"
        assert b"authorization" not in headers
        assert b"cookie" not in headers
