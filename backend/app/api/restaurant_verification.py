"""Applicant-only, authenticated restaurant verification boundary."""
import json
import logging
from collections.abc import Callable

from fastapi import APIRouter, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app.api.auth import bearer_credential
from app.core.cognito_token_verifier import (
    InvalidCredential, TokenPolicyInvalid, VerificationUnavailable, VerifiedCognitoIdentity,
)
from app.models.restaurant_verification import (
    RestaurantVerificationRequestRecord, RestaurantVerificationReview,
)
from app.schemas.restaurant_verification import (
    VerificationSubmit, VerificationSubmissionReceipt, VerificationStatus,
)
from app.services.restaurant_verification import (
    RestaurantVerificationError, get_own_verification_status, submit_verification_request,
)

_LOG = logging.getLogger(__name__)
_PATH = "/api/v1/onboarding/restaurant-verification"
_MAX_BODY = 8192
_DETAILS = {
    401: "Authentication required.", 403: "Access denied.",
    404: "Verification request not found.",
    409: "Verification request conflicts with an existing submission.",
    413: "Verification request too large.",
    422: "Unsupported verification request input.",
    500: "Unable to process restaurant verification.",
    503: "Restaurant verification unavailable.",
}


def _error(status):
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse({"detail": _DETAILS[status]}, status_code=status, headers=headers)


def _authenticate(token, runtime):
    if runtime is None:
        return _error(503)
    try:
        identity = runtime.verify(token)
    except InvalidCredential:
        return _error(401)
    except (TokenPolicyInvalid, VerificationUnavailable):
        return _error(503)
    except Exception as error:
        _LOG.warning("Verification authentication failed: %s", type(error).__name__)
        return _error(500)
    if type(identity) is not VerifiedCognitoIdentity:
        return _error(500)
    for value, limit in ((identity.issuer, 512), (identity.subject, 128)):
        if (type(value) is not str or not 0 < len(value) <= limit
                or any(char.isspace() or ord(char) < 32 for char in value)):
            return _error(500)
    return identity


def _raw(value, schema):
    if isinstance(value, schema):
        return dict(vars(value)) | (value.__pydantic_extra__ or {})
    return value


def _run_operation(factory, identity, submission):
    if not callable(factory):
        return _error(503)
    try:
        candidate = factory()
    except Exception:
        return _error(503)
    # Until ownership is established, this may be somebody else's Session.
    try:
        if (not isinstance(candidate, Session) or candidate.in_transaction()
                or candidate.new or candidate.dirty or candidate.deleted
                or getattr(candidate.get_bind, "__func__", None) is not Session.get_bind):
            return _error(500)
        engine = candidate.get_bind()
        if not isinstance(engine, Engine):
            return _error(500)
        for model in (RestaurantVerificationRequestRecord, RestaurantVerificationReview):
            if (candidate.get_bind(mapper=model) is not engine
                    or candidate.get_bind(clause=model.__table__) is not engine):
                return _error(500)
    except Exception:
        return _error(500)
    cleanup_failed = False
    process_control = None
    try:
        try:
            if submission is None:
                result = get_own_verification_status(candidate, identity)
                if result is None:
                    response = _error(404)
                else:
                    result = VerificationStatus.model_validate(
                        _raw(result, VerificationStatus))
                    response = JSONResponse(result.model_dump(mode="json"),
                                            headers={"Cache-Control": "no-store"})
            else:
                result = submit_verification_request(candidate, identity, submission)
                result = VerificationSubmissionReceipt.model_validate(
                    _raw(result, VerificationSubmissionReceipt))
                if result.command_ref != submission.command_ref:
                    raise ValueError("Receipt command mismatch")
                response = JSONResponse(result.model_dump(mode="json"), status_code=201,
                                        headers={"Cache-Control": "no-store"})
        except RestaurantVerificationError as error:
            response = _error({"request_conflict": 409, "commit_outcome_unknown": 503,
                               "verification_unavailable": 503}.get(error.code, 500))
        except Exception as error:
            _LOG.warning("Verification operation failed: %s", type(error).__name__)
            response = _error(500)
    except BaseException as error:
        process_control = error
        raise
    finally:
        cleanup_error = None
        for method in ("rollback", "close"):
            try:
                getattr(candidate, method)()
            except BaseException as error:
                if (cleanup_error is None or (isinstance(cleanup_error, Exception)
                                               and not isinstance(error, Exception))):
                    cleanup_error = error
        if cleanup_error is not None:
            if not isinstance(cleanup_error, Exception) and process_control is None:
                raise cleanup_error
            cleanup_failed = True
    return _error(503) if cleanup_failed else response


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("Non-finite JSON number")


def create_restaurant_verification_router(*, auth_runtime=None,
                                          auth_session_factory: Callable | None = None):
    router = APIRouter(tags=["restaurant-verification"])

    async def handle(request, *, submit):
        token = bearer_credential(request.scope["headers"])
        if token is None:
            return _error(401)
        try:
            identity = await run_in_threadpool(_authenticate, token, auth_runtime)
        except Exception:
            return _error(500)
        if isinstance(identity, JSONResponse):
            return identity
        if request.scope["query_string"]:
            return _error(422)
        submission = None
        if submit:
            media_types = [value for name, value in request.scope["headers"]
                           if name.lower() == b"content-type"]
            if (len(media_types) != 1
                    or media_types[0].split(b";", 1)[0].strip().lower() != b"application/json"):
                return _error(422)
            body = bytearray()
            try:
                async for chunk in request.stream():
                    if len(body) + len(chunk) > _MAX_BODY:
                        return _error(413)
                    body.extend(chunk)
                payload = json.loads(body.decode("utf-8"), object_pairs_hook=_object,
                                     parse_constant=_constant)
                if type(payload) is not dict:
                    return _error(422)
                submission = VerificationSubmit.model_validate(payload)
            except Exception:
                return _error(422)
        try:
            return await run_in_threadpool(_run_operation, auth_session_factory,
                                          identity, submission)
        except Exception:
            return _error(500)

    @router.post(_PATH, status_code=201, response_model=VerificationSubmissionReceipt,
                 openapi_extra={"requestBody": {"required": True, "content": {
                     "application/json": {"schema": VerificationSubmit.model_json_schema()}}}})
    async def submit(request: Request):
        return await handle(request, submit=True)

    @router.get(_PATH, response_model=VerificationStatus)
    async def status(request: Request):
        return await handle(request, submit=False)

    return router
