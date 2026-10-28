"""Explicitly injected, read-only authenticated account context boundary."""
import re
from collections.abc import Callable

from fastapi import APIRouter, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app.core.cognito_token_verifier import (
    InvalidCredential, TokenPolicyInvalid, VerificationUnavailable, VerifiedCognitoIdentity,
)
from app.schemas.current_user import CurrentUserRead
from app.services.current_user import (
    CurrentUserAccessDenied, CurrentUserInconsistent, CurrentUserInputError,
    CurrentUserSessionError, CurrentUserUnavailable, resolve_current_user,
)

_DETAILS = {
    401: "Authentication required.", 403: "Access denied.",
    503: "Authentication service unavailable.",
    500: "Unable to resolve account context.", 422: "Unsupported request input.",
}
_BEARER = re.compile(rb"(?i:Bearer) ([A-Za-z0-9._~+/-]+=*)\Z")


def _error(status):
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse({"detail": _DETAILS[status]}, status_code=status, headers=headers)


def _resolve(token, runtime, session_factory):
    """Keep blocking verification and the entire dedicated Session on one thread."""
    if runtime is None or not callable(session_factory):
        return _error(503)
    try:
        identity = runtime.verify(token)
    except InvalidCredential:
        return _error(401)
    except (TokenPolicyInvalid, VerificationUnavailable):
        return _error(503)
    except Exception:
        return _error(500)
    if type(identity) is not VerifiedCognitoIdentity:
        return _error(500)

    try:
        candidate = session_factory()
    except Exception:
        return _error(503)
    # Ownership begins only for an observably fresh, conventional Engine-backed
    # Session. Never clean up an invalid factory result: it may be borrowed work.
    # These checks cannot prove history; the trusted factory must create anew.
    try:
        if (not isinstance(candidate, Session) or candidate.in_transaction()
                or candidate.new or candidate.dirty or candidate.deleted
                or not isinstance(candidate.get_bind(), Engine)):
            return _error(500)
    except Exception:
        return _error(500)
    session = candidate
    cleanup_failed = False
    process_control = None
    try:
        try:
            context = resolve_current_user(session, identity)
            # Revalidate even model_construct results and serialize within the boundary.
            context = CurrentUserRead.model_validate(context)
            response = JSONResponse(context.model_dump(mode="json"),
                                    headers={"Cache-Control": "no-store"})
        except CurrentUserAccessDenied:
            response = _error(403)
        except CurrentUserUnavailable:
            response = _error(503)
        except (CurrentUserInputError, CurrentUserSessionError, CurrentUserInconsistent):
            response = _error(500)
        except Exception:
            response = _error(500)
    except BaseException as error:
        if not isinstance(error, Exception):
            process_control = error
        raise
    finally:
        cleanup_error = None
        for method in ("rollback", "close"):
            try:
                getattr(session, method)()
            except BaseException as error:
                if (cleanup_error is None
                        or (isinstance(cleanup_error, Exception)
                            and not isinstance(error, Exception))):
                    cleanup_error = error
        if cleanup_error is not None:
            # Always attempt both actions, preserving an in-flight process signal.
            if not isinstance(cleanup_error, Exception) and process_control is None:
                raise cleanup_error
            cleanup_failed = True
    return _error(503) if cleanup_failed else response


def create_auth_router(*, auth_runtime=None, auth_session_factory: Callable | None = None):
    """Capture trusted inputs; require new Sessions with default Engine bindings.

    Mapper-only bindings may be rejected. Never discover configuration or treat
    this context endpoint as authorization for other resource routes.
    """
    router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

    @router.get("/me", response_model=CurrentUserRead)
    async def current_user(request: Request):
        credentials = [value for name, value in request.scope["headers"]
                       if name.lower() == b"authorization"]
        if len(credentials) != 1:
            return _error(401)
        match = _BEARER.fullmatch(credentials[0])
        if match is None or len(match[1]) > 16 * 1024:
            return _error(401)
        try:
            response = await run_in_threadpool(
                _resolve, match[1].decode("ascii"), auth_runtime, auth_session_factory)
        except Exception:
            return _error(500)
        if response.status_code != 200:
            return response
        if request.scope["query_string"]:
            return _error(422)
        try:
            async for chunk in request.stream():
                if chunk:
                    return _error(422)
        except Exception:
            return _error(422)
        return response

    return router
