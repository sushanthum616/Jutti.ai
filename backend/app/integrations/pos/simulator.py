"""Labelled read-only simulator over RestroPilot-authored normalized fixtures.

No Square payloads, authentication, persistence, domain service or networking.
"""
from datetime import datetime
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, StrictInt, TypeAdapter, model_validator

from app.contracts.common import ContractModel, OpaqueId, UtcTime
from app.contracts.pos import (
    AuthenticationMethod, Capability, Feature, ObjectKind, Provider,
    ProviderCapabilities, ProviderDeclaration, SourceScope, Support,
    object_key, parse_pos_record,
)
from app.integrations.pos.boundary import (
    ALLOWED_KINDS, AdapterError, AdapterErrorCode, AdapterPage, PrivateCursor,
    ReadOperation, ReadQuery, Record, checked_cursor, checked_page, checked_query, digest,
)

PROFILE_ID = "simulator-v1"
_MAX_FIXTURE_BYTES = 2 * 1024 * 1024


class SimulatedEntry(ContractModel):
    operation: ReadOperation
    available_at: UtcTime
    records: tuple[Record, ...] = Field(min_length=1, max_length=1000)
    delivery_event_id: OpaqueId | None = None


class SimulatedFailure(ContractModel):
    operation: ReadOperation
    page_number: Annotated[StrictInt, Field(ge=1, le=1000)]
    code: AdapterErrorCode


class SimulatorFixture(ContractModel):
    format: Literal["restropilot-simulator-fixture-v1"]
    label: Literal["RESTROPILOT SANITIZED SIMULATOR - NOT A POS PROVIDER"]
    scope: SourceScope
    source_generation: Annotated[StrictInt, Field(ge=1, le=2147483647)]
    entries: tuple[SimulatedEntry, ...] = Field(max_length=1000)
    failures: tuple[SimulatedFailure, ...] = Field(default=(), max_length=100)
    unsupported_operations: frozenset[ReadOperation] = frozenset()

    @model_validator(mode="after")
    def sanitized_scope_and_records(self):
        if self.scope.provider != Provider.SIMULATOR or self.scope.environment.value != "simulated":
            raise ValueError("Simulator cannot impersonate another provider")
        failures=set()
        for failure in self.failures:
            key=(failure.operation,failure.page_number)
            if key in failures:raise ValueError("Duplicate simulated failure")
            failures.add(key)
        for entry in self.entries:
            seen=set();orders=[];lines=[]
            for raw in entry.records:
                record=parse_pos_record(raw.identity.object_kind,raw,features=frozenset(Feature))
                if raw.identity.object_kind not in ALLOWED_KINDS[entry.operation]:
                    raise ValueError("Wrong fixture operation")
                scope={key:getattr(record.identity,key) for key in SourceScope.model_fields}
                if scope!=self.scope.model_dump():raise ValueError("Foreign fixture scope")
                if record.revision.source_updated_at>entry.available_at:
                    raise ValueError("Availability predates source observation")
                key=object_key(record.identity)
                if key in seen:raise ValueError("Duplicate fixture object")
                seen.add(key)
                if record.identity.object_kind==ObjectKind.ORDER:orders.append(record)
                elif record.identity.object_kind==ObjectKind.ORDER_LINE:lines.append(record)
            if entry.operation==ReadOperation.ORDERS:
                if len(orders)!=1:raise ValueError("Each simulator order entry is a whole order snapshot")
                order=orders[0]
                if any(line.order_id!=order.identity.external_object_id or line.revision!=order.revision for line in lines):
                    raise ValueError("Simulator order children must share the declared snapshot revision")
        return self


def _checked_fixture(value) -> SimulatorFixture:
    result=None
    try:result=SimulatorFixture.model_validate(value)
    except (ValueError,TypeError,AttributeError,OverflowError):pass
    if result is None:raise AdapterError(AdapterErrorCode.PRIVACY_BOUNDARY_REJECTED)
    return result


def _visible_time(value) -> datetime:
    result=None
    try:result=TypeAdapter(UtcTime).validate_python(value)
    except (ValueError,TypeError,AttributeError,OverflowError):pass
    if result is None:raise AdapterError(AdapterErrorCode.INVALID_RESPONSE)
    return result


class SimulatorPosAdapter:
    """Immutable fixture reader. Cursors are internal verification continuations."""
    def __init__(self, fixture: SimulatorFixture | dict, *, visible_at: datetime):
        self._fixture=_checked_fixture(fixture)
        self._visible_at=_visible_time(visible_at)
        fixture_data=self._fixture.model_dump(mode="json", exclude={"failures"})
        fixture_data['unsupported_operations']=sorted(fixture_data['unsupported_operations'])
        self._fixture_key=digest(fixture_data)
        self._source_snapshot_key=digest({'fixture':self._fixture_key,'visible_at':self._visible_at.isoformat()})

    @classmethod
    def from_fixture(cls,path: str | Path,*,visible_at: datetime):
        data=None
        try:
            file=Path(path)
            with file.open("rb") as stream:
                body=stream.read(_MAX_FIXTURE_BYTES+1)
            if len(body)<=_MAX_FIXTURE_BYTES:data=json.loads(body.decode("utf-8"))
        except (OSError,UnicodeError,ValueError,TypeError):pass
        if data is None:raise AdapterError(AdapterErrorCode.INVALID_RESPONSE)
        return cls(data,visible_at=visible_at)

    def with_visibility(self,visible_at: datetime):
        return type(self)(self._fixture,visible_at=visible_at)

    def get_capabilities(self) -> ProviderDeclaration:
        unsupported=self._fixture.unsupported_operations
        supported=lambda op: Support.UNSUPPORTED if op in unsupported else Support.SUPPORTED
        return ProviderDeclaration(provider="simulator",environment="simulated",
            authentication_methods=(AuthenticationMethod.NONE,),capabilities=ProviderCapabilities(
                locations=supported(ReadOperation.LOCATIONS),catalog=supported(ReadOperation.CATALOG),
                menu_items=supported(ReadOperation.CATALOG),modifiers=supported(ReadOperation.CATALOG),
                orders=supported(ReadOperation.ORDERS),order_lines=supported(ReadOperation.ORDERS),
                transaction_status=supported(ReadOperation.TRANSACTIONS),refunds_voids=supported(ReadOperation.CORRECTIONS),
                inventory=Support.UNSUPPORTED,incremental_sync=Support.UNSUPPORTED,webhooks=Support.UNSUPPORTED))

    def _query(self,value) -> ReadQuery:
        query=checked_query(value)
        if query.scope!=self._fixture.scope:
            raise AdapterError(AdapterErrorCode.LOCATION_NOT_FOUND)
        if query.profile_id!=PROFILE_ID or query.source_generation!=self._fixture.source_generation:
            raise AdapterError(AdapterErrorCode.SCHEMA_MISMATCH)
        if (query.operation in self._fixture.unsupported_operations
                or query.operation==ReadOperation.TRANSACTIONS and Feature.TRANSACTION_STATUS not in query.features
                or query.operation==ReadOperation.CORRECTIONS and Feature.REFUNDS_VOIDS not in query.features):
            raise AdapterError(AdapterErrorCode.UNSUPPORTED_CAPABILITY)
        return query

    def _pages(self,query:ReadQuery):
        groups=[]
        for entry in self._fixture.entries:
            if entry.operation!=query.operation or entry.available_at>self._visible_at:continue
            if all(r.identity.object_kind==ObjectKind.MODIFIER for r in entry.records) and Feature.MODIFIERS not in query.features:continue
            if not all(query.window_start<=r.revision.source_updated_at<query.window_end for r in entry.records):continue
            groups.append(entry)
        pages=[];current=[];keys=set();count=0
        for entry in groups:
            entry_keys={object_key(r.identity) for r in entry.records}
            # Revisions of one source object are different pages, never mixed snapshots.
            different_event=current and entry.delivery_event_id!=current[0].delivery_event_id
            if current and (len(current)>=query.page_size or keys & entry_keys or count+len(entry.records)>1000 or different_event):
                pages.append(tuple(current));current=[];keys=set();count=0
            current.append(entry);keys.update(entry_keys);count+=len(entry.records)
        if current:pages.append(tuple(current))
        return tuple(pages) or ((),)

    def _token(self,query:ReadQuery,number:int):
        return "sim-"+digest({'query':query.key,'fixture':self._fixture_key,
            'visible_at':self._visible_at.isoformat(),'page':number})

    def read_page(self,query:ReadQuery,cursor:PrivateCursor|None=None)->AdapterPage:
        query=self._query(query)
        cursor=checked_cursor(cursor,query)
        number=1 if cursor is None else cursor.page_number
        if cursor is not None and cursor.value.get_secret_value()!=self._token(query,number):
            raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
        return self._page(query,number)

    def replay_page(self,query:ReadQuery,page_number:int)->AdapterPage:
        """Explicit repeat delivery for tests; never an HTTP operation or sync job."""
        query=self._query(query)
        if type(page_number) is not int or not 1<=page_number<=1000:
            raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
        return self._page(query,page_number)

    def _page(self,query:ReadQuery,number:int)->AdapterPage:
        pages=self._pages(query)
        if len(pages)>1000:raise AdapterError(AdapterErrorCode.CAPACITY_EXCEEDED)
        if number>len(pages):raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
        for failure in self._fixture.failures:
            if failure.operation==query.operation and failure.page_number==number:
                raise AdapterError(failure.code)
        groups=pages[number-1]
        records=[];complete=[]
        # Validate the entire page before creating a return value. No state is mutated.
        failed=False
        try:
            for group in groups:
                for raw in group.records:
                    record=parse_pos_record(raw.identity.object_kind,raw,features=query.features)
                    records.append(record)
                    if record.identity.object_kind==ObjectKind.ORDER:complete.append(record.identity.external_object_id)
        except (ValueError,TypeError,AttributeError,OverflowError):failed=True
        if failed:raise AdapterError(AdapterErrorCode.PRIVACY_BOUNDARY_REJECTED)
        next_cursor=None
        if number<len(pages):
            next_cursor=PrivateCursor(query_key=query.key,page_number=number+1,value=SecretStr(self._token(query,number+1)))
        event_id=groups[0].delivery_event_id if groups else None
        return checked_page(dict(query=query,page_number=number,source_snapshot_key=self._source_snapshot_key,records=tuple(records),
            complete_order_ids=tuple(complete),next_cursor=next_cursor,delivery_event_id=event_id,evidence="SIMULATED"))
