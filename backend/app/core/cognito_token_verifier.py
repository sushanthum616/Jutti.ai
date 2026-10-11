"""Offline signed identity verification; no key fetching or authorization.

PyJWT verifies RS256 and required claims. Strict temporal checks run after the
signature, using a trusted server clock, without unsupported current_time options.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Literal, Protocol
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey


class InvalidCredential(Exception):
    def __init__(self):
        super().__init__("invalid credential")


class VerificationUnavailable(Exception):
    def __init__(self):
        super().__init__("verification unavailable")


class KeyProviderUnavailable(VerificationUnavailable):
    pass


class TokenPolicyInvalid(Exception):
    def __init__(self):
        super().__init__("invalid token verification policy")


class UnknownSigningKey(Exception):
    """Authoritative provider result: the pinned issuer has no such key."""


def _opaque(value, limit):
    return (type(value) is str and 0 < len(value) <= limit
            and not any(char.isspace() or ord(char) < 32 for char in value))


def _scope(value):
    return (_opaque(value, 512)
            and all(0x21 <= ord(char) <= 0x7E and char not in {'"', "\\"} for char in value))


def _frozen_strings(values, validator, *, nonempty):
    if not isinstance(values, (set, frozenset, list, tuple)):
        raise TokenPolicyInvalid()
    if (nonempty and not values) or any(not validator(value) for value in values):
        raise TokenPolicyInvalid()
    return frozenset(values)


@dataclass(frozen=True)
class CognitoTokenPolicy:
    issuer: str
    interactive_client_ids: frozenset[str]
    audience_mode: Literal["ordinary", "resource_bound"]
    required_scopes: frozenset[str]
    resource_audience: str | None = None
    leeway: int = 0

    def __post_init__(self):
        try:
            issuer = urlsplit(self.issuer) if _opaque(self.issuer, 512) else None
            if (issuer is None or issuer.scheme != "https" or not issuer.hostname
                    or issuer.username is not None or issuer.password is not None
                    or issuer.query or issuer.fragment or "?" in self.issuer or "#" in self.issuer
                    or self.audience_mode not in {"ordinary", "resource_bound"}
                    or type(self.leeway) is not int or not 0 <= self.leeway <= 60):
                raise TokenPolicyInvalid()
            issuer.port  # Validate malformed port configuration.
            clients = _frozen_strings(self.interactive_client_ids,
                                      lambda value: _opaque(value, 512), nonempty=True)
            scopes = _frozen_strings(self.required_scopes, _scope, nonempty=False)
            if self.audience_mode == "ordinary":
                if self.resource_audience is not None:
                    raise TokenPolicyInvalid()
            elif not _opaque(self.resource_audience, 2048):
                raise TokenPolicyInvalid()
            object.__setattr__(self, "interactive_client_ids", clients)
            object.__setattr__(self, "required_scopes", scopes)
        except (ValueError, TypeError, AttributeError):
            raise TokenPolicyInvalid() from None


@dataclass(frozen=True)
class TrustedVerificationKey:
    key: RSAPublicKey
    kid: str
    algorithm: str = "RS256"
    use: str = "sig"


class PublicKeyProvider(Protocol):
    def __call__(self, issuer: str, kid: str) -> RSAPublicKey | TrustedVerificationKey | None:
        """Resolve only trusted issuer-pinned keys, never token key URLs."""


@dataclass(frozen=True)
class VerifiedCognitoIdentity:
    issuer: str
    subject: str


def _utc_now():
    return datetime.now(timezone.utc)


def _validated_policy(policy):
    if type(policy) is not CognitoTokenPolicy:
        raise TokenPolicyInvalid()
    try:
        validated = CognitoTokenPolicy(
            issuer=policy.issuer, interactive_client_ids=policy.interactive_client_ids,
            audience_mode=policy.audience_mode, required_scopes=policy.required_scopes,
            resource_audience=policy.resource_audience, leeway=policy.leeway)
        if (type(policy.interactive_client_ids) is not frozenset
                or type(policy.required_scopes) is not frozenset):
            raise TokenPolicyInvalid()
        return validated
    except Exception:
        raise TokenPolicyInvalid() from None


def _verification_key(provider, issuer, kid):
    try:
        result = provider(issuer, kid)
    except UnknownSigningKey:
        raise InvalidCredential() from None
    except Exception:
        raise KeyProviderUnavailable() from None
    if result is None:
        raise InvalidCredential()
    try:
        if isinstance(result, TrustedVerificationKey):
            if result.kid != kid or result.algorithm != "RS256" or result.use != "sig":
                raise KeyProviderUnavailable()
            result = result.key
        if not isinstance(result, RSAPublicKey) or result.key_size < 2048:
            raise KeyProviderUnavailable()
    except Exception:
        raise KeyProviderUnavailable() from None
    return result


def _claims_identity(claims, policy, clock):
    for name in ("exp", "iat"):
        if type(claims.get(name)) is not int:
            raise InvalidCredential()
    if "nbf" in claims and type(claims["nbf"]) is not int:
        raise InvalidCredential()
    if (claims["exp"] <= claims["iat"]
            or ("nbf" in claims and claims["nbf"] >= claims["exp"])):
        raise InvalidCredential()
    try:
        now = clock()
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Unavailable trusted clock")
        timestamp = now.timestamp()
    except Exception:
        raise VerificationUnavailable() from None
    if (claims["exp"] <= timestamp - policy.leeway
            or claims["iat"] > timestamp + policy.leeway
            or ("nbf" in claims and claims["nbf"] > timestamp + policy.leeway)):
        raise InvalidCredential()
    if (type(claims.get("iss")) is not str or claims["iss"] != policy.issuer
            or not _opaque(claims.get("sub"), 128) or claims.get("token_use") != "access"
            or type(claims.get("client_id")) is not str
            or claims["client_id"] not in policy.interactive_client_ids):
        raise InvalidCredential()
    if policy.audience_mode == "ordinary":
        if "aud" in claims:
            raise InvalidCredential()
    elif type(claims.get("aud")) is not str or claims["aud"] != policy.resource_audience:
        raise InvalidCredential()
    if "scope" not in claims:
        if policy.required_scopes:
            raise InvalidCredential()
    else:
        scope = claims["scope"]
        if (type(scope) is not str or not scope or scope.strip() != scope
                or any(not _scope(part) for part in scope.split(" "))):
            raise InvalidCredential()
        if not policy.required_scopes.issubset(frozenset(scope.split(" "))):
            raise InvalidCredential()
    return VerifiedCognitoIdentity(issuer=claims["iss"], subject=claims["sub"])


def verify_cognito_access_token(
    token: str, policy: CognitoTokenPolicy, key_provider: PublicKeyProvider,
    *, clock: Callable[[], datetime] = _utc_now,
) -> VerifiedCognitoIdentity:
    """Verify identity only; PostgreSQL authorization remains separate."""
    policy = _validated_policy(policy)
    if not callable(key_provider) or not callable(clock):
        raise TokenPolicyInvalid()
    if (type(token) is not str or not token or len(token) > 16 * 1024
            or not token.isascii() or any(char.isspace() for char in token)):
        raise InvalidCredential()
    parts = token.split(".")
    if len(parts) != 3 or not all(parts) or len(parts[0]) > 4096:
        raise InvalidCredential()
    try:
        header = jwt.get_unverified_header(token)
        if (header.get("alg") != "RS256" or not _opaque(header.get("kid"), 128)
                or any(name in header for name in ("crit", "jku", "x5u", "jwk", "x5c", "b64"))):
            raise InvalidCredential()
    except Exception:
        raise InvalidCredential() from None
    key = _verification_key(key_provider, policy.issuer, header["kid"])
    try:
        claims = jwt.decode(
            token, key=key, algorithms=["RS256"], issuer=policy.issuer,
            audience=policy.resource_audience,
            options={
                "require": ["exp", "iat", "iss", "sub", "token_use", "client_id"]
                           + (["aud"] if policy.audience_mode == "resource_bound" else []),
                "verify_exp": False, "verify_iat": False, "verify_nbf": False,
                "verify_aud": True, "strict_aud": True, "verify_sub": True,
            })
        return _claims_identity(claims, policy, clock)
    except TokenPolicyInvalid:
        raise TokenPolicyInvalid() from None
    except VerificationUnavailable:
        raise VerificationUnavailable() from None
    except Exception:
        raise InvalidCredential() from None
