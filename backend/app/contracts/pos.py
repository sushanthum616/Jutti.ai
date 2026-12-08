"""Provider-neutral, allowlisted POS facts; no client, persistence or credentials.

Admission checks express a future trusted operator's decision, not permission
for a browser to approve a provider. No capability is enabled by importing this module.
"""
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from hashlib import sha256
import json
from typing import Annotated, Literal
from types import MappingProxyType
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BeforeValidator, Field, PlainSerializer, StrictBool, StrictInt, ValidationError, field_validator, model_validator

from app.contracts.common import ContractModel, ContractViolation, Label, OpaqueId, RestaurantId, UtcTime


class Provider(StrEnum):
    SQUARE = "square"
    TOAST = "toast"
    CLOVER = "clover"
    LIGHTSPEED = "lightspeed"
    SIMULATOR = "simulator"


class Environment(StrEnum):
    SANDBOX = "sandbox"
    PRODUCTION = "production"
    SIMULATED = "simulated"


class Capability(StrEnum):
    LOCATIONS = "locations"
    CATALOG = "catalog"
    MENU_ITEMS = "menu_items"
    MODIFIERS = "modifiers"
    ORDERS = "orders"
    ORDER_LINES = "order_lines"
    TRANSACTION_STATUS = "transaction_status"
    REFUNDS_VOIDS = "refunds_voids"
    INVENTORY = "inventory"
    INCREMENTAL_SYNC = "incremental_sync"
    WEBHOOKS = "webhooks"


class Support(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNVERIFIED = "unverified"


class AuthenticationMethod(StrEnum):
    OAUTH_AUTHORIZATION_CODE = "oauth_authorization_code"
    CLIENT_CREDENTIALS = "client_credentials"
    SANDBOX_TOKEN = "sandbox_token"
    NONE = "none"


class ProviderCapabilities(ContractModel):
    # All fields are required: omission must never imply support.
    locations: Support
    catalog: Support
    menu_items: Support
    modifiers: Support
    orders: Support
    order_lines: Support
    transaction_status: Support
    refunds_voids: Support
    inventory: Support
    incremental_sync: Support
    webhooks: Support


class ProviderDeclaration(ContractModel):
    provider: Provider
    environment: Environment
    authentication_methods: tuple[AuthenticationMethod, ...] = Field(min_length=1, max_length=3)
    capabilities: ProviderCapabilities

    @model_validator(mode="after")
    def consistent_environment(self):
        simulated = self.provider == Provider.SIMULATOR
        if simulated != (self.environment == Environment.SIMULATED):
            raise ValueError("Simulator environment mismatch")
        if (AuthenticationMethod.NONE in self.authentication_methods) != simulated:
            raise ValueError("Real providers require an authentication strategy")
        if len(set(self.authentication_methods)) != len(self.authentication_methods):
            raise ValueError("Duplicate authentication strategy")
        return self


# These are field categories, not provider OAuth scope spellings.
class Feature(StrEnum):
    CATALOG_PRICES = "catalog_prices"
    CATALOG_HIERARCHY = "catalog_hierarchy"
    MODIFIERS = "modifiers"
    SALES_AMOUNTS = "sales_amounts"
    TRANSACTION_STATUS = "transaction_status"
    REFUNDS_VOIDS = "refunds_voids"


class SourceScope(ContractModel):
    restaurant_id: RestaurantId
    provider: Provider
    environment: Environment
    external_merchant_id: OpaqueId
    external_location_id: OpaqueId

    @model_validator(mode="after")
    def consistent_environment(self):
        if (self.provider == Provider.SIMULATOR) != (self.environment == Environment.SIMULATED):
            raise ValueError("Simulator environment mismatch")
        return self


class ObjectKind(StrEnum):
    LOCATION = "restaurant_location"
    CATEGORY = "catalog_category"
    ITEM = "catalog_item"
    VARIANT = "catalog_variant"
    MODIFIER = "modifier"
    ORDER = "external_order"
    ORDER_LINE = "external_order_line"
    TRANSACTION = "transaction_fact"
    REFUND_VOID = "refund_void_fact"


class SourceIdentity(SourceScope):
    object_kind: ObjectKind
    external_object_id: OpaqueId
    parent_object_id: OpaqueId | None = None
    fact_subtype: Literal["refund", "void"] | None = None

    @model_validator(mode="after")
    def identity_namespace(self):
        if (self.object_kind == ObjectKind.ORDER_LINE) != (self.parent_object_id is not None):
            raise ValueError("Line identity requires its parent order")
        if (self.object_kind == ObjectKind.REFUND_VOID) != (self.fact_subtype is not None):
            raise ValueError("Financial correction identity requires its subtype")
        return self


class SourceRevision(ContractModel):
    source_version: OpaqueId | None
    source_updated_at: UtcTime
    comparable_sequence: Annotated[StrictInt, Field(ge=0, le=9223372036854775807)] | None = None


CURRENCY_EXPONENTS = MappingProxyType({
    "USD": 2, "CAD": 2, "EUR": 2, "GBP": 2, "AUD": 2, "NZD": 2,
    "NPR": 2, "INR": 2, "JPY": 0, "KRW": 0, "KWD": 3, "BHD": 3, "OMR": 3,
})


class Money(ContractModel):
    currency: str
    minor_units: Annotated[StrictInt, Field(ge=0, le=9223372036854775807)]

    @field_validator("currency", mode="before")
    @classmethod
    def supported_currency(cls, value):
        if type(value) is not str or value not in CURRENCY_EXPONENTS:
            raise ValueError("Currency requires an explicit supported exponent")
        return value


def quantity(value):
    if type(value) is str:
        import re
        if not re.fullmatch(r"(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,6})?", value):
            raise ValueError("Use bounded decimal text")
        value = Decimal(value)
    if type(value) is not Decimal or not value.is_finite() or not Decimal("0") < value < Decimal("100000000"):
        raise ValueError("Use a positive finite decimal quantity")
    if value.as_tuple().exponent < -6:
        raise ValueError("Quantity supports at most six decimal places")
    return value


def quantity_text(value):
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


PosQuantity = Annotated[Decimal, BeforeValidator(quantity), PlainSerializer(quantity_text, return_type=str, when_used="json")]


class PosFact(ContractModel):
    identity: SourceIdentity
    revision: SourceRevision


class RestaurantLocation(PosFact):
    name: Label
    timezone: Annotated[str, Field(min_length=1, max_length=64)]
    currency: str

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("A known IANA timezone is required") from None
        return value

    @field_validator("currency", mode="before")
    @classmethod
    def valid_currency(cls, value):
        return Money.supported_currency(value)

    @model_validator(mode="after")
    def location_identity(self):
        if self.identity.external_object_id != self.identity.external_location_id:
            raise ValueError("Location identity mismatch")
        return self


class CatalogCategory(PosFact):
    name: Label
    active: StrictBool
    parent_category_id: OpaqueId | None = None


class CatalogItem(PosFact):
    name: Label
    active: StrictBool
    category_ids: tuple[OpaqueId, ...] = Field(max_length=100)

    @field_validator("category_ids")
    @classmethod
    def unique_categories(cls, value):
        if len(value) != len(set(value)):
            raise ValueError("Duplicate categories")
        return tuple(sorted(value))


class CatalogVariant(PosFact):
    item_id: OpaqueId
    name: Label
    active: StrictBool
    price: Money | None = None


class Modifier(PosFact):
    name: Label
    active: StrictBool
    group_id: OpaqueId | None = None
    price: Money | None = None


class OrderStatus(StrEnum):
    OPEN = "open"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class OrderAmounts(ContractModel):
    # Subtotal is BEFORE discounts; all included monetary components are explicit.
    subtotal: Money
    discount: Money
    tax: Money
    service_charge: Money
    tip: Money
    total: Money

    @model_validator(mode="after")
    def coherent_amounts(self):
        values = [getattr(self, k) for k in type(self).model_fields]
        if len({v.currency for v in values}) != 1:
            raise ValueError("Mixed currencies")
        expected = self.subtotal.minor_units - self.discount.minor_units + self.tax.minor_units + self.service_charge.minor_units + self.tip.minor_units
        if expected != self.total.minor_units:
            raise ValueError("Totals do not reconcile")
        return self


class ExternalOrder(PosFact):
    status: OrderStatus
    created_at: UtcTime
    closed_at: UtcTime | None
    amounts: OrderAmounts | None = None

    @model_validator(mode="after")
    def coherent_times(self):
        if self.revision.source_updated_at < self.created_at:
            raise ValueError("Source update predates creation")
        if self.closed_at is not None and not self.created_at <= self.closed_at <= self.revision.source_updated_at:
            raise ValueError("Closing time is outside the source interval")
        if self.status == OrderStatus.COMPLETED and self.closed_at is None:
            raise ValueError("Completed order requires a source closing time")
        return self


class AppliedModifier(ContractModel):
    modifier_id: OpaqueId
    quantity: PosQuantity
    amount: Money | None = None


class ExternalOrderLine(PosFact):
    order_id: OpaqueId
    item_id: OpaqueId | None
    variant_id: OpaqueId | None
    quantity: PosQuantity
    unit_price: Money | None = None
    line_total: Money | None = None
    modifiers: tuple[AppliedModifier, ...] = Field(default=(), max_length=100)

    @field_validator("modifiers")
    @classmethod
    def unordered_selections(cls, value):
        return tuple(sorted(value, key=lambda m: m.modifier_id))

    @model_validator(mode="after")
    def coherent_line(self):
        if self.identity.parent_object_id != self.order_id:
            raise ValueError("Line parent does not match its order")
        amounts = [self.unit_price, self.line_total, *(m.amount for m in self.modifiers)]
        if len({a.currency for a in amounts if a is not None}) > 1:
            raise ValueError("Mixed currencies")
        if len({m.modifier_id for m in self.modifiers}) != len(self.modifiers):
            raise ValueError("Duplicate modifier references")
        return self


class TransactionStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class TransactionFact(PosFact):
    order_id: OpaqueId
    check_id: OpaqueId | None = None
    status: TransactionStatus
    amount: Money
    occurred_at: UtcTime

    @model_validator(mode="after")
    def coherent_transaction(self):
        if self.occurred_at > self.revision.source_updated_at:
            raise ValueError("Transaction update predates occurrence")
        return self


class RefundVoidFact(PosFact):
    kind: Literal["refund", "void"]
    status: Literal["pending", "completed", "failed", "cancelled"]
    order_id: OpaqueId
    transaction_id: OpaqueId | None
    amount: Money | None
    occurred_at: UtcTime

    @model_validator(mode="after")
    def refund_amount(self):
        if self.identity.fact_subtype != self.kind:
            raise ValueError("Correction identity subtype mismatch")
        if self.occurred_at > self.revision.source_updated_at:
            raise ValueError("Correction update predates occurrence")
        if self.kind == "refund" and (self.amount is None or self.amount.minor_units <= 0):
            raise ValueError("Refund requires a positive amount")
        return self


class SyncMetadata(ContractModel):
    scope: SourceScope
    run_id: OpaqueId
    query_contract_id: OpaqueId
    checkpoint_reference: OpaqueId | None
    started_at: UtcTime
    completed_at: UtcTime | None
    window_start: UtcTime
    window_end: UtcTime
    coverage_complete: StrictBool
    records_imported: Annotated[StrictInt, Field(ge=0, le=1000000)]
    records_skipped: Annotated[StrictInt, Field(ge=0, le=1000000)]
    duplicates_prevented: Annotated[StrictInt, Field(ge=0, le=1000000)]
    error_code: Literal["timeout", "rate_limited", "provider_unavailable", "invalid_response", "authorization_required", "location_removed", "partial_sync"] | None

    @model_validator(mode="after")
    def coherent_coverage(self):
        if self.window_start >= self.window_end:
            raise ValueError("Invalid coverage window")
        if self.completed_at is not None and self.completed_at < self.started_at:
            raise ValueError("Invalid run interval")
        if self.coverage_complete and (self.completed_at is None or self.error_code is not None):
            raise ValueError("Failed or incomplete run cannot claim complete coverage")
        if self.coverage_complete and self.completed_at < self.window_end:
            raise ValueError("Complete coverage cannot include a future interval")
        return self


FACT_TYPES = MappingProxyType({
    ObjectKind.LOCATION: RestaurantLocation, ObjectKind.CATEGORY: CatalogCategory,
    ObjectKind.ITEM: CatalogItem, ObjectKind.VARIANT: CatalogVariant,
    ObjectKind.MODIFIER: Modifier, ObjectKind.ORDER: ExternalOrder,
    ObjectKind.ORDER_LINE: ExternalOrderLine, ObjectKind.TRANSACTION: TransactionFact,
    ObjectKind.REFUND_VOID: RefundVoidFact,
})

PROHIBITED_FIELD_CATEGORIES = (
    "bank_account_numbers", "routing_numbers", "banking_credentials", "card_numbers",
    "cvv_cvc", "pin", "magnetic_stripe", "raw_card_credentials", "payment_tokens",
    "unnecessary_card_identifiers", "card_fragments", "customer_personal_information",
    "employee_financial_tax_information", "government_identifiers", "raw_provider_payloads",
    "unrelated_provider_metadata",
)

OPTIONAL_FIELDS = MappingProxyType({kind: MappingProxyType(fields) for kind, fields in {
    ObjectKind.CATEGORY: {"parent_category_id": Feature.CATALOG_HIERARCHY},
    ObjectKind.VARIANT: {"price": Feature.CATALOG_PRICES},
    ObjectKind.MODIFIER: {"price": Feature.CATALOG_PRICES},
    ObjectKind.ORDER: {"amounts": Feature.SALES_AMOUNTS},
    ObjectKind.ORDER_LINE: {"unit_price": Feature.SALES_AMOUNTS, "line_total": Feature.SALES_AMOUNTS, "modifiers": Feature.MODIFIERS},
}.items()})


def _revalidate(model_type, value):
    if isinstance(value, ContractModel):
        value = value.model_dump(mode="python", warnings=False)
    return model_type.model_validate(value)


def parse_pos_record(kind: ObjectKind, payload, *, features: frozenset[Feature] = frozenset()):
    """Strict recursive allowlist. Errors reveal no rejected input or raw body."""
    try:
        kind = ObjectKind(kind)
        approved = frozenset(Feature(x) for x in features)
        record = _revalidate(FACT_TYPES[kind], payload)
        if record.identity.object_kind != kind:
            raise ValueError("Record kind mismatch")
        if kind == ObjectKind.MODIFIER and Feature.MODIFIERS not in approved:
            raise ValueError("Modifier feature is disabled")
        if kind == ObjectKind.TRANSACTION and Feature.TRANSACTION_STATUS not in approved:
            raise ValueError("Transaction feature is disabled")
        if kind == ObjectKind.REFUND_VOID and Feature.REFUNDS_VOIDS not in approved:
            raise ValueError("Refund feature is disabled")
        for field, feature in OPTIONAL_FIELDS.get(kind, {}).items():
            value = getattr(record, field)
            if value is not None and value != () and feature not in approved:
                raise ValueError("Optional field is not approved")
        if kind == ObjectKind.ORDER_LINE and Feature.SALES_AMOUNTS not in approved and any(m.amount is not None for m in record.modifiers):
            raise ValueError("Modifier amount feature is disabled")
        return record
    except (ValidationError, ValueError, TypeError, KeyError, AttributeError):
        raise ContractViolation("pos_record_rejected") from None


def parse_sync_metadata(payload) -> SyncMetadata:
    try:
        return _revalidate(SyncMetadata, payload)
    except (ValidationError, ValueError, TypeError, AttributeError):
        raise ContractViolation("sync_metadata_rejected") from None


def object_key(identity: SourceIdentity) -> str:
    try:
        identity = _revalidate(SourceIdentity, identity)
        return _digest(identity.model_dump(mode="json"))
    except (ValidationError, ValueError, TypeError, AttributeError):
        raise ContractViolation("source_identity_rejected") from None


def _digest(data) -> str:
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _validated_fact(record: PosFact) -> PosFact:
    for kind, cls in FACT_TYPES.items():
        if type(record) is cls:
            return parse_pos_record(kind, record, features=frozenset(Feature))
    raise ContractViolation("pos_record_rejected")


def content_fingerprint(record: PosFact) -> str:
    record = _validated_fact(record)
    data = record.model_dump(mode="json", exclude={"revision"})
    return _digest(data)


def revision_key(record: PosFact) -> str:
    record = _validated_fact(record)
    return _digest({"object": object_key(record.identity), "revision": record.revision.model_dump(mode="json"), "content": content_fingerprint(record)})


class ImportDecision(StrEnum):
    FIRST_IMPORT = "first_import"
    EXACT_REPLAY = "exact_replay"
    REVISED = "revised"
    ADVANCED_NO_EFFECT = "advanced_no_effect"
    STALE = "stale"


def assess_revision(incoming: PosFact, previous: PosFact | None) -> ImportDecision:
    incoming = _validated_fact(incoming)
    if previous is None:
        return ImportDecision.FIRST_IMPORT
    previous = _validated_fact(previous)
    if object_key(incoming.identity) != object_key(previous.identity):
        raise ContractViolation("different_external_object")
    left, right = incoming.revision, previous.revision
    same_content = content_fingerprint(incoming) == content_fingerprint(previous)
    if ((left.comparable_sequence is None) != (right.comparable_sequence is None)
            or (left.source_version is None) != (right.source_version is None)):
        raise ContractViolation("source_ordering_mode_changed")
    if left == right:
        if not same_content:
            raise ContractViolation("source_revision_conflict")
        return ImportDecision.EXACT_REPLAY
    if left.source_version is not None and left.source_version == right.source_version:
        raise ContractViolation("source_revision_conflict")
    if left.comparable_sequence is not None and right.comparable_sequence is not None:
        if left.comparable_sequence < right.comparable_sequence:
            return ImportDecision.STALE
        if left.comparable_sequence == right.comparable_sequence:
            raise ContractViolation("source_revision_conflict")
        if left.source_updated_at < right.source_updated_at:
            raise ContractViolation("source_time_conflict")
    elif left.source_updated_at < right.source_updated_at:
        return ImportDecision.STALE
    elif left.source_updated_at == right.source_updated_at:
        raise ContractViolation("source_ordering_unproven")
    return ImportDecision.ADVANCED_NO_EFFECT if same_content else ImportDecision.REVISED


def delivery_key(scope: SourceScope, event_id: str) -> str:
    try:
        scope = _revalidate(SourceScope, scope)
        # An event key is not a credential and is scoped even if the provider reuses it.
        checked = SourceIdentity(**scope.model_dump(), object_kind=ObjectKind.ORDER, external_object_id=event_id)
        return _digest({"scope": scope.model_dump(mode="json"), "event_id": checked.external_object_id})
    except (ValidationError, ValueError, TypeError, AttributeError):
        raise ContractViolation("delivery_identity_rejected") from None


class SourcePrivacyReview(ContractModel):
    provider: Provider
    environment: Environment
    capability: Capability
    decision: Literal["pending", "approved", "rejected"]
    projection_contract_id: OpaqueId
    evidence_reference: OpaqueId
    reviewed_by_user_id: RestaurantId
    reviewed_at: UtcTime
    approved_read_scopes: tuple[OpaqueId, ...] = Field(max_length=20)
    upstream_exclusion_verified: StrictBool

    @model_validator(mode="after")
    def approval_is_explicit(self):
        if self.decision == "approved" and not self.upstream_exclusion_verified:
            raise ValueError("Downstream filtering is not source privacy approval")
        return self


# Exact initial reviewed read-only scope candidates. A spelling here does NOT enable a provider.
READ_SCOPE_CANDIDATES = MappingProxyType({
    Provider.SQUARE: frozenset({"MERCHANT_PROFILE_READ", "ITEMS_READ", "ORDERS_READ", "PAYMENTS_READ", "INVENTORY_READ"}),
    Provider.TOAST: frozenset({"restaurants:read", "menus:read", "orders:read", "stock:read"}),
    Provider.SIMULATOR: frozenset(),
    Provider.CLOVER: frozenset(), Provider.LIGHTSPEED: frozenset(),
})


def admit_capability(declaration: ProviderDeclaration, review: SourcePrivacyReview, capability: Capability, requested_scopes: tuple[str, ...]) -> None:
    try:
        declaration = _revalidate(ProviderDeclaration, declaration)
        review = _revalidate(SourcePrivacyReview, review)
        capability = Capability(capability)
        if capability == Capability.INVENTORY:
            # A provider's sellable-item stock is not a raw-ingredient import contract.
            raise ValueError("No normalized inventory import contract is approved")
        if declaration.provider != review.provider or declaration.environment != review.environment or capability != review.capability:
            raise ValueError("Review scope mismatch")
        if getattr(declaration.capabilities, capability.value) != Support.SUPPORTED or review.decision != "approved" or not review.upstream_exclusion_verified:
            raise ValueError("Capability not admitted")
        requested = tuple(requested_scopes)
        if len(requested) != len(set(requested)) or set(requested) != set(review.approved_read_scopes):
            raise ValueError("Scope set differs from reviewed projection")
        if not set(requested) <= READ_SCOPE_CANDIDATES[declaration.provider]:
            raise ValueError("Scope not in initial read-only candidates")
        if declaration.provider != Provider.SIMULATOR and not requested:
            raise ValueError("Real provider requires reviewed read scopes")
    except (ValidationError, ValueError, TypeError, AttributeError, KeyError):
        raise ContractViolation("capability_not_admitted") from None


def validate_order_bundle(order: ExternalOrder, lines: tuple[ExternalOrderLine, ...], transactions: tuple[TransactionFact, ...] = (), refunds: tuple[RefundVoidFact, ...] = ()) -> None:
    order = parse_pos_record(ObjectKind.ORDER, order, features=frozenset(Feature))
    seen = set()
    currencies = {order.amounts.total.currency} if order.amounts else set()
    scope = SourceScope.model_validate({k: v for k, v in order.identity.model_dump().items() if k in SourceScope.model_fields})
    for kind, rows in [(ObjectKind.ORDER_LINE, lines), (ObjectKind.TRANSACTION, transactions), (ObjectKind.REFUND_VOID, refunds)]:
        if len(rows) > 1000:
            raise ContractViolation("bundle_capacity_exceeded")
        for row in rows:
            row = parse_pos_record(kind, row, features=frozenset(Feature))
            row_scope = {k: v for k, v in row.identity.model_dump().items() if k in SourceScope.model_fields}
            if row_scope != scope.model_dump() or row.order_id != order.identity.external_object_id:
                raise ContractViolation("bundle_scope_mismatch")
            key = object_key(row.identity)
            if key in seen:
                raise ContractViolation("duplicate_bundle_object")
            seen.add(key)
            amounts = [getattr(row, f, None) for f in ["unit_price", "line_total", "amount"]]
            if isinstance(row, ExternalOrderLine):
                amounts.extend(m.amount for m in row.modifiers)
            currencies.update(a.currency for a in amounts if a is not None)
            if len(currencies) > 1:
                raise ContractViolation("bundle_currency_mismatch")


def legacy_line_projection_allowed(line: ExternalOrderLine) -> bool:
    """A staging check, not a mapper or a stock-consumption instruction."""
    line = parse_pos_record(ObjectKind.ORDER_LINE, line, features=frozenset(Feature))
    return (line.quantity == line.quantity.to_integral_value() and line.quantity <= 2147483647
            and line.unit_price is not None and CURRENCY_EXPONENTS[line.unit_price.currency] == 2
            and line.unit_price.minor_units <= 9999999999 and not line.modifiers
            and line.item_id is not None)
