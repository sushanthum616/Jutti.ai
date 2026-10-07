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
REQUEST_TIMEOUT_SECONDS = 10.0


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


def _get(url: str, params: dict | None, client: httpx.Client | None) -> httpx.Response:
    if client is not None:
        return client.get(url, params=params)
    with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as default_client:
        return default_client.get(url, params=params)


def get_json(
    path: str,
    *,
    data_name: str,
    service: str,
    params: dict | None = None,
    client: httpx.Client | None = None,
    invalid_detail: str | None = None,
) -> Any:
    """GET {api_base_url}{path} and return the parsed JSON body.

    Raises BackendFailure with the result to return when the backend can't be
    reached, answers with a non-200 status, or sends a body that isn't JSON.
    A 422 becomes invalid_request when the caller's arguments can cause it
    (invalid_detail), otherwise data_unavailable.
    """
    try:
        response = _get(f"{api_base_url()}{path}", params, client)
    except httpx.HTTPError as exc:
        logger.warning("%s request failed (%s)", service, type(exc).__name__)
        raise BackendFailure(unavailable(data_name, f"the {service} could not be reached")) from None
    except (httpx.InvalidURL, ValueError) as exc:
        # Raised while building the request, e.g. a malformed URL or port in config.
        logger.error("RESTROPILOT_API_BASE_URL is not usable (%s)", type(exc).__name__)
        raise BackendFailure(
            unavailable(data_name, "the agent's backend configuration is invalid")
        ) from None

    if response.status_code != 200:
        logger.warning("%s request returned HTTP %s", service, response.status_code)
        if response.status_code == 404:
            raise BackendFailure(unavailable(data_name, "the restaurant was not found"))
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
