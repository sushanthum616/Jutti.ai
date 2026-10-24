"""Offline, process-local Cognito key cache with an injected synchronous fetcher.

Transport is supplied separately through a trusted fetcher. It must verify
TLS/hostname, disable redirects/retries/credentials, and apply finite phase waits,
streaming byte bounds and cooperative result-acceptance checks. This layer checks
returned data and elapsed time, but cannot interrupt a hung synchronous DNS/OS
call. Do not automatically replace a provider while its old callback is blocked;
that would evade the concurrency bound. Live transport needs separate acceptance.

Only commercial AWS original/updated issuer profiles are supported. All numeric
limits are explicit deployment inputs; this module supplies no runtime defaults.
Unsupported JWK metadata rejects the complete document (including unrelated keys),
so absence is authoritative only after a completely eligible RSA/RS256 snapshot.
"""
from base64 import b64decode, urlsafe_b64encode
from dataclasses import dataclass, field
import json
import math
import re
import threading
import time
from types import MappingProxyType
from typing import Callable, Mapping, Protocol

from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers

from app.core.cognito_token_verifier import (
    KeyProviderUnavailable, TokenPolicyInvalid, TrustedVerificationKey,
    UnknownSigningKey,
)


def _positive(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and value > 0
    except (OverflowError, ValueError, TypeError):
        return False


def _kid(value):
    return (type(value) is str and 0 < len(value) <= 128
            and not any(c.isspace() or ord(c) < 32 for c in value))


@dataclass(frozen=True)
class CognitoIssuerProfile:
    region: str
    user_pool_id: str
    issuer_type: str
    issuer: str = field(init=False)
    jwks_url: str = field(init=False)

    def __post_init__(self):
        # Region partition is deliberately restricted; no endpoint/host override.
        if (type(self.region) is not str
                or re.fullmatch(r"(?:us|eu|ap|sa|ca|me|af|il|mx)-[a-z]+-[1-9][0-9]*", self.region) is None
                or type(self.user_pool_id) is not str
                or re.fullmatch(re.escape(self.region) + r"_[A-Za-z0-9]{1,55}", self.user_pool_id) is None
                or type(self.issuer_type) is not str
                or self.issuer_type not in ("original", "updated")):
            raise TokenPolicyInvalid()
        prefix = "cognito-idp" if self.issuer_type == "original" else "issuer-cognito-idp"
        issuer = f"https://{prefix}.{self.region}.amazonaws.com/{self.user_pool_id}"
        object.__setattr__(self, "issuer", issuer)
        object.__setattr__(self, "jwks_url", issuer + "/.well-known/jwks.json")


@dataclass(frozen=True)
class CognitoKeyProviderLimits:
    connect_timeout: float
    read_timeout: float
    total_timeout: float
    cache_ttl: float
    refresh_cooldown: float
    failure_backoff: float
    absence_window: float
    wait_timeout: float
    max_waiters: int
    max_response_bytes: int
    max_keys: int
    max_rsa_bits: int

    def __post_init__(self):
        durations = (self.connect_timeout, self.read_timeout, self.total_timeout,
                     self.cache_ttl, self.refresh_cooldown, self.failure_backoff,
                     self.absence_window, self.wait_timeout)
        integers = (self.max_waiters, self.max_response_bytes, self.max_keys, self.max_rsa_bits)
        if (not all(_positive(value) for value in durations)
                or any(type(value) is not int or value <= 0 for value in integers)
                or self.max_rsa_bits < 2048
                or self.wait_timeout > threading.TIMEOUT_MAX
                or self.absence_window > self.cache_ttl
                or self.connect_timeout > self.total_timeout
                or self.read_timeout > self.total_timeout):
            raise TokenPolicyInvalid()


@dataclass(frozen=True)
class JwksFetchRequest:
    url: str
    connect_timeout: float
    read_timeout: float
    total_timeout: float
    deadline: float
    max_response_bytes: int


@dataclass(frozen=True)
class JwksFetchResponse:
    status: int
    url: str
    body: bytes


class JwksFetcher(Protocol):
    def __call__(self, request: JwksFetchRequest) -> JwksFetchResponse:
        """Return bounded data with cooperative acceptance checks, not hard cancellation."""


@dataclass(frozen=True)
class _Snapshot:
    keys: Mapping[str, TrustedVerificationKey]
    fetched_at: float


def _unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate JSON field")
        result[name] = value
    return result


def _integer(value, max_bits):
    # Bound encoded size before decoding, then require canonical unsigned base64url.
    if (type(value) is not str or not value
            or len(value) > (max_bits + 7) // 8 * 4 // 3 + 4
            or re.fullmatch(r"[A-Za-z0-9_-]+", value) is None):
        raise ValueError("invalid RSA integer")
    decoded = b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    if (not decoded or decoded[0] == 0
            or urlsafe_b64encode(decoded).rstrip(b"=").decode("ascii") != value):
        raise ValueError("noncanonical RSA integer")
    number = int.from_bytes(decoded, "big")
    if number.bit_length() > max_bits:
        raise ValueError("oversized RSA integer")
    return number


def _parse(body, limits):
    document = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    if (type(document) is not dict or type(document.get("keys")) is not list
            or not 0 < len(document["keys"]) <= limits.max_keys):
        raise ValueError("invalid JWKS")
    keys = {}
    for item in document["keys"]:
        if (type(item) is not dict or not _kid(item.get("kid"))
                or item["kid"] in keys
                or item.get("kty") != "RSA" or item.get("alg") != "RS256"
                or item.get("use") != "sig"
                or any(name in item for name in ("d", "p", "q", "dp", "dq", "qi", "oth", "k", "jku", "x5u"))
                or ("key_ops" in item and item["key_ops"] != ["verify"])):
            raise ValueError("ineligible JWK")
        n = _integer(item.get("n"), limits.max_rsa_bits)
        e = _integer(item.get("e"), limits.max_rsa_bits)
        if n.bit_length() < 2048 or n % 2 == 0 or e < 3 or e % 2 == 0 or e >= n:
            raise ValueError("invalid RSA public key")
        key = RSAPublicNumbers(e, n).public_key()
        keys[item["kid"]] = TrustedVerificationKey(key, item["kid"])
    return MappingProxyType(keys)


class CognitoKeyProvider:
    """Synchronous provider: one issuer, immutable snapshots, finite admission.

    The injected clock must be a trusted monotonic source. Any observed clock
    regression/invalid value permanently poisons this instance, since its cache
    and deadlines can no longer be trusted. Recovery needs a trusted clock and
    completion of any old callback before instance replacement, or a separately
    controlled process restart; never abandon blocked work through automatic churn.
    """
    def __init__(self, profile: CognitoIssuerProfile, limits: CognitoKeyProviderLimits,
                 fetcher: JwksFetcher, *, clock: Callable[[], float] = time.monotonic):
        if (type(profile) is not CognitoIssuerProfile or type(limits) is not CognitoKeyProviderLimits
                or not callable(fetcher) or not callable(clock)):
            raise TokenPolicyInvalid()
        # Revalidate even deliberately tampered frozen input objects.
        try:
            validated_profile = CognitoIssuerProfile(profile.region, profile.user_pool_id, profile.issuer_type)
            if validated_profile != profile:
                raise TokenPolicyInvalid()
            validated_limits = CognitoKeyProviderLimits(**vars(limits))
        except Exception:
            raise TokenPolicyInvalid() from None
        self._profile = validated_profile
        self._limits = validated_limits
        self._fetcher = fetcher
        self._clock = clock
        self._condition = threading.Condition()
        self._snapshot = None
        self._inflight = False
        self._waiters = 0
        self._last_time = None
        self._clock_failed = False
        self._next_refresh = 0.0

    def _now(self):
        # Called only while holding the condition, serializing observed times.
        try:
            now = self._clock()
            if (self._clock_failed or type(now) not in (int, float)
                    or not math.isfinite(now) or now < 0
                    or (self._last_time is not None and now < self._last_time)):
                raise ValueError()
        except Exception:
            self._clock_failed = True
            raise KeyProviderUnavailable() from None
        self._last_time = now
        return now

    def _lookup(self, now, kid):
        snapshot = self._snapshot
        if snapshot is not None and now - snapshot.fetched_at < self._limits.cache_ttl:
            if kid in snapshot.keys:
                return snapshot.keys[kid]
            if now - snapshot.fetched_at < self._limits.absence_window:
                raise UnknownSigningKey()
        return None

    def __call__(self, issuer, kid):
        if type(issuer) is not str or issuer != self._profile.issuer or not _kid(kid):
            raise KeyProviderUnavailable()
        limits = self._limits
        with self._condition:
            now = self._now()
            found = self._lookup(now, kid)
            if found is not None:
                return found
            if self._inflight:
                if self._waiters >= limits.max_waiters:
                    raise KeyProviderUnavailable()
                self._waiters += 1
                try:
                    # Condition uses its own monotonic timeout so a frozen test
                    # clock cannot turn a wait into an unbounded queue.
                    self._condition.wait_for(lambda: not self._inflight,
                                             timeout=limits.wait_timeout)
                    found = self._lookup(self._now(), kid)
                    if found is not None:
                        return found
                    raise KeyProviderUnavailable()
                finally:
                    self._waiters -= 1
            if now < self._next_refresh:
                raise KeyProviderUnavailable()
            deadline = now + limits.total_timeout
            next_refresh = now + limits.refresh_cooldown
            if not math.isfinite(deadline) or not math.isfinite(next_refresh):
                raise KeyProviderUnavailable()
            self._inflight = True
            self._next_refresh = next_refresh
        try:
            request = JwksFetchRequest(self._profile.jwks_url, limits.connect_timeout,
                                       limits.read_timeout, limits.total_timeout, deadline,
                                       limits.max_response_bytes)
            # Every exception from the callback (even UnknownSigningKey) denotes
            # unavailability, never authoritative absence.
            response = self._fetcher(request)
            with self._condition:
                if self._now() >= deadline:
                    raise KeyProviderUnavailable()
            if (type(response) is not JwksFetchResponse or type(response.status) is not int
                    or response.status != 200 or type(response.url) is not str or response.url != request.url
                    or type(response.body) is not bytes
                    or len(response.body) > limits.max_response_bytes):
                raise KeyProviderUnavailable()
            keys = _parse(response.body, limits)
            with self._condition:
                completed = self._now()
                if completed >= deadline:
                    raise KeyProviderUnavailable()
                self._snapshot = _Snapshot(keys, completed)
        except BaseException as failure:
            with self._condition:
                try:
                    failed_at = self._now()
                    retry_at = failed_at + limits.failure_backoff
                    self._next_refresh = max(self._next_refresh, retry_at)
                    if not math.isfinite(retry_at):
                        self._clock_failed = True
                except Exception:
                    pass  # A clock failure already poisons the instance.
                finally:
                    self._inflight = False
                    self._condition.notify_all()
            if not isinstance(failure, Exception):
                raise
            raise KeyProviderUnavailable() from None
        with self._condition:
            self._inflight = False
            self._condition.notify_all()
            found = self._lookup(self._now(), kid)
            if found is not None:
                return found
            raise KeyProviderUnavailable()
