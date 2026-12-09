"""Provider-neutral, bounded adapter pages. No raw provider types cross here."""
from enum import StrEnum
from hashlib import sha256
import json
from typing import Annotated, Literal, Protocol, Union, runtime_checkable
from types import MappingProxyType

from pydantic import Field, SecretStr, StrictInt, field_validator, model_validator

from app.contracts.common import ContractModel, OpaqueId, UtcTime
from app.contracts.pos import (
    CatalogCategory, CatalogItem, CatalogVariant, ExternalOrder, ExternalOrderLine,
    Feature, Modifier, ObjectKind, PosFact, ProviderDeclaration, RefundVoidFact,
    RestaurantLocation, SourceScope, TransactionFact, object_key, parse_pos_record,
    validate_order_bundle,
)


class AdapterErrorCode(StrEnum):
    AUTH_FAILED = "AUTH_FAILED"
    RATE_LIMITED = "RATE_LIMITED"
    TIMEOUT = "TIMEOUT"
    PARTIAL_RESPONSE = "PARTIAL_RESPONSE"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    UNSUPPORTED_CAPABILITY = "UNSUPPORTED_CAPABILITY"
    SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
    PRIVACY_BOUNDARY_REJECTED = "PRIVACY_BOUNDARY_REJECTED"
    LOCATION_NOT_FOUND = "LOCATION_NOT_FOUND"
    SOURCE_CONFLICT = "SOURCE_CONFLICT"
    CURSOR_REJECTED = "CURSOR_REJECTED"
    CAPACITY_EXCEEDED = "CAPACITY_EXCEEDED"


class AdapterError(ValueError):
    """Only a finite safe code. Never attach a response, token or provider error."""
    def __init__(self, code: AdapterErrorCode):
        selected = AdapterErrorCode.INVALID_RESPONSE
        try: selected = AdapterErrorCode(code)
        except (ValueError, TypeError): pass
        self.code = selected
        super().__init__(selected.value)


class ReadOperation(StrEnum):
    LOCATIONS = "locations"
    CATALOG = "catalog"
    ORDERS = "orders"
    TRANSACTIONS = "transactions"
    CORRECTIONS = "corrections"


class ReadQuery(ContractModel):
    scope: SourceScope
    operation: ReadOperation
    window_start: UtcTime
    window_end: UtcTime
    page_size: Annotated[StrictInt, Field(ge=1, le=100)] = 20
    source_generation: Annotated[StrictInt, Field(ge=1, le=2147483647)]
    profile_id: OpaqueId
    features: frozenset[Feature] = frozenset()

    @model_validator(mode="after")
    def bounded_window(self):
        duration = (self.window_end-self.window_start).total_seconds()
        if not 0 < duration <= 31*86400:
            raise ValueError("A positive window of at most 31 days is required")
        return self

    @property
    def key(self):
        data=self.model_dump(mode="json");data['features']=sorted(data['features'])
        return digest(data)


def digest(value) -> str:
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()


class PrivateCursor(ContractModel):
    """Server-internal continuation. Value excluded from repr and serialization."""
    query_key: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    page_number: Annotated[StrictInt, Field(ge=2, le=1000)]
    value: SecretStr = Field(exclude=True, repr=False)

    @field_validator("value")
    @classmethod
    def bounded_value(cls,value):
        text=value.get_secret_value()
        if not 0 < len(text) <= 2048 or any(ord(c)<32 or ord(c)>126 for c in text):
            raise ValueError("Invalid private continuation")
        return value

    @property
    def token_key(self):
        return digest({'query':self.query_key,'token':self.value.get_secret_value()})


Record = Union[RestaurantLocation, CatalogCategory, CatalogItem, CatalogVariant,
               Modifier, ExternalOrder, ExternalOrderLine, TransactionFact, RefundVoidFact]

ALLOWED_KINDS = MappingProxyType({
    ReadOperation.LOCATIONS: frozenset({ObjectKind.LOCATION}),
    ReadOperation.CATALOG: frozenset({ObjectKind.CATEGORY,ObjectKind.ITEM,ObjectKind.VARIANT,ObjectKind.MODIFIER}),
    ReadOperation.ORDERS: frozenset({ObjectKind.ORDER,ObjectKind.ORDER_LINE}),
    ReadOperation.TRANSACTIONS: frozenset({ObjectKind.TRANSACTION}),
    ReadOperation.CORRECTIONS: frozenset({ObjectKind.REFUND_VOID}),
})


class AdapterPage(ContractModel):
    query: ReadQuery
    source_snapshot_key: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    page_number: Annotated[StrictInt, Field(ge=1, le=1000)]
    records: tuple[Record, ...] = Field(max_length=1000)
    # For orders each page holds whole snapshots, never half an order's lines.
    complete_order_ids: tuple[OpaqueId, ...] = Field(default=(),max_length=100)
    next_cursor: PrivateCursor | None = None
    delivery_event_id: OpaqueId | None = None
    evidence: Literal["SIMULATED", "SCHEMA_VERIFIED_FIXTURE"]

    @model_validator(mode="after")
    def normalized_scope_and_bundles(self):
        seen=set();orders={};lines={}
        for raw in self.records:
            kind=raw.identity.object_kind
            record=parse_pos_record(kind,raw,features=self.query.features)
            if kind not in ALLOWED_KINDS[self.query.operation]:
                raise ValueError("Wrong record kind for operation")
            actual={k:getattr(record.identity,k) for k in SourceScope.model_fields}
            if actual!=self.query.scope.model_dump():
                raise ValueError("Record source scope differs from query")
            if not self.query.window_start <= record.revision.source_updated_at < self.query.window_end:
                raise ValueError("Record is outside the declared source-update window")
            key=object_key(record.identity)
            if key in seen:raise ValueError("Duplicate object within page")
            seen.add(key)
            if kind==ObjectKind.ORDER:orders[record.identity.external_object_id]=record
            elif kind==ObjectKind.ORDER_LINE:lines.setdefault(record.order_id,[]).append(record)
        if self.query.operation==ReadOperation.ORDERS:
            if len(orders) > self.query.page_size:
                raise ValueError("Too many order snapshots for this page")
            if len(set(self.complete_order_ids))!=len(self.complete_order_ids) or set(orders)!=set(self.complete_order_ids) or not set(lines)<=set(orders):
                raise ValueError("Order snapshot is incomplete")
            for order_id,order in orders.items():
                validate_order_bundle(order,tuple(lines.get(order_id,())))
        elif self.complete_order_ids:
            raise ValueError("Order completeness only applies to order pages")
        if self.next_cursor is not None and (self.next_cursor.query_key!=self.query.key or self.next_cursor.page_number!=self.page_number+1):
            raise ValueError("Continuation differs from source contract")
        if self.query.scope.provider.value=='simulator' and self.evidence!='SIMULATED':
            raise ValueError("Simulator must be labelled")
        return self


@runtime_checkable
class PosReadAdapter(Protocol):
    def get_capabilities(self) -> ProviderDeclaration: ...
    def read_page(self, query: ReadQuery, cursor: PrivateCursor | None = None) -> AdapterPage: ...


def checked_query(value) -> ReadQuery:
    result=None
    try: result=ReadQuery.model_validate(value)
    except (ValueError,TypeError,AttributeError,OverflowError):pass
    if result is None:raise AdapterError(AdapterErrorCode.INVALID_RESPONSE)
    return result


def checked_page(value) -> AdapterPage:
    result=None
    try: result=AdapterPage.model_validate(value)
    except (ValueError,TypeError,AttributeError,OverflowError):pass
    if result is None:raise AdapterError(AdapterErrorCode.INVALID_RESPONSE)
    return result


def checked_cursor(value,query:ReadQuery) -> PrivateCursor | None:
    if value is None:return None
    result=None
    try: result=PrivateCursor.model_validate(value)
    except (ValueError,TypeError,AttributeError):pass
    if result is None or result.query_key!=query.key:
        raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
    return result
