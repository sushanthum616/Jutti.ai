"""Offline, single-owner location observations; no provider source revision claim.

Calls must be serialized by one trusted same-process owner. Handles coordinate
reads only: they are not credentials, tenant authorization or durable checkpoints.
No provider client, persistence, capability activation or business writer exists.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Annotated, Literal

from pydantic import Field, StrictInt, model_validator

from app.contracts.common import ContractModel
from app.contracts.common import OpaqueId
from app.contracts.pos import Provider, SourceScope
from app.contracts.pos_snapshots import (
    LocationObservation, location_observation_fingerprint, parse_location_observation,
)
from app.integrations.pos.boundary import AdapterError, AdapterErrorCode

MAX_ISSUED_READS = 1000


class LocationObservationQuery(ContractModel):
    """An offline fixture read for one already-bound location, never source coverage."""
    scope: SourceScope
    source_generation: Annotated[StrictInt, Field(ge=1, le=2147483647)]
    profile_id: OpaqueId
    mode: Literal["location_observation_v1"] = "location_observation_v1"
    operation: Literal["locations"] = "locations"
    evidence: Literal["SIMULATED", "OFFLINE_FIXTURE"]

    @model_validator(mode="after")
    def explicit_fixture_evidence(self):
        simulated = self.scope.provider == Provider.SIMULATOR
        if simulated != (self.evidence == "SIMULATED"):
            raise ValueError("Fixture evidence differs from provider")
        return self

    @property
    def key(self):
        checked = _checked_query(self)
        content = json.dumps(checked.model_dump(mode="json"), sort_keys=True,
                             separators=(",", ":"), ensure_ascii=True)
        return sha256(content.encode()).hexdigest()


def _checked_query(value):
    result = None
    try:
        payload = value
        if isinstance(value, LocationObservationQuery):
            if set(vars(value)) - set(LocationObservationQuery.model_fields) or value.__pydantic_extra__:
                raise ValueError("Unexpected query fields")
            payload = dict(vars(value))
        if isinstance(payload, dict) and isinstance(payload.get("scope"), SourceScope):
            scope = payload["scope"]
            if set(vars(scope)) - set(SourceScope.model_fields) or scope.__pydantic_extra__:
                raise ValueError("Unexpected scope fields")
            payload = dict(payload, scope=dict(vars(scope)))
        result = LocationObservationQuery.model_validate(payload)
    except (ValueError, TypeError, AttributeError, OverflowError):
        pass
    if result is None:
        raise AdapterError(AdapterErrorCode.INVALID_RESPONSE)
    return result


class _ReadHandle:
    __slots__ = ()

    def __repr__(self):
        return "LocationReadHandle(private same-process coordination)"

    def __reduce__(self):
        raise TypeError("Location read handles cannot be serialized")

    def __copy__(self):
        return type(self)()

    def __deepcopy__(self, memo):
        return type(self)()


@dataclass(frozen=True)
class LocationObservationReceipt:
    accepted: bool
    replay: bool
    content_changed: bool
    observations_accepted: int


class LocationObservationPreview:
    """Bounded observations, requiring serialized calls by one trusted owner.

    A later accepted read can contain older cached provider data. The latest
    observation is not authoritative latest source state or proof of coverage.
    Only its normalized content is retained; prior handles retain status only.
    """
    def __init__(self, query: LocationObservationQuery):
        self._query = _checked_query(query)
        self._issued = {}
        self._active = None
        self._latest_handle = None
        self._latest = None
        self._latest_digest = None
        self._accepted_count = 0

    @property
    def query(self):
        return _checked_query(self._query)

    @property
    def issued_count(self):
        return len(self._issued)

    @property
    def accepted_count(self):
        return self._accepted_count

    @property
    def has_active_read(self):
        return self._active is not None

    @property
    def latest_observation(self):
        return None if self._latest is None else parse_location_observation(self._latest)

    def issue(self):
        if self._active is not None:
            raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)
        if len(self._issued) >= MAX_ISSUED_READS:
            raise AdapterError(AdapterErrorCode.CAPACITY_EXCEEDED)
        handle = _ReadHandle()
        self._issued[handle] = "active"
        self._active = handle
        return handle

    def _known(self, handle):
        # Exact object identity in this coordinator, not values in a caller model.
        if type(handle) is not _ReadHandle or handle not in self._issued:
            raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)

    def cancel(self, handle):
        self._known(handle)
        if handle is not self._active or self._issued[handle] != "active":
            raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
        self._issued[handle] = "cancelled"
        self._active = None

    def accept(self, handle, observation):
        self._known(handle)
        replay = handle is self._latest_handle and self._issued[handle] == "accepted"
        if not replay and (handle is not self._active or self._issued[handle] != "active"):
            raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)

        result = None
        code = None
        try:
            candidate = parse_location_observation(observation)
            scope = {key: getattr(candidate.identity, key) for key in SourceScope.model_fields}
            if scope != self._query.scope.model_dump():
                code = AdapterErrorCode.SOURCE_CONFLICT
            else:
                fingerprint = location_observation_fingerprint(candidate)
                result = candidate, fingerprint
        except (ValueError, TypeError, AttributeError, OverflowError):
            code = AdapterErrorCode.INVALID_RESPONSE
        if code is not None:
            raise AdapterError(code)
        candidate, fingerprint = result

        if replay:
            if fingerprint != self._latest_digest:
                raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)
            # Do not consume or alter a newer active read.
            return LocationObservationReceipt(False, True, False, self._accepted_count)

        changed = fingerprint != self._latest_digest
        # One local commit point: all content/scope checks completed.
        self._latest = candidate
        self._latest_digest = fingerprint
        self._latest_handle = handle
        self._issued[handle] = "accepted"
        self._active = None
        self._accepted_count += 1
        return LocationObservationReceipt(True, False, changed, self._accepted_count)
