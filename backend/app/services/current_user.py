"""Read-only context resolution from an intended verified identity.

The caller MUST supply a newly created dedicated Engine-backed SQLAlchemy Session,
without an externally supplied Connection/transaction, and owns its lifetime. Runtime checks reject observed transaction/pending writes;
they cannot prove complete prior Session history. A later verified HTTP boundary
must establish identity provenance: constructing the dataclass proves no token
verification. Context is current only at this read snapshot, never a cached or
durable resource permission. No provisioning, activation or audit write occurs.
"""
from datetime import datetime

from pydantic import TypeAdapter
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.repositories.current_user import CurrentUserReadSessionError, get_current_user_rows
from app.schemas.current_user import CurrentUserRead, CurrentUserRestaurant, CurrentUserUser
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.user_identity import UserIdentitySnapshot


class CurrentUserInputError(Exception):
    def __init__(self):
        super().__init__("Invalid identity context input.")


class CurrentUserSessionError(Exception):
    def __init__(self):
        super().__init__("A new dedicated session is required.")


class CurrentUserAccessDenied(Exception):
    def __init__(self):
        super().__init__("Access denied.")


class CurrentUserInconsistent(Exception):
    def __init__(self):
        super().__init__("Unable to resolve account context.")


class CurrentUserUnavailable(Exception):
    def __init__(self):
        super().__init__("Authentication service unavailable.")


def _opaque(value, limit):
    return (type(value) is str and 0 < len(value) <= limit
            and not any(char.isspace() or ord(char) < 32 for char in value))


def resolve_current_user(session: Session, identity: VerifiedCognitoIdentity) -> CurrentUserRead:
    """Resolve exact verified identity using one fresh scalar read, without writes."""
    if (type(identity) is not VerifiedCognitoIdentity
            or not _opaque(identity.issuer, 512) or not _opaque(identity.subject, 128)):
        raise CurrentUserInputError()
    try:
        invalid_session = (not isinstance(session, Session) or session.in_transaction()
                           or bool(session.new) or bool(session.dirty) or bool(session.deleted))
    except Exception:
        raise CurrentUserSessionError() from None
    if invalid_session:
        raise CurrentUserSessionError()
    try:
        rows = get_current_user_rows(session, identity.issuer, identity.subject)
    except CurrentUserReadSessionError:
        raise CurrentUserSessionError() from None
    except Exception:
        raise CurrentUserUnavailable() from None
    if not rows:
        raise CurrentUserAccessDenied()
    if len(rows) != 1:
        raise CurrentUserInconsistent()
    try:
        row = rows[0]
        # Database facts must be typed values, not schema-coerced timestamp strings.
        if any(not isinstance(row[field], datetime) for field in ("created_at", "updated_at")):
            raise ValueError()
        snapshot = UserIdentitySnapshot.model_validate({
            "link_id": row["link_id"], "user_id": row["link_user_id"],
            "issuer": row["issuer"], "subject": row["subject"], "state": row["state"],
            "lifecycle_version": row["lifecycle_version"],
            "user_is_active": row["user_is_active"], "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        })
        identifier = TypeAdapter(IngredientIdentifier)
        user_id = identifier.validate_python(row["user_id"])
        membership = identifier.validate_python(row["user_restaurant_id"])
        restaurant_id = identifier.validate_python(row["restaurant_id"])
        if (snapshot.issuer != identity.issuer or snapshot.subject != identity.subject
                or snapshot.user_id != user_id or membership != restaurant_id):
            raise ValueError()
        # Validate required context before treating otherwise corrupt facts as denial.
        role = row["role"]
        if type(role) is not str or not 1 <= len(role) <= 50 or not role.strip() or "\x00" in role:
            raise ValueError()
        name = row["user_name"]
        if type(name) is not str or not 1 <= len(name) <= 150 or not name.strip() or "\x00" in name:
            raise ValueError()
        restaurant_context = CurrentUserRestaurant.model_validate({
            "id": restaurant_id, "name": row["restaurant_name"],
            "currency": row["currency"], "timezone": row["timezone"],
        })
    except Exception:
        raise CurrentUserInconsistent() from None
    if snapshot.state == "disabled" or not snapshot.user_is_active or role not in {"owner", "manager", "staff"}:
        raise CurrentUserAccessDenied()
    return CurrentUserRead(
        user=CurrentUserUser(id=user_id, name=name, role=role),
        restaurant=restaurant_context,
    )
