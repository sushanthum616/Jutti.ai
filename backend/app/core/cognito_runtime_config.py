"""Load one explicitly selected trusted local JSON file into a Cognito runtime.

Retain the returned runtime across requests. File selection and application wiring
belong to the caller; client allowlists do not prove interactive grant eligibility.
"""
import json
from pathlib import Path

from app.core.cognito_key_provider import CognitoIssuerProfile, CognitoKeyProviderLimits
from app.core.cognito_runtime import build_cognito_runtime
from app.core.cognito_token_verifier import TokenPolicyInvalid


_MAX_CONFIG_BYTES = 64 * 1024
_PROFILE_FIELDS = frozenset({"region", "user_pool_id", "issuer_type"})
_POLICY_FIELDS = frozenset({
    "issuer", "interactive_client_ids", "audience_mode", "resource_audience",
    "required_scopes", "leeway",
})
_LIMIT_FIELDS = frozenset({
    "connect_timeout", "read_timeout", "total_timeout", "cache_ttl",
    "refresh_cooldown", "failure_backoff", "absence_window", "wait_timeout",
    "max_waiters", "max_response_bytes", "max_keys", "max_rsa_bits",
})


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("nonstandard JSON constant")


def _exact_object(value, names):
    if type(value) is not dict or value.keys() != names:
        raise TokenPolicyInvalid()
    return value


def load_cognito_runtime(config_path, *, monotonic_clock, wall_clock):
    """Read at most 64 KiB plus one byte and compose explicit validated inputs.

    No environment lookup, path expansion, discovery, fallback or clock sampling
    occurs. The existing constructors validate values and pin derived endpoints.
    Ordinary loading failures expose only the token-policy error boundary.
    """
    try:
        with Path(config_path).open("rb") as source:
            body = source.read(_MAX_CONFIG_BYTES + 1)
        if len(body) > _MAX_CONFIG_BYTES:
            raise TokenPolicyInvalid()
        document = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_object,
                              parse_constant=_reject_constant)
        _exact_object(document, {"profile", "token_policy", "limits"})
        profile = _exact_object(document["profile"], _PROFILE_FIELDS)
        policy = _exact_object(document["token_policy"], _POLICY_FIELDS)
        limits = _exact_object(document["limits"], _LIMIT_FIELDS)
        return build_cognito_runtime(
            profile=CognitoIssuerProfile(**profile),
            limits=CognitoKeyProviderLimits(**limits),
            token_issuer=policy["issuer"],
            interactive_client_ids=policy["interactive_client_ids"],
            audience_mode=policy["audience_mode"],
            resource_audience=policy["resource_audience"],
            required_scopes=policy["required_scopes"], leeway=policy["leeway"],
            monotonic_clock=monotonic_clock, wall_clock=wall_clock)
    except Exception:
        raise TokenPolicyInvalid() from None
