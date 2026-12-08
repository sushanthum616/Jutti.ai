"""Pure state/guard acceptance examples. No database or provider calls."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.contracts.common import ContractViolation
from app.contracts.operations import (
    ConnectionSnapshot, ConnectionState, CoverageEvidence, FinancialFact, FinancialState,
    GrantSnapshot, InboxAction, InboxItem, InboxKind, IncidentState, InventoryApplication,
    InventoryEffect, LowStockObservation, NotificationIncident, NotificationUserState,
    OutboxEnvelope, PersonalNotificationState, PaymentAllocation, ReconciliationEvidence,
    ReconciliationRecord, ReconciliationState, ResolutionEvidence, accept_financial_revision,
    authorize_write, change_personal_state, evaluate_low_stock, expire_snooze,
    reconcile_automatically, resolve_reconciliation, transition_connection, transition_inventory_effect,
)

T = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
EPISODE = UUID("00000000-0000-4000-8000-000000000001")
NEXT = UUID("00000000-0000-4000-8000-000000000002")


def grant(**changes):
    return GrantSnapshot(**dict(dict(restaurant_id=1, user_id=7, identity_link_id=8,
        identity_link_version=1, role="manager", user_is_active=True, link_state="active"), **changes))


def record(**changes):
    return ReconciliationRecord(**dict(dict(restaurant_id=1, order_id=9, version=1,
        state="PENDING", amount_due_minor=1200, currency="USD"), **changes))


def allocation(**changes):
    return PaymentAllocation(**dict(dict(restaurant_id=1, connection_id=2,
        transaction_id="transaction-A", order_id=9, currency="USD", amount_minor=1200,
        confirmed=True, basis="EXACT_SOURCE_REFERENCE"), **changes))


def coverage(**changes):
    return CoverageEvidence(**dict(dict(restaurant_id=1, connection_id=2, connection_generation=1,
        start_at=T-timedelta(days=1), covered_through=T, last_success_at=T,
        complete=True, healthy=True), **changes))


def evidence(**changes):
    return ReconciliationEvidence(**dict(dict(restaurant_id=1, order_id=9, connection_id=2,
        connection_generation=1, completed_activity_reference="completed-9",
        completed_at=T-timedelta(hours=1), grace_seconds=300, max_sync_age_seconds=300, coverage=coverage(), allocations=()), **changes))


def review(**changes):
    return ResolutionEvidence(**dict(dict(restaurant_id=1, order_id=9, actor_id=7,
        command_id=EPISODE, reason_code="manager_review", business_record_reference="sale-9",
        occurred_at=T), **changes))


def obs(version=1, condition="low_stock", **changes):
    return LowStockObservation(**dict(dict(restaurant_id=1, ingredient_id=4,
        aggregate_version=version, condition=condition), **changes))


def open_incident():
    return evaluate_low_stock(None, obs(), new_episode_id=EPISODE)


def financial(**changes):
    return FinancialFact(**dict(dict(restaurant_id=1, connection_id=2,
        source_transaction_id="transaction-A", accepted_revision=1, currency="USD",
        original_amount_minor=1200, refunded_amount_minor=0, state="ACTIVE"), **changes))


def test_current_locked_grant_allows_owner_manager_and_no_mutation():
    for role in ["owner", "manager"]:
        current=grant(role=role)
        assert authorize_write(current,current,1) is None
        assert current.identity_link_version == 1


@pytest.mark.parametrize("changes", [dict(restaurant_id=2),dict(user_id=8),dict(identity_link_id=9),
    dict(identity_link_version=2),dict(role="staff"),dict(user_is_active=False),dict(link_state="disabled")])
def test_revocation_and_scope_change_between_lookup_and_command_are_denied(changes):
    with pytest.raises(ContractViolation, match="write_access_denied"):
        authorize_write(grant(),grant(**changes),1)


@pytest.mark.parametrize("restaurant", [True, "1", 1.0, 0, -1])
def test_requested_scope_does_not_coerce(restaurant):
    with pytest.raises(ContractViolation):authorize_write(grant(),grant(),restaurant)


def test_model_construct_does_not_bypass_public_guard():
    bad=GrantSnapshot.model_construct(**dict(grant().model_dump(), role="administrator"))
    with pytest.raises(ContractViolation,match="invalid_contract"):authorize_write(grant(),bad,1)


def test_sale_inventory_pending_does_not_need_recipe_or_stock_facts():
    current=InventoryApplication(restaurant_id=1,order_id=9,version=1,state="PENDING_SETUP",reason_code="recipe_missing")
    assert current.inventory_operation_id is None
    applied=transition_inventory_effect(current,InventoryEffect.APPLIED,1,operation_id=14)
    assert applied.state==InventoryEffect.APPLIED and applied.inventory_operation_id==14
    assert current.state==InventoryEffect.PENDING_SETUP
    with pytest.raises(ContractViolation):transition_inventory_effect(applied,InventoryEffect.PENDING_SETUP,2,reason_code="refund")


def test_inventory_application_requires_evidence_and_current_version():
    current=InventoryApplication(restaurant_id=1,order_id=9,version=1,state="NEEDS_REVIEW",reason_code="insufficient_stock")
    with pytest.raises(ContractViolation):transition_inventory_effect(current,InventoryEffect.APPLIED,1)
    with pytest.raises(ContractViolation,match="stale"):transition_inventory_effect(current,InventoryEffect.APPLIED,2,operation_id=14)


def test_disconnect_fences_old_refresh_and_sync():
    connected=ConnectionSnapshot(restaurant_id=1,connection_id=2,generation=4,state="CONNECTED")
    syncing=transition_connection(connected,ConnectionState.SYNCING,4,expected_state_version=1)
    disconnected=transition_connection(syncing,ConnectionState.DISCONNECTED,4,expected_state_version=2)
    assert disconnected.generation==5
    with pytest.raises(ContractViolation,match="stale_connection_generation"):
        transition_connection(disconnected,ConnectionState.CONNECTED,4,expected_state_version=2)
    connecting=transition_connection(disconnected,ConnectionState.CONNECTING,5,expected_state_version=3)
    assert connecting.generation==6
    assert transition_connection(connecting,ConnectionState.CONNECTED,6,expected_state_version=4).state==ConnectionState.CONNECTED


def test_revoked_connection_also_changes_generation():
    connected=ConnectionSnapshot(restaurant_id=1,connection_id=2,generation=4,state="SYNCING")
    assert transition_connection(connected,ConnectionState.RECONNECT_REQUIRED,4,expected_state_version=1).generation==5
    with pytest.raises(ContractViolation):transition_connection(connected,ConnectionState.CONNECTING,4,expected_state_version=1)


@pytest.mark.parametrize("state,target", [("DISCONNECTED","SYNCING"),("CONNECTING","SYNC_FAILED"),("RECONNECT_REQUIRED","CONNECTED")])
def test_invalid_connection_shortcuts_are_rejected(state,target):
    with pytest.raises(ContractViolation):
        transition_connection(ConnectionSnapshot(restaurant_id=1,connection_id=2,generation=1,state=state),target,1,expected_state_version=1)


def test_missing_sale_requires_complete_healthy_coverage_and_grace():
    result=reconcile_automatically(record(),evidence(),1,now=T)
    assert result.state==ReconciliationState.MISSING and result.version==2
    assert record().state==ReconciliationState.PENDING


@pytest.mark.parametrize("changes", [dict(coverage=None),dict(coverage=coverage(complete=False)),
    dict(coverage=coverage(healthy=False)),dict(coverage=coverage(start_at=T)),
    dict(coverage=coverage(covered_through=T-timedelta(hours=1))),
    dict(completed_activity_reference=None,completed_at=None),dict(grace_seconds=7200)])
def test_no_missing_sale_false_positive_for_outage_delay_or_absent_activity(changes):
    assert reconcile_automatically(record(),evidence(**changes),1,now=T).state==ReconciliationState.PENDING


def test_partial_and_split_payment_semantics():
    partial=evidence(allocations=(allocation(amount_minor=500),))
    assert reconcile_automatically(record(),partial,1,now=T).state==ReconciliationState.PENDING
    split=evidence(allocations=(allocation(amount_minor=500),allocation(transaction_id="transaction-B",amount_minor=700)))
    assert reconcile_automatically(record(),split,1,now=T).state==ReconciliationState.MATCHED
    uncertain=evidence(allocations=(allocation(confirmed=False),))
    assert reconcile_automatically(record(),uncertain,1,now=T).state==ReconciliationState.PENDING


def test_amount_and_nearby_time_cannot_claim_matching_basis():
    with pytest.raises(ValidationError):allocation(basis="AMOUNT_AND_TIME")


@pytest.mark.parametrize("changes", [dict(restaurant_id=2),dict(order_id=10),dict(connection_id=3),dict(currency="EUR")])
def test_payment_allocation_is_scoped_and_currency_exact(changes):
    with pytest.raises(ContractViolation,match="allocation_scope"):
        reconcile_automatically(record(),evidence(allocations=(allocation(**changes),)),1,now=T)


def test_duplicate_allocation_is_not_a_split_payment():
    with pytest.raises(ContractViolation,match="duplicate_payment"):
        reconcile_automatically(record(),evidence(allocations=(allocation(amount_minor=600),allocation(amount_minor=600))),1,now=T)


@pytest.mark.parametrize("changes", [dict(restaurant_id=2),dict(connection_id=3),dict(connection_generation=2)])
def test_wrong_coverage_is_not_accepted(changes):
    with pytest.raises(ContractViolation,match="coverage_scope"):
        reconcile_automatically(record(),evidence(coverage=coverage(**changes)),1,now=T)


def test_future_activity_and_future_coverage_rejected():
    with pytest.raises(ContractViolation,match="future_completed"):
        reconcile_automatically(record(),evidence(completed_at=T+timedelta(seconds=1)),1,now=T)
    with pytest.raises(ContractViolation,match="future_coverage"):
        reconcile_automatically(record(),evidence(coverage=coverage(last_success_at=T+timedelta(seconds=1))),1,now=T)


@pytest.mark.parametrize("target", ["MANUALLY_RECORDED","COMPLIMENTARY","VOIDED","REVIEWED"])
def test_human_resolution_needs_review_and_does_not_apply_stock(target):
    result=resolve_reconciliation(record(state="MISSING"),target,review(),grant(),1,authenticated_grant=grant())
    assert result.state.value==target and result.version==2
    assert "inventory" not in result.model_dump_json()
    assert "amount_due_minor" in result.model_dump_json()


def test_manual_resolution_can_link_late_pos_without_second_revenue_fact():
    manual=record(state="MANUALLY_RECORDED",version=2)
    confirmed=evidence(allocations=(allocation(),))
    # Polling does not overwrite the earlier reviewed classification.
    assert reconcile_automatically(manual,confirmed,2,now=T)==manual
    linked=resolve_reconciliation(manual,"MATCHED",review(),grant(),2,authenticated_grant=grant(),match_evidence=confirmed)
    assert linked.state==ReconciliationState.MATCHED and linked.amount_due_minor==manual.amount_due_minor


@pytest.mark.parametrize("change", [dict(actor_id=99),dict(restaurant_id=2),dict(order_id=10)])
def test_review_evidence_cannot_be_moved_between_people_or_orders(change):
    with pytest.raises(ContractViolation,match="resolution_scope"):
        resolve_reconciliation(record(),"REVIEWED",review(**change),grant(),1,authenticated_grant=grant())


def test_review_cannot_claim_unconfirmed_match_or_replay_without_saved_receipt():
    with pytest.raises(ContractViolation,match="confirmed_match"):
        resolve_reconciliation(record(),"MATCHED",review(),grant(),1,authenticated_grant=grant())
    with pytest.raises(ContractViolation,match="saved_receipt"):
        resolve_reconciliation(record(state="REVIEWED"),"REVIEWED",review(),grant(),1,authenticated_grant=grant())


def test_refund_lifecycle_partial_then_full_preserves_original_sale():
    current=financial()
    partial=accept_financial_revision(current,financial(accepted_revision=2,state="PARTIALLY_REFUNDED",refunded_amount_minor=200))
    full=accept_financial_revision(partial,financial(accepted_revision=3,state="REFUNDED",refunded_amount_minor=1200))
    assert full.original_amount_minor==1200 and full.refunded_amount_minor==1200
    assert current.state==FinancialState.ACTIVE
    assert accept_financial_revision(full,full)==full


@pytest.mark.parametrize("changes", [dict(state="REFUNDED",refunded_amount_minor=1199),
    dict(state="PARTIALLY_REFUNDED",refunded_amount_minor=0),dict(state="PARTIALLY_REFUNDED",refunded_amount_minor=1200),
    dict(state="ACTIVE",refunded_amount_minor=1),dict(state="VOIDED",refunded_amount_minor=1)])
def test_refund_totals_must_match_state(changes):
    with pytest.raises(ValidationError):financial(**changes)


def test_refund_void_history_cannot_regress_or_change_identity():
    partial=financial(accepted_revision=2,state="PARTIALLY_REFUNDED",refunded_amount_minor=200)
    with pytest.raises(ContractViolation,match="regression"):
        accept_financial_revision(partial,financial(accepted_revision=3))
    with pytest.raises(ContractViolation,match="financial_identity"):
        accept_financial_revision(financial(),financial(accepted_revision=2,currency="EUR"))
    with pytest.raises(ContractViolation,match="invalid_void"):
        accept_financial_revision(partial,financial(accepted_revision=3,state="VOIDED"))
    with pytest.raises(ContractViolation,match="stale"):
        accept_financial_revision(partial,financial())
    with pytest.raises(ContractViolation,match="revision_conflict"):
        accept_financial_revision(financial(),financial(state="VOIDED"))
    voided=accept_financial_revision(financial(),financial(accepted_revision=2,state="VOIDED"))
    with pytest.raises(ContractViolation,match="terminal"):
        accept_financial_revision(voided,financial(accepted_revision=3))


@pytest.mark.parametrize("condition", ["unknown_stock","unconfigured","inactive","above_threshold"])
def test_missing_or_inactive_stock_does_not_create_low_alert(condition):
    assert evaluate_low_stock(None,obs(condition=condition),new_episode_id=EPISODE) is None


def test_repeated_low_events_keep_one_episode_then_recovery_and_recross():
    first=open_incident()
    repeated=evaluate_low_stock(first,obs(2),new_episode_id=NEXT)
    assert repeated.episode_id==first.episode_id and repeated.deduplication_key==first.deduplication_key
    assert evaluate_low_stock(repeated,obs(2))==repeated
    recovered=evaluate_low_stock(repeated,obs(3,"above_threshold"))
    assert recovered.state==IncidentState.RESOLVED and recovered.resolution_reason=="recovered"
    new=evaluate_low_stock(recovered,obs(4),new_episode_id=NEXT)
    assert new.state==IncidentState.OPEN and new.deduplication_key!=first.deduplication_key


def test_unknown_stock_cannot_claim_recovery_and_removed_configuration_is_explicit():
    unknown=evaluate_low_stock(open_incident(),obs(2,"unknown_stock"))
    assert unknown.state==IncidentState.OPEN and unknown.last_condition=="unknown_stock"
    removed=evaluate_low_stock(unknown,obs(3,"unconfigured"))
    assert removed.state==IncidentState.RESOLVED and removed.resolution_reason=="threshold_removed"


def test_incident_ordering_scope_and_new_episode_are_checked():
    with pytest.raises(ContractViolation,match="incident_scope"):
        evaluate_low_stock(open_incident(),obs(2,ingredient_id=9))
    with pytest.raises(ContractViolation,match="stale_condition"):
        evaluate_low_stock(evaluate_low_stock(open_incident(),obs(2)),obs())
    with pytest.raises(ContractViolation,match="condition_version"):
        evaluate_low_stock(open_incident(),obs(condition="above_threshold"))
    with pytest.raises(ContractViolation,match="new_episode"):
        evaluate_low_stock(None,obs())
    recovered=evaluate_low_stock(open_incident(),obs(2,"above_threshold"))
    with pytest.raises(ContractViolation,match="episode_reuse"):
        evaluate_low_stock(recovered,obs(3),new_episode_id=EPISODE)


def personal(**changes):
    return NotificationUserState(**dict(dict(restaurant_id=1,episode_id=EPISODE,user_id=7,state="UNREAD"),**changes))


def test_acknowledge_and_snooze_never_resolve_incident():
    incident=open_incident()
    ack=change_personal_state(personal(),"ACKNOWLEDGED",incident,grant(),now=T,authenticated_grant=grant())
    assert ack.state==PersonalNotificationState.ACKNOWLEDGED and incident.state==IncidentState.OPEN
    snoozed=change_personal_state(ack,"SNOOZED",incident,grant(),now=T,authenticated_grant=grant(),snoozed_until=T+timedelta(hours=1))
    assert expire_snooze(snoozed,now=T)==snoozed
    assert expire_snooze(snoozed,now=T+timedelta(hours=1)).state==PersonalNotificationState.READ
    assert incident.state==IncidentState.OPEN


@pytest.mark.parametrize("until", [T,T-timedelta(seconds=1),T+timedelta(days=8),T.replace(tzinfo=None)])
def test_snooze_requires_bounded_future_aware_expiry(until):
    with pytest.raises(ContractViolation):
        change_personal_state(personal(),"SNOOZED",open_incident(),grant(),now=T,authenticated_grant=grant(),snoozed_until=until)


def test_personal_state_is_per_user_and_restaurant():
    with pytest.raises(ContractViolation):change_personal_state(personal(user_id=8),"READ",open_incident(),grant(),now=T,authenticated_grant=grant())
    with pytest.raises(ContractViolation):change_personal_state(personal(episode_id=NEXT),"READ",open_incident(),grant(),now=T,authenticated_grant=grant())


def envelope(**changes):
    return OutboxEnvelope(**dict(dict(event_id=EPISODE,restaurant_id=1,aggregate_kind="inventory",aggregate_id=4,
        aggregate_version=1,correlation_id="request-1",occurred_at=T,
        payload=dict(kind="inventory_changed",ingredient_id=4,operation_id=10)),**changes))


def test_outbox_contains_only_safe_typed_work_references():
    event=envelope()
    assert event.payload.operation_id==10 and event.restaurant_id==1
    assert set(event.model_dump()["payload"])=={"kind","ingredient_id","operation_id"}
    assert "token" not in event.model_dump_json()
    assert event==OutboxEnvelope.model_validate_json(event.model_dump_json())


@pytest.mark.parametrize("field,value", [("access_token","secret"),("raw_provider_payload",{}),("customer_email","guest@example.invalid")])
def test_outbox_rejects_forbidden_payload_fields(field,value):
    with pytest.raises(ValidationError):envelope(payload=dict(kind="inventory_changed",ingredient_id=4,operation_id=10,**{field:value}))


def test_outbox_rejects_cross_aggregate_and_untyped_metadata():
    with pytest.raises(ValidationError):envelope(aggregate_id=9)
    with pytest.raises(ValidationError):envelope(payload={"kind":"anything","raw":{}})
    with pytest.raises(ValidationError):envelope(metadata={"token":"secret"})


@pytest.mark.parametrize("kind,action", [("LOW_STOCK","VIEW_HISTORY"),("SALE_NEEDS_REVIEW","REVIEW_SALE"),
    ("POS_CONNECTION_ISSUE","REVIEW_CONNECTION"),("POS_SYNC_FAILURE","REVIEW_CONNECTION"),
    ("WASTE_FOLLOW_UP","RECORD_WASTE"),("INVENTORY_SETUP_REQUIRED","COMPLETE_SETUP")])
def test_unified_inbox_can_represent_six_actionable_conditions(kind,action):
    item=InboxItem(restaurant_id=1,incident_id=EPISODE,kind=kind,resource_id=4,
        condition_state="OPEN",personal_state="UNREAD",action=action)
    assert item.action.value==action
    with pytest.raises(ValidationError):InboxItem.model_validate(dict(item.model_dump(),action_url="https://untrusted.invalid"))


def test_inbox_does_not_offer_unrelated_action():
    with pytest.raises(ValidationError):InboxItem(restaurant_id=1,incident_id=EPISODE,kind=InboxKind.LOW_STOCK,
        resource_id=4,condition_state=IncidentState.OPEN,personal_state="UNREAD",action=InboxAction.REVIEW_SALE)


def test_review_rechecks_identity_link_version_not_just_user_role():
    with pytest.raises(ContractViolation,match="write_access_denied"):
        resolve_reconciliation(record(),"REVIEWED",review(),grant(identity_link_version=2),1,authenticated_grant=grant())


def test_invalid_incident_state_cannot_look_resolved_while_low():
    with pytest.raises(ValidationError):
        NotificationIncident(restaurant_id=1,ingredient_id=4,episode_id=EPISODE,state="RESOLVED",
            last_observation_version=1,last_condition="low_stock",resolution_reason="recovered")


def test_late_confirmed_payment_resolves_missing_incident():
    missing=reconcile_automatically(record(),evidence(),1,now=T)
    matched=reconcile_automatically(missing,evidence(allocations=(allocation(),)),2,now=T)
    assert matched.state==ReconciliationState.MATCHED and matched.version==3


@pytest.mark.parametrize("state,expected", [("PENDING","PENDING"),("MISSING","NEEDS_REVIEW"),
    ("MATCHED","RESOLVED"),("MANUALLY_RECORDED","RESOLVED"),("COMPLIMENTARY","RESOLVED"),
    ("VOIDED","RESOLVED"),("REVIEWED","RESOLVED")])
def test_reconciliation_frontend_state_is_explicit(state,expected):
    from app.contracts.operations import reconciliation_frontend_state
    assert reconciliation_frontend_state(record(state=state)).value==expected


def test_frontend_contract_codes_are_finite_and_keep_uncertain_waste_separate():
    from app.contracts.operations import InventoryFrontendState, WasteFrontendState
    assert {"CONFIGURED","MISSING_CATEGORY","MISSING_CONVERSION","LOW_STOCK"} <= set(InventoryFrontendState)
    assert WasteFrontendState.UNCERTAIN != WasteFrontendState.INSUFFICIENT_STOCK
    assert WasteFrontendState.DUPLICATE_REPLAY != WasteFrontendState.RECORDING



def test_maximum_datetime_cannot_overflow_grace_or_snooze():
    maximum=datetime.max.replace(tzinfo=timezone.utc)
    with pytest.raises(ContractViolation,match="invalid_grace_period_end"):
        reconcile_automatically(record(),evidence(completed_at=maximum,grace_seconds=1,coverage=None),1,now=maximum)
    late=maximum-timedelta(days=1)
    snoozed=change_personal_state(personal(),"SNOOZED",open_incident(),grant(),now=late,
        authenticated_grant=grant(),snoozed_until=maximum)
    assert snoozed.snoozed_until==maximum



def test_stale_successful_sync_cannot_raise_missing_sale():
    old=coverage(covered_through=T-timedelta(minutes=20),last_success_at=T-timedelta(minutes=20))
    assert reconcile_automatically(record(),evidence(coverage=old),1,now=T).state==ReconciliationState.PENDING



def test_old_sync_completion_cannot_finish_new_retry_with_same_generation():
    connected=ConnectionSnapshot(restaurant_id=1,connection_id=2,generation=4,state="CONNECTED")
    run_a=transition_connection(connected,"SYNCING",4,expected_state_version=1)
    failed=transition_connection(run_a,"SYNC_FAILED",4,expected_state_version=2)
    run_b=transition_connection(failed,"SYNCING",4,expected_state_version=3)
    assert run_b.generation==run_a.generation==4
    assert run_b.state_version==4
    with pytest.raises(ContractViolation,match="stale_connection_state_version"):
        transition_connection(run_b,"CONNECTED",4,expected_state_version=run_a.state_version)
    finished=transition_connection(run_b,"CONNECTED",4,expected_state_version=run_b.state_version)
    assert finished.state_version==5



def test_same_state_noop_still_checks_state_version_before_returning():
    current=ConnectionSnapshot(restaurant_id=1,connection_id=2,generation=4,state_version=6,state="SYNCING")
    with pytest.raises(ContractViolation,match="stale_connection_state_version"):
        transition_connection(current,"SYNCING",4,expected_state_version=5)
    assert transition_connection(current,"SYNCING",4,expected_state_version=6)==current


@pytest.mark.parametrize("version", [True,0,-1,"1",1.0])
def test_connection_state_version_is_strict_and_positive(version):
    with pytest.raises(ValidationError):
        ConnectionSnapshot(restaurant_id=1,connection_id=2,generation=1,state_version=version,state="CONNECTED")
    with pytest.raises(ContractViolation):
        transition_connection(ConnectionSnapshot(restaurant_id=1,connection_id=2,generation=1,state="CONNECTED"),
                              "SYNCING",1,expected_state_version=version)



def test_terminal_void_replay_and_newer_unchanged_evidence_are_safe():
    voided=financial(accepted_revision=2,state='VOIDED')
    assert accept_financial_revision(voided,voided)==voided
    advanced=accept_financial_revision(voided,financial(accepted_revision=3,state='VOIDED'))
    assert advanced.accepted_revision==3 and advanced.state==FinancialState.VOIDED
    with pytest.raises(ContractViolation,match='terminal_financial_state'):
        accept_financial_revision(advanced,financial(accepted_revision=4,state='ACTIVE'))
