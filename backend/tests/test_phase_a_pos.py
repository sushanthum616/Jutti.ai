"""Pure, sanitized contract tests. No provider, application server or database."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import socket

import pytest
from pydantic import ValidationError

from app.contracts.common import ContractViolation
from app.contracts.pos import (
    AuthenticationMethod, Capability, CURRENCY_EXPONENTS, Environment, FACT_TYPES,
    Feature, ImportDecision, Money, ObjectKind, Provider, ProviderCapabilities,
    ProviderDeclaration, SourceIdentity, SourcePrivacyReview, SourceScope, Support,
    admit_capability, assess_revision, content_fingerprint, delivery_key,
    legacy_line_projection_allowed, object_key, parse_pos_record, parse_sync_metadata,
    revision_key, validate_order_bundle,
)

FIXTURES = json.loads((Path(__file__).parent / "fixtures/phase_a_pos_records.json").read_text())
FEATURES = frozenset(Feature)


def fixture(kind="external_order"):
    return deepcopy(FIXTURES[kind])


def record(kind="external_order", payload=None):
    return parse_pos_record(ObjectKind(kind), fixture(kind) if payload is None else payload, features=FEATURES)


@pytest.mark.parametrize("kind", list(FACT_TYPES))
def test_all_normalized_facts_accept_sanitized_fixture_and_round_trip(kind):
    value = record(kind)
    assert record(kind, json.loads(value.model_dump_json())) == value
    assert len(object_key(value.identity)) == len(revision_key(value)) == 64


def test_sync_metadata_accepts_fixture_and_round_trip():
    value = parse_sync_metadata(fixture("sync_metadata"))
    assert parse_sync_metadata(json.loads(value.model_dump_json())) == value


PROHIBITED = ["bank_account_number", "routing_number", "banking_credentials", "card_number",
              "cvv", "cvc", "pin", "magnetic_stripe", "raw_card_credentials", "payment_token",
              "card_fingerprint", "first6Digits", "last4Digits", "customer", "customer_email",
              "customer_phone", "delivery_address", "employee_salary", "tax_information",
              "government_id", "ssn", "raw_payload", "metadata", "access_token", "refresh_token",
              "authorization_code", "receipt_url", "notes"]


@pytest.mark.parametrize("kind", list(FACT_TYPES))
@pytest.mark.parametrize("field", PROHIBITED)
def test_every_record_rejects_prohibited_or_unrelated_fields_without_echo(kind, field):
    payload = fixture(kind);payload[field] = "SANITIZED-REJECTED-VALUE"
    with pytest.raises(ContractViolation) as caught:
        record(kind, payload)
    assert str(caught.value) == "pos_record_rejected"
    assert "SANITIZED" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("path", ["identity", "revision", "amounts.total"])
def test_nested_fields_are_not_silently_dropped(path):
    payload = fixture();target = payload
    for part in path.split("."):
        target = target[part]
    target["card_number"] = "SANITIZED-REJECTED-VALUE"
    with pytest.raises(ContractViolation):record(payload=payload)


@pytest.mark.parametrize("field", PROHIBITED)
def test_sync_metadata_rejects_unknown_fields(field):
    value = fixture("sync_metadata");value[field] = "SANITIZED-REJECTED-VALUE"
    with pytest.raises(ContractViolation, match="sync_metadata_rejected"):
        parse_sync_metadata(value)


@pytest.mark.parametrize("kind,feature", [("catalog_variant",Feature.CATALOG_PRICES),("modifier",Feature.MODIFIERS),("external_order",Feature.SALES_AMOUNTS),("external_order_line",Feature.SALES_AMOUNTS),("transaction_fact",Feature.TRANSACTION_STATUS),("refund_void_fact",Feature.REFUNDS_VOIDS)])
def test_optional_fields_require_enabled_feature(kind,feature):
    with pytest.raises(ContractViolation):
        parse_pos_record(kind,fixture(kind),features=FEATURES-{feature})


def test_minimal_order_without_amounts_does_not_claim_sales():
    value = fixture();value.pop("amounts")
    assert parse_pos_record(ObjectKind.ORDER,value).amounts is None


@pytest.mark.parametrize("amount", [True, 1.0, "1200", -1, 9223372036854775808])
def test_money_rejects_coercion_and_overflow(amount):
    with pytest.raises(ValidationError):Money(currency="USD",minor_units=amount)


@pytest.mark.parametrize("currency", ["usd", "ZZZ", "USD ", 123, None])
def test_currency_is_explicit_and_bounded(currency):
    with pytest.raises(ValidationError):Money(currency=currency,minor_units=1)


@pytest.mark.parametrize("currency,places", [("USD",2),("JPY",0),("KWD",3)])
def test_currency_minor_units_do_not_assume_two_decimals(currency,places):
    assert Money(currency=currency,minor_units=123).minor_units == 123
    assert CURRENCY_EXPONENTS[currency] == places


@pytest.mark.parametrize("qty", [True,1,1.0,"NaN","Infinity","1e3","-1","0","0.0000001",Decimal("NaN"),Decimal("1E99999")])
def test_order_quantity_refuses_unsafe_or_unbounded_input(qty):
    data = fixture("external_order_line");data['quantity'] = qty
    with pytest.raises(ContractViolation):record("external_order_line",data)


def test_fractional_quantity_is_preserved_without_claiming_legacy_compatibility():
    data = fixture("external_order_line");data['quantity']='1.5'
    line=record("external_order_line",data)
    assert line.quantity==Decimal('1.5')
    assert not legacy_line_projection_allowed(line)


def test_legacy_projection_refuses_currency_modifiers_or_unmapped_item():
    good=record('external_order_line');assert legacy_line_projection_allowed(good)
    for change in [{'unit_price':{'currency':'KWD','minor_units':1000}}, {'modifiers':[{'modifier_id':'modifier-demo','quantity':'1','amount':None}]}, {'item_id':None}, {'unit_price':{'currency':'USD','minor_units':10000000000}}]:
        data=fixture('external_order_line');data.update(change)
        if 'unit_price' in change:data['line_total']=None
        assert not legacy_line_projection_allowed(record('external_order_line',data))


@pytest.mark.parametrize("field", ["created_at","closed_at"])
@pytest.mark.parametrize("value", [True,123,1.5,"2026-12-08","2026-12-08T12:00:00"])
def test_timestamps_are_explicit_and_aware(field,value):
    data=fixture();data[field]=value
    with pytest.raises(ContractViolation):record(payload=data)


def test_complete_coverage_cannot_claim_failed_incomplete_or_future_window():
    for change in [{'error_code':'timeout'},{'completed_at':None},{'window_end':'2026-12-09T00:00:00Z'}]:
        data=fixture('sync_metadata');data.update(change)
        with pytest.raises(ContractViolation):parse_sync_metadata(data)


def test_amounts_must_reconcile_and_currencies_match():
    for change in [{'currency':'CAD','minor_units':1200},{'currency':'USD','minor_units':1201}]:
        data=fixture();data['amounts']['total']=change
        with pytest.raises(ContractViolation):record(payload=data)


@pytest.mark.parametrize("key,value", [('restaurant_id',2),('provider','square'),('environment','sandbox'),('external_merchant_id','merchant-other'),('external_location_id','location-other'),('external_object_id','order-other')])
def test_object_identity_is_tenant_environment_merchant_and_location_scoped(key,value):
    original=record().identity;data=original.model_dump();data[key]=value
    if key in {'provider','environment'}:data.update(provider='square',environment='sandbox')
    changed=SourceIdentity.model_validate(data)
    assert object_key(changed)!=object_key(original)


def test_line_uid_is_scoped_to_its_parent_order():
    first=record('external_order_line').identity
    data=first.model_dump();data['parent_object_id']='order-other'
    assert object_key(first)!=object_key(SourceIdentity.model_validate(data))


def test_refund_and_void_namespaces_cannot_collide():
    first=record('refund_void_fact').identity;data=first.model_dump();data['fact_subtype']='void'
    assert object_key(first)!=object_key(SourceIdentity.model_validate(data))


def test_line_identity_must_match_order_reference():
    data=fixture('external_order_line');data['identity']['parent_object_id']='other-order'
    with pytest.raises(ContractViolation):record('external_order_line',data)


def test_source_revision_identities_and_replay_are_deterministic():
    first=record()
    assert assess_revision(first,None)==ImportDecision.FIRST_IMPORT
    assert assess_revision(record(),first)==ImportDecision.EXACT_REPLAY
    assert revision_key(first)==revision_key(record())


def test_decimal_representations_have_one_normalized_content_identity():
    left=fixture('external_order_line');right=fixture('external_order_line');right['quantity']='1.000000'
    assert content_fingerprint(record('external_order_line',left))==content_fingerprint(record('external_order_line',right))


def revised(**changes):
    data=fixture();data['revision'].update(source_version='v2',comparable_sequence=2,source_updated_at='2026-12-08T13:00:00Z')
    data.update(changes)
    return record(payload=data)


def test_newer_source_version_has_no_second_effect_when_content_unchanged():
    assert assess_revision(revised(),record())==ImportDecision.ADVANCED_NO_EFFECT


def test_cancelled_revision_is_new_evidence_not_new_order_or_stock_reversal():
    value=revised(status='cancelled')
    assert assess_revision(value,record())==ImportDecision.REVISED
    assert object_key(value.identity)==object_key(record().identity)


def test_changed_content_under_same_source_revision_is_conflict():
    data=fixture();data['status']='cancelled'
    with pytest.raises(ContractViolation,match='source_revision_conflict'):
        assess_revision(record(payload=data),record())


def test_late_old_revision_is_stale_but_new_old_created_order_is_first_import():
    assert assess_revision(record(),revised())==ImportDecision.STALE
    data=fixture();data['created_at']='2020-01-01T00:00:00Z'
    assert assess_revision(record(payload=data),None)==ImportDecision.FIRST_IMPORT


def test_ambiguous_source_ordering_requires_review_not_overwrite():
    old=fixture();new=fixture()
    for data in [old,new]:data['revision'].update(source_version=None,comparable_sequence=None)
    new['status']='cancelled'
    with pytest.raises(ContractViolation,match='source_revision_conflict'):
        assess_revision(record(payload=new),record(payload=old))


def test_other_source_object_cannot_replace_existing_record():
    data=fixture();data['identity']['restaurant_id']=2
    with pytest.raises(ContractViolation,match='different_external_object'):
        assess_revision(record(payload=data),record())


def test_delivery_identity_handles_repeated_event_and_restaurant_collision():
    scope=SourceScope.model_validate(FIXTURES['sync_metadata']['scope'])
    assert delivery_key(scope,'event-1')==delivery_key(scope,'event-1')
    changed=scope.model_copy(update={'restaurant_id':2})
    assert delivery_key(changed,'event-1')!=delivery_key(scope,'event-1')


def test_order_bundle_checks_scope_parent_duplicate_ids_and_currency():
    order=record();line=record('external_order_line');transaction=record('transaction_fact');refund=record('refund_void_fact')
    validate_order_bundle(order,(line,),(transaction,),(refund,))
    with pytest.raises(ContractViolation,match='duplicate_bundle_object'):validate_order_bundle(order,(line,line))
    data=fixture('external_order_line');data['identity']['restaurant_id']=2
    with pytest.raises(ContractViolation,match='bundle_scope_mismatch'):validate_order_bundle(order,(record('external_order_line',data),))
    data=fixture('transaction_fact');data['amount']['currency']='CAD'
    with pytest.raises(ContractViolation,match='bundle_currency_mismatch'):validate_order_bundle(order,(),(record('transaction_fact',data),))


def declaration(support='supported'):
    return ProviderDeclaration(provider='square',environment='sandbox',authentication_methods=['oauth_authorization_code'],capabilities={c.value:support for c in Capability})


def review(**changes):
    data=dict(provider='square',environment='sandbox',capability='orders',decision='approved',projection_contract_id='orders-projection-v1',evidence_reference='review-demo-1',reviewed_by_user_id=1,reviewed_at='2026-12-08T12:00:00Z',approved_read_scopes=['ORDERS_READ'],upstream_exclusion_verified=True)
    data.update(changes);return SourcePrivacyReview.model_validate(data)


def test_capabilities_cannot_be_omitted_or_silently_supported():
    with pytest.raises(ValidationError):ProviderCapabilities(orders='supported')
    data={c.value:'unsupported' for c in Capability};data['orders']='sometimes'
    with pytest.raises(ValidationError):ProviderCapabilities(**data)


def test_real_provider_cannot_declare_simulator_environment_or_no_auth():
    for change in [{'environment':'simulated'},{'authentication_methods':['none']}]:
        data=declaration().model_dump();data.update(change)
        with pytest.raises(ValidationError):ProviderDeclaration.model_validate(data)


def test_provider_auth_methods_are_not_forced_to_oauth():
    d=ProviderDeclaration(provider='toast',environment='production',authentication_methods=['client_credentials'],capabilities={c.value:'unverified' for c in Capability})
    assert d.authentication_methods==(AuthenticationMethod.CLIENT_CREDENTIALS,)


def test_only_explicit_reviewed_supported_capability_is_admitted():
    admit_capability(declaration(),review(),Capability.ORDERS,('ORDERS_READ',))
    for support in ['unsupported','unverified']:
        with pytest.raises(ContractViolation):admit_capability(declaration(support),review(),Capability.ORDERS,('ORDERS_READ',))
    for change in [{'decision':'pending'},{'provider':'toast'},{'environment':'production'},{'capability':'catalog'}]:
        with pytest.raises(ContractViolation):admit_capability(declaration(),review(**change),Capability.ORDERS,('ORDERS_READ',))


def test_source_approval_cannot_mean_downstream_filtering_only():
    with pytest.raises(ValidationError):review(upstream_exclusion_verified=False)


@pytest.mark.parametrize('scopes',[(),('ORDERS_READ','CUSTOMERS_READ'),('ORDERS_READ','ORDERS_READ'),('PAYMENTS_WRITE',)])
def test_unreviewed_excessive_missing_or_duplicate_scopes_are_rejected(scopes):
    with pytest.raises(ContractViolation):admit_capability(declaration(),review(),Capability.ORDERS,scopes)


def test_even_reviewed_prohibited_scope_is_not_admitted():
    with pytest.raises(ContractViolation):admit_capability(declaration(),review(approved_read_scopes=['CUSTOMERS_READ']),Capability.ORDERS,('CUSTOMERS_READ',))


def test_forged_models_are_revalidated_before_fingerprinting_or_admission():
    forged=record().model_copy(update={'identity':{'restaurant_id':True}})
    with pytest.raises(ContractViolation):content_fingerprint(forged)
    forged_review=review().model_copy(update={'upstream_exclusion_verified':False})
    with pytest.raises(ContractViolation):admit_capability(declaration(),forged_review,Capability.ORDERS,('ORDERS_READ',))


def test_fixture_processing_requires_no_socket(monkeypatch):
    def forbidden(*args,**kwargs):raise AssertionError('Phase A attempted network access')
    monkeypatch.setattr(socket.socket,'connect',forbidden)
    for kind in FACT_TYPES:record(kind)
    parse_sync_metadata(fixture('sync_metadata'))


def test_applied_modifier_quantity_and_amount_are_preserved_and_allowlisted():
    data=fixture('external_order_line')
    data['modifiers']=[{'modifier_id':'modifier-demo','quantity':'2.5','amount':{'currency':'USD','minor_units':100}}]
    line=record('external_order_line',data)
    assert line.modifiers[0].quantity==Decimal('2.5')
    assert line.modifiers[0].amount.minor_units==100
    data['modifiers'][0]['customer_email']='SANITIZED-REJECTED-VALUE'
    with pytest.raises(ContractViolation):record('external_order_line',data)


def test_optional_category_hierarchy_needs_feature_approval():
    data=fixture('catalog_category');data['parent_category_id']='parent-demo'
    with pytest.raises(ContractViolation):parse_pos_record('catalog_category',data)
    assert record('catalog_category',data).parent_category_id=='parent-demo'


@pytest.mark.parametrize('missing_sequence',[True,False])
def test_revision_cannot_change_ordering_evidence_mode(missing_sequence):
    previous=fixture();incoming=fixture()
    incoming['revision'].update(source_version='v2',source_updated_at='2026-12-08T13:00:00Z',comparable_sequence=2)
    (incoming if missing_sequence else previous)['revision']['comparable_sequence']=None
    with pytest.raises(ContractViolation,match='source_ordering_mode_changed'):
        assess_revision(record(payload=incoming),record(payload=previous))


def test_line_and_bundle_include_modifier_money_in_currency_checks():
    data=fixture('external_order_line')
    data['modifiers']=[{'modifier_id':'modifier-demo','quantity':'1','amount':{'currency':'JPY','minor_units':100}}]
    with pytest.raises(ContractViolation):record('external_order_line',data)
    data['unit_price']=None;data['line_total']=None
    line=record('external_order_line',data)
    order_data=fixture();order_data['amounts']=None
    with pytest.raises(ContractViolation,match='bundle_currency_mismatch'):
        validate_order_bundle(record(payload=order_data),(line,),(record('transaction_fact'),))


def test_allowlist_and_scope_registries_cannot_be_mutated():
    from app.contracts.pos import OPTIONAL_FIELDS, READ_SCOPE_CANDIDATES
    for registry,key in [(CURRENCY_EXPONENTS,'USD'),(FACT_TYPES,ObjectKind.ORDER),(READ_SCOPE_CANDIDATES,Provider.SQUARE),(OPTIONAL_FIELDS[ObjectKind.ORDER],'amounts')]:
        with pytest.raises(TypeError):registry[key]='unsafe'


@pytest.mark.parametrize('timestamp',['0001-01-01T00:00:00+14:00','9999-12-31T23:59:59-12:00'])
def test_timestamp_utc_overflow_has_a_safe_error(timestamp):
    data=fixture('sync_metadata');data['started_at']=timestamp
    with pytest.raises(ContractViolation,match='sync_metadata_rejected'):
        parse_sync_metadata(data)



def test_unordered_catalog_and_modifier_collections_have_stable_replay_identity():
    data=fixture('catalog_item');data['category_ids']=['category-b','category-a']
    reverse=deepcopy(data);reverse['category_ids'].reverse()
    assert assess_revision(record('catalog_item',data),record('catalog_item',reverse))==ImportDecision.EXACT_REPLAY
    data=fixture('external_order_line')
    data['modifiers']=[{'modifier_id':name,'quantity':'1','amount':None} for name in ['modifier-b','modifier-a']]
    reverse=deepcopy(data);reverse['modifiers'].reverse()
    assert assess_revision(record('external_order_line',data),record('external_order_line',reverse))==ImportDecision.EXACT_REPLAY



def test_documented_provider_inventory_support_does_not_admit_ingredient_import():
    with pytest.raises(ContractViolation,match='capability_not_admitted'):
        admit_capability(declaration(),review(capability='inventory',approved_read_scopes=['INVENTORY_READ']),Capability.INVENTORY,('INVENTORY_READ',))
