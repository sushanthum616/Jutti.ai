"""Pure projection of a single-location Square Sandbox response, diagnostic only.

Caller-supplied scope is an expected identity, never tenant authorization. The
result does not attest transport, permissions, freshness or provider revisions.
No transport, admission, preview wiring or operational effects are introduced.
"""
from dataclasses import dataclass, field
import json

from app.contracts.pos import Environment, ObjectKind, Provider, SourceIdentity, SourceScope
from app.contracts.pos_snapshots import LocationObservation, parse_location_observation
from app.integrations.pos.boundary import AdapterError, AdapterErrorCode

MAX_BYTES = 256 * 1024


@dataclass(frozen=True, slots=True)
class SquareLocationDiagnostic:
    """Validated values with fixed diagnostic provenance, not an admission token.

    The wrapper is not an observation accepted by the offline preview. Its nested
    value is extractable: this does not prevent a caller deliberately relabeling it.
    """

    observation: LocationObservation = field(repr=False)
    origin: str = field(init=False, default="UNVERIFIED")
    evidence: str = field(init=False, default="DIAGNOSTIC_ONLY")


class _ProjectionFailure(ValueError):
    def __init__(self, code: AdapterErrorCode):
        self.code = code
        super().__init__(code.value)


def _checked_scope(scope):
    # Revalidate raw retained fields rather than silently dropping copied extras.
    # Subclasses may introduce data or behavior outside this deliberately small API.
    if (type(scope) is not SourceScope
            or set(vars(scope)) != set(SourceScope.model_fields)
            or scope.__pydantic_extra__):
        raise _ProjectionFailure(AdapterErrorCode.INVALID_RESPONSE)
    checked = SourceScope.model_validate(dict(vars(scope)))
    if checked.provider != Provider.SQUARE or checked.environment != Environment.SANDBOX:
        raise _ProjectionFailure(AdapterErrorCode.INVALID_RESPONSE)
    return checked


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise _ProjectionFailure(AdapterErrorCode.INVALID_RESPONSE)
        value[key] = item
    return value


def _nonfinite(_):
    raise _ProjectionFailure(AdapterErrorCode.INVALID_RESPONSE)


def _decode(payload):
    if type(payload) not in (str, bytes):
        raise _ProjectionFailure(AdapterErrorCode.INVALID_RESPONSE)
    if len(payload) > MAX_BYTES:
        raise _ProjectionFailure(AdapterErrorCode.CAPACITY_EXCEEDED)
    encoded = payload.encode("utf-8") if type(payload) is str else payload
    if len(encoded) > MAX_BYTES:
        raise _ProjectionFailure(AdapterErrorCode.CAPACITY_EXCEEDED)
    return json.loads(encoded.decode("utf-8"), object_pairs_hook=_unique_object,
                      parse_constant=_nonfinite)


def _object(value, keys):
    if type(value) is not dict:
        raise _ProjectionFailure(AdapterErrorCode.INVALID_RESPONSE)
    if set(value) - keys:
        raise _ProjectionFailure(AdapterErrorCode.PRIVACY_BOUNDARY_REJECTED)
    if set(value) != keys:
        raise _ProjectionFailure(AdapterErrorCode.INVALID_RESPONSE)
    return value


def _string(value):
    if type(value) is not str or not value:
        raise _ProjectionFailure(AdapterErrorCode.INVALID_RESPONSE)
    # JSON escapes must not smuggle unpaired surrogates past UTF-8 decoding.
    value.encode("utf-8")
    return value


def _project(payload, scope):
    checked = _checked_scope(scope)
    value = _decode(payload)
    # This exact projection permits no errors member, even an empty collection.
    if type(value) is dict and "errors" in value:
        raise _ProjectionFailure(AdapterErrorCode.PARTIAL_RESPONSE)
    envelope = _object(value, {"data"})
    data = _object(envelope["data"], {"currentMerchant"})
    merchant = _object(data["currentMerchant"], {"id", "mainLocation"})
    location = _object(merchant["mainLocation"], {"id", "name", "timezone", "currency"})
    _string(merchant["id"])
    for item in location.values():
        _string(item)
    if (merchant["id"] != checked.external_merchant_id
            or location["id"] != checked.external_location_id):
        raise _ProjectionFailure(AdapterErrorCode.SOURCE_CONFLICT)

    identity = SourceIdentity.model_validate(dict(
        checked.model_dump(), object_kind=ObjectKind.LOCATION,
        external_object_id=checked.external_location_id,
    ))
    observation = parse_location_observation(dict(
        identity=identity, name=location["name"], timezone=location["timezone"],
        currency=location["currency"],
    ))
    return SquareLocationDiagnostic(observation)


def project_square_location_response(
    payload: str | bytes, scope: SourceScope,
) -> SquareLocationDiagnostic:
    """Validate the exact approved projection without admitting a provider read.

    Accept JSON text/UTF-8 bytes only so duplicate keys cannot be lost before
    validation. No dictionaries, caller evidence flags, defaults or source
    timestamps are accepted. Existing contracts validate the normalized values.
    """
    result = None
    code = AdapterErrorCode.INVALID_RESPONSE
    try:
        result = _project(payload, scope)
    except _ProjectionFailure as error:
        code = error.code
    except (ValueError, TypeError, AttributeError, KeyError, UnicodeError,
            RecursionError, OverflowError):
        pass
    # Raw helpers' exception frames have left scope. Never attach their context
    # or retain rejected input in the final adapter-error traceback frame.
    payload = None
    scope = None
    if result is None:
        raise AdapterError(code)
    return result
