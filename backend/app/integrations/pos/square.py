"""Square Sandbox gate; no guessed query, credential input or live transport.

Current field-level schema evidence is missing. This adapter truthfully refuses
reads before any provider access. It is not a completed Square normalizer.
"""
import json
from typing import Literal
from pydantic import Field, StrictBool

from app.contracts.common import ContractModel
from app.contracts.pos import (
    AuthenticationMethod, Capability, Environment, Provider, ProviderCapabilities,
    ProviderDeclaration, SourceScope, Support,
)
from app.integrations.pos.boundary import (
    AdapterError, AdapterErrorCode, AdapterPage, PrivateCursor, ReadOperation,
    ReadQuery, checked_cursor, checked_query,
)

PROFILE_ID = "square-sandbox-schema-unverified-v1"
SANDBOX_GRAPHQL_ENDPOINT = "https://connect.squareupsandbox.com/public/graphql"
# Candidates only. No scopes are requested by this module.
MINIMUM_SCOPE_CANDIDATES = ("MERCHANT_PROFILE_READ", "ITEMS_READ", "ORDERS_READ")
MISSING_SCHEMA_EVIDENCE = (
    "location_field_types_nullability_currency_timezone_source_revision",
    "catalog_category_item_variant_ids_active_state_and_source_revision",
    "orders_location_version_updated_closed_and_filter_semantics",
    "line_uid_quantity_variant_reference_and_source_revision_semantics",
    "modifier_identity_quantity_semantics_if_enabled",
    "pagination_types_cursor_behavior_and_whole_order_completeness",
    "exact_upstream_projection_and_scope_privacy_review",
)


class SquareVerificationStatus(ContractModel):
    provider: Literal["square"] = "square"
    environment: Literal["sandbox"] = "sandbox"
    schema_verification: Literal["UNVERIFIED"] = "UNVERIFIED"
    live_admitted: Literal[False] = False
    network_available: Literal[False] = False
    missing_evidence: tuple[str, ...] = MISSING_SCHEMA_EVIDENCE


class EnvelopeInspection(ContractModel):
    """Shape/failure metadata only, NEVER accepted operational data."""
    contains_data: StrictBool
    schema_verified: Literal[False] = False
    live_admitted: Literal[False] = False


def _unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError("Duplicate JSON key")
        result[key]=value
    return result


def inspect_graphql_envelope(payload) -> EnvelopeInspection:
    """Assess documented envelope failures without returning/retaining raw data.

    Valid envelope shape does not approve selected fields or normalize any record.
    Unknown data is intentionally not processed while the schema gate is closed.
    Raised errors are outside raw parsing exception contexts.
    """
    code=None; result=None
    try:
        if type(payload) in {str,bytes}:
            if len(payload)>1024*1024:
                code=AdapterErrorCode.CAPACITY_EXCEEDED
            else:
                payload=json.loads(payload,object_pairs_hook=_unique_object,
                    parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
        if code is None:
            if type(payload) is not dict or not set(payload)<={'data','errors'}:
                code=AdapterErrorCode.PRIVACY_BOUNDARY_REJECTED
            elif 'errors' in payload and (type(payload['errors']) is not list or payload['errors']):
                code=AdapterErrorCode.PARTIAL_RESPONSE
            elif type(payload.get('data')) is not dict:
                code=AdapterErrorCode.INVALID_RESPONSE
            else:
                result=EnvelopeInspection(contains_data=True)
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        code=AdapterErrorCode.INVALID_RESPONSE
    payload=None  # Do not retain provider bodies in the raised error frame.
    if code is not None:raise AdapterError(code)
    return result


def map_http_failure(status_code: int) -> AdapterErrorCode:
    """Optional future transport classification; never accepts or echoes a body."""
    if type(status_code) is not int:return AdapterErrorCode.INVALID_RESPONSE
    if status_code in {401,403}:return AdapterErrorCode.AUTH_FAILED
    if status_code==429:return AdapterErrorCode.RATE_LIMITED
    if status_code in {408,504}:return AdapterErrorCode.TIMEOUT
    return AdapterErrorCode.INVALID_RESPONSE


class SquarePosAdapter:
    """Satisfies the read protocol with explicitly unavailable Square capabilities."""
    __slots__=("_scope",)

    def __init__(self,scope:SourceScope):
        validated=None
        try: validated=SourceScope.model_validate(scope)
        except (ValueError,TypeError,AttributeError):pass
        if validated is None or validated.provider!=Provider.SQUARE or validated.environment!=Environment.SANDBOX:
            raise AdapterError(AdapterErrorCode.LOCATION_NOT_FOUND)
        self._scope=validated

    def get_capabilities(self) -> ProviderDeclaration:
        capabilities={c.value:Support.UNVERIFIED for c in Capability}
        for capability in [Capability.TRANSACTION_STATUS,Capability.REFUNDS_VOIDS,Capability.INVENTORY,Capability.WEBHOOKS]:
            capabilities[capability.value]=Support.UNSUPPORTED
        return ProviderDeclaration(provider=Provider.SQUARE,environment=Environment.SANDBOX,
            authentication_methods=(AuthenticationMethod.OAUTH_AUTHORIZATION_CODE,),
            capabilities=ProviderCapabilities(**capabilities))

    def verification_status(self) -> SquareVerificationStatus:
        return SquareVerificationStatus()

    def read_page(self,query:ReadQuery,cursor:PrivateCursor|None=None) -> AdapterPage:
        query=checked_query(query)
        if query.scope!=self._scope:raise AdapterError(AdapterErrorCode.LOCATION_NOT_FOUND)
        checked_cursor(cursor,query)
        if query.operation in {ReadOperation.TRANSACTIONS,ReadOperation.CORRECTIONS}:
            raise AdapterError(AdapterErrorCode.UNSUPPORTED_CAPABILITY)
        # No constructor argument, review manifest or caller boolean unlocks this.
        raise AdapterError(AdapterErrorCode.SCHEMA_MISMATCH)
