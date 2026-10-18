"""Issuer-pinned synchronous HTTP adapter with bounded result acceptance.

The trusted clock must share the provider's monotonic domain. The total budget
rejects late results; it cannot interrupt DNS, OS work, or a blocked callback.
HTTPX phase timeouts are set initially, not dynamically rewritten mid-request.
"""
import math
import re
import time
from typing import Callable

import httpx

from app.core.cognito_key_provider import (
    CognitoIssuerProfile, CognitoKeyProviderLimits, JwksFetchRequest,
    JwksFetchResponse,
)
from app.core.cognito_token_verifier import KeyProviderUnavailable, TokenPolicyInvalid


def _build_transport():
    return httpx.HTTPTransport(verify=True, trust_env=False, retries=0, proxy=None)


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class HttpxJwksFetcher:
    """One fresh client and one GET per invocation; no cache or retry policy."""

    def __init__(self, profile: CognitoIssuerProfile, limits: CognitoKeyProviderLimits,
                 *, clock: Callable[[], float] = time.monotonic):
        try:
            if (type(profile) is not CognitoIssuerProfile
                    or type(limits) is not CognitoKeyProviderLimits or not callable(clock)):
                raise TokenPolicyInvalid()
            copied_profile = CognitoIssuerProfile(
                profile.region, profile.user_pool_id, profile.issuer_type)
            if vars(copied_profile) != vars(profile):
                raise TokenPolicyInvalid()
            copied_limits = CognitoKeyProviderLimits(**vars(limits))
        except Exception:
            raise TokenPolicyInvalid() from None
        self._profile = copied_profile
        self._limits = copied_limits
        self._clock = clock

    def __call__(self, request: JwksFetchRequest) -> JwksFetchResponse:
        transport = client = response = result = None
        failure = None
        last_time = None

        def now():
            nonlocal last_time
            value = self._clock()
            if (not _finite(value) or value < 0
                    or (last_time is not None and value < last_time)):
                raise KeyProviderUnavailable()
            last_time = value
            return value

        def remaining():
            budget = request.deadline - now()
            if budget <= 0:
                raise KeyProviderUnavailable()
            return budget

        try:
            limits = self._limits
            if (type(request) is not JwksFetchRequest
                    or type(request.url) is not str or request.url != self._profile.jwks_url
                    or any(not _finite(value) or value <= 0 for value in (
                        request.connect_timeout, request.read_timeout, request.total_timeout))
                    or request.connect_timeout != limits.connect_timeout
                    or request.read_timeout != limits.read_timeout
                    or request.total_timeout != limits.total_timeout
                    or type(request.max_response_bytes) is not int
                    or request.max_response_bytes != limits.max_response_bytes
                    or not _finite(request.deadline)):
                raise KeyProviderUnavailable()
            entered = now()
            if request.deadline <= entered or request.deadline > entered + limits.total_timeout:
                raise KeyProviderUnavailable()
            transport = _build_transport()
            budget = remaining()
            connect = min(request.connect_timeout, budget)
            timeout = httpx.Timeout(connect=connect, read=min(request.read_timeout, budget),
                                    write=connect, pool=connect)
            client = httpx.Client(transport=transport, timeout=timeout, trust_env=False,
                                  follow_redirects=False, auth=None, cookies=None,
                                  headers={"Accept-Encoding": "identity"})
            remaining()
            outbound = client.build_request("GET", self._profile.jwks_url)
            remaining()
            response = client.send(outbound, stream=True, auth=None, follow_redirects=False)
            remaining()
            if response.status_code != 200 or str(response.url) != self._profile.jwks_url:
                raise KeyProviderUnavailable()
            encodings = response.headers.get_list("content-encoding")
            if encodings and (len(encodings) != 1 or encodings[0].lower() != "identity"):
                raise KeyProviderUnavailable()
            lengths = response.headers.get_list("content-length")
            declared = None
            if lengths:
                if (len(lengths) != 1 or not lengths[0].isascii()
                        or re.fullmatch(r"[0-9]+", lengths[0]) is None):
                    raise KeyProviderUnavailable()
                # Compare bounded decimal strings before converting an untrusted integer.
                digits = lengths[0].lstrip("0") or "0"
                maximum = str(limits.max_response_bytes)
                if (len(digits) > len(maximum)
                        or (len(digits) == len(maximum) and digits > maximum)):
                    raise KeyProviderUnavailable()
                declared = int(digits)
            body = bytearray()
            chunks = iter(response.iter_raw())
            while True:
                remaining()
                try:
                    chunk = next(chunks)
                except StopIteration:
                    remaining()
                    break
                remaining()
                if type(chunk) is not bytes or len(chunk) > limits.max_response_bytes - len(body):
                    raise KeyProviderUnavailable()
                body.extend(chunk)
            if declared is not None and len(body) != declared:
                raise KeyProviderUnavailable()
            result = JwksFetchResponse(200, self._profile.jwks_url, bytes(body))
        except BaseException as error:
            failure = error
        finally:
            # Cleanup is unconditional even if a deadline/clock check fails. Preserve
            # process-control signals while still attempting every owned resource.
            resources = (response, client if client is not None else transport)
            for resource in resources:
                if resource is None:
                    continue
                for action in (remaining, resource.close):
                    try:
                        action()
                    except BaseException as error:
                        if failure is None or (isinstance(failure, Exception)
                                               and not isinstance(error, Exception)):
                            failure = error
            try:
                if result is not None:
                    remaining()
            except BaseException as error:
                if failure is None or (isinstance(failure, Exception)
                                       and not isinstance(error, Exception)):
                    failure = error
        if failure is not None:
            if not isinstance(failure, Exception):
                raise failure
            raise KeyProviderUnavailable() from None
        return result
