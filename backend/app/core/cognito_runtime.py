"""Explicit, offline composition of the existing Cognito verification components.

This factory selects no deployment configuration and performs no I/O. Retain its
result across requests; authorization and application wiring remain separate.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from app.core.cognito_jwks_http import HttpxJwksFetcher
from app.core.cognito_key_provider import CognitoKeyProvider
from app.core.cognito_token_verifier import (
    CognitoTokenPolicy, TokenPolicyInvalid, VerifiedCognitoIdentity,
    verify_cognito_access_token,
)


_UNSET = object()


@dataclass(frozen=True, slots=True, init=False)
class _CognitoRuntime:
    policy: CognitoTokenPolicy
    key_provider: CognitoKeyProvider
    wall_clock: Callable[[], datetime]

    def __new__(cls, *args, **kwargs):
        raise TypeError("use build_cognito_runtime")

    def verify(self, token: str) -> VerifiedCognitoIdentity:
        return verify_cognito_access_token(
            token, self.policy, self.key_provider, clock=self.wall_clock)


def build_cognito_runtime(
    *, profile=_UNSET, limits=_UNSET, token_issuer=_UNSET,
    interactive_client_ids=_UNSET, audience_mode=_UNSET,
    resource_audience=_UNSET, required_scopes=_UNSET, leeway=_UNSET,
    monotonic_clock=_UNSET, wall_clock=_UNSET,
) -> _CognitoRuntime:
    """Bind explicit trusted inputs without sampling clocks or fetching keys.

    Empty scopes, ordinary-mode None audience and zero leeway must be intentional
    inputs. Client IDs alone do not establish eligibility for interactive grants.
    The provider cache remains mutable within the immutable component bindings.
    """
    try:
        if (any(value is _UNSET for value in (
                profile, limits, token_issuer, interactive_client_ids,
                audience_mode, resource_audience, required_scopes, leeway,
                monotonic_clock, wall_clock))
                or not callable(monotonic_clock) or not callable(wall_clock)):
            raise TokenPolicyInvalid()
        # Give the fetcher the original objects: copying first could erase extra
        # profile fields or tampered derived URLs that its constructor rejects.
        fetcher = HttpxJwksFetcher(profile, limits, clock=monotonic_clock)
        provider = CognitoKeyProvider(profile, limits, fetcher, clock=monotonic_clock)
        policy = CognitoTokenPolicy(
            issuer=token_issuer, interactive_client_ids=interactive_client_ids,
            audience_mode=audience_mode, resource_audience=resource_audience,
            required_scopes=required_scopes, leeway=leeway)
        if policy.issuer != profile.issuer:
            raise TokenPolicyInvalid()
        runtime = object.__new__(_CognitoRuntime)
        object.__setattr__(runtime, "policy", policy)
        object.__setattr__(runtime, "key_provider", provider)
        object.__setattr__(runtime, "wall_clock", wall_clock)
        return runtime
    except Exception:
        raise TokenPolicyInvalid() from None
