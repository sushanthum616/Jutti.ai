"""Shared HTTP plumbing for tools that read the team's backend API.

Every failure becomes an explicit error result for the model, never numbers,
and is logged by error class only.
"""

import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)

DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1"
# The development backend's sales summary reads every saved order on each request
# (~20,000 orders for Takeaway R2): about 2 s alone, and over 10 s when a question
# asks for several days at once (live QA 2026-12-03: 7 parallel days, 3-4 timed out).
REQUEST_TIMEOUT_SECONDS = 30.0


class BackendFailure(Exception):
    """Carries the error result a tool should return instead of data."""

    def __init__(self, result: dict):
        super().__init__(result["detail"])
        self.result = result


def unavailable(data_name: str, reason: str) -> dict:
    return {"error": "data_unavailable", "detail": f"{data_name} is unavailable: {reason}."}


def invalid_request(detail: str) -> dict:
    return {"error": "invalid_request", "detail": detail}


def api_base_url() -> str:
    return os.environ.get("RESTROPILOT_API_BASE_URL", DEFAULT_API_BASE_URL).rstrip("/")


def restaurant_id(data_name: str) -> int:
    """The configured restaurant. Scope comes from configuration, never from the model."""
    try:
        return int(os.environ.get("RESTROPILOT_RESTAURANT_ID", "1"))
    except ValueError:
        logger.error("RESTROPILOT_RESTAURANT_ID is not an integer")
        raise BackendFailure(
            unavailable(data_name, "the agent's restaurant configuration is invalid")
        ) from None


def _send(
    method: str, url: str, params: dict | None, body: Any, client: httpx.Client | None
) -> httpx.Response:
    if client is not None:
        return client.request(method, url, params=params, json=body)
    with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as default_client:
        return default_client.request(method, url, params=params, json=body)


def _not_found_reason(response: httpx.Response, service: str, not_found: dict[str, str] | None) -> str:
    """Why a 404 happened. Without a mapping, the caller's only scoped resource
    is the restaurant. With one, only the backend's exact detail text counts;
    any other 404 (a wrong route, a proxy) claims nothing about what is missing."""
    if not_found is None:
        return "the restaurant was not found"
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if isinstance(detail, str) and detail in not_found:
        return not_found[detail]
    return f"the {service} returned HTTP 404"


def get_json(
    path: str,
    *,
    data_name: str,
    service: str,
    params: dict | None = None,
    client: httpx.Client | None = None,
    invalid_detail: str | None = None,
    not_found: dict[str, str] | None = None,
) -> Any:
    """GET {api_base_url}{path} and return the parsed JSON body.

    Raises BackendFailure with the result to return when the backend can't be
    reached, answers with a non-200 status, or sends a body that isn't JSON.
    A 422 becomes invalid_request when the caller's arguments can cause it
    (invalid_detail), otherwise data_unavailable. not_found maps a 404's exact
    detail text to its explanation, for endpoints scoped below the restaurant.
    """
    return _request_json("GET", path, None, data_name=data_name, service=service, params=params,
                         client=client, invalid_detail=invalid_detail, not_found=not_found)


def post_json(
    path: str,
    body: Any,
    *,
    data_name: str,
    service: str,
    client: httpx.Client | None = None,
    invalid_detail: str | None = None,
    not_found: dict[str, str] | None = None,
) -> Any:
    """POST a JSON body for a read-only calculation (such as the shortage preview).

    Same failure handling as get_json.
    """
    return _request_json("POST", path, body, data_name=data_name, service=service, params=None,
                         client=client, invalid_detail=invalid_detail, not_found=not_found)


def send(
    method: str,
    path: str,
    body: Any = None,
    *,
    data_name: str,
    service: str,
    params: dict | None = None,
    client: httpx.Client | None = None,
) -> httpx.Response:
    """Send one request and return the response whatever its status, for callers
    that handle statuses themselves (such as stock receipts). Raises BackendFailure
    only when the backend can't be reached or the configuration is unusable."""
    try:
        return _send(method, f"{api_base_url()}{path}", params, body, client)
    except httpx.HTTPError as exc:
        logger.warning("%s request failed (%s)", service, type(exc).__name__)
        raise BackendFailure(unavailable(data_name, f"the {service} could not be reached")) from None
    except (httpx.InvalidURL, ValueError) as exc:
        # Raised while building the request, e.g. a malformed URL or port in config.
        logger.error("RESTROPILOT_API_BASE_URL is not usable (%s)", type(exc).__name__)
        raise BackendFailure(
            unavailable(data_name, "the agent's backend configuration is invalid")
        ) from None


def _request_json(
    method: str,
    path: str,
    body: Any,
    *,
    data_name: str,
    service: str,
    params: dict | None,
    client: httpx.Client | None,
    invalid_detail: str | None,
    not_found: dict[str, str] | None,
) -> Any:
    response = send(method, path, body, data_name=data_name, service=service, params=params, client=client)

    if response.status_code != 200:
        logger.warning("%s request returned HTTP %s", service, response.status_code)
        if response.status_code == 404:
            raise BackendFailure(unavailable(data_name, _not_found_reason(response, service, not_found)))
        if response.status_code == 422 and invalid_detail:
            raise BackendFailure(invalid_request(invalid_detail))
        raise BackendFailure(
            unavailable(data_name, f"the {service} returned HTTP {response.status_code}")
        )

    try:
        return response.json()
    except ValueError as exc:
        logger.warning("%s response was not JSON (%s)", service, type(exc).__name__)
        raise BackendFailure(unavailable(data_name, f"the {service} returned malformed data")) from None
