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


def run_context_read(token, runtime, session_factory, operation, *,
                     error_response=_error, bound_models=()):
    """Run a trusted read in the verified context's owned Session on one worker.

    Only internal read handlers supply operation/models; these are not request
    inputs or an authorization framework. Writer transactions must stay separate.
    """
    if runtime is None or not callable(session_factory):
        return error_response(503)
    try:
        identity = runtime.verify(token)
    except InvalidCredential:
        return error_response(401)
    except (TokenPolicyInvalid, VerificationUnavailable):
        return error_response(503)
    except Exception:
        return error_response(500)
    if type(identity) is not VerifiedCognitoIdentity:
        return error_response(500)

    try:
        candidate = session_factory()
    except Exception:
        return error_response(503)
    # Ownership begins only for an observably fresh, conventional Engine-backed
    # Session. Never clean up an invalid factory result: it may be borrowed work.
    # These checks cannot prove history; the trusted factory must create anew.
    try:
        if (not isinstance(candidate, Session) or candidate.in_transaction()
                or candidate.new or candidate.dirty or candidate.deleted):
            return error_response(500)
        engine = candidate.get_bind()
        if not isinstance(engine, Engine):
            return error_response(500)
        if bound_models:
            # Public binding checks only: no connection, private bind-map access
            # or custom table routing. The trusted factory must create anew.
            if getattr(candidate.get_bind, "__func__", None) is not Session.get_bind:
                return error_response(500)
            for model in bound_models:
                if (candidate.get_bind(mapper=model) is not engine
                        or candidate.get_bind(clause=model.__table__) is not engine):
                    return error_response(500)
    except Exception:
        return error_response(500)
    session = candidate
    cleanup_failed = False
    process_control = None
    try:
        try:
            context = resolve_current_user(session, identity)
            # Revalidate even model_construct results and serialize within the boundary.
            context = CurrentUserRead.model_validate(context)
            response = operation(session, context)
        except CurrentUserAccessDenied:
            response = error_response(403)
        except CurrentUserUnavailable:
            response = error_response(503)
        except (CurrentUserInputError, CurrentUserSessionError, CurrentUserInconsistent):
            response = error_response(500)
        except Exception:
            response = error_response(500)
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
    return error_response(503) if cleanup_failed else response


def _resolve(token, runtime, session_factory):
    """Keep /me serialization and cleanup before its query/body checks."""
    def serialize_context(session, context):
        return JSONResponse(context.model_dump(mode="json"),
                            headers={"Cache-Control": "no-store"})

    return run_context_read(token, runtime, session_factory, serialize_context)


def bearer_credential(headers):
    """Extract one bounded ASCII Bearer value; never infer an actor from it."""
    credentials = [value for name, value in headers if name.lower() == b"authorization"]
    if len(credentials) != 1:
        return None
    match = _BEARER.fullmatch(credentials[0])
    if match is None or len(match[1]) > 16 * 1024:
        return None
    return match[1].decode("ascii")


def create_auth_router(*, auth_runtime=None, auth_session_factory: Callable | None = None):
    """Capture trusted inputs; require new Sessions with default Engine bindings.

    Mapper-only bindings may be rejected. Never discover configuration or treat
    this context endpoint as authorization for other resource routes.
    """
    router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

    @router.get("/me", response_model=CurrentUserRead)
    async def current_user(request: Request):
        token = bearer_credential(request.scope["headers"])
        if token is None:
            return _error(401)
        try:
            response = await run_in_threadpool(
                _resolve, token, auth_runtime, auth_session_factory)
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
