"""Offline metadata checks never establish provider access or business facts."""
from dataclasses import FrozenInstanceError
import json
import socket

import pytest

from app.integrations.pos.boundary import AdapterError, AdapterErrorCode
from app.integrations.pos import schema_probe as probe
from app.integrations.pos.square import SquareVerificationStatus


SECRET = "private-provider-error-token-DO-NOT-RETURN"


def leaf(name="String", kind="SCALAR"):
    return {"kind": kind, "name": name, "ofType": None}


def wrap(kind, inner):
    return {"kind": kind, "name": None, "ofType": inner}


def argument(name="id", ref=None):
    return {"name": name, "type": leaf("ID") if ref is None else ref}


def field(name="location", ref=None, args=None):
    return {"name": name, "type": leaf("Location", "OBJECT") if ref is None else ref,
            "args": [] if args is None else args}


def named(name="Query", kind="OBJECT", fields=None, inputs=None):
    return {"data": {"__type": {"kind": kind, "name": name,
            "fields": [] if fields is None and kind in {"OBJECT", "INTERFACE"} else fields,
            "inputFields": inputs}}}


def root(name="ActualQueryRoot"):
    return {"data": {"__schema": {"queryType": {"name": name}}}}


def encode(value):
    return json.dumps(value, ensure_ascii=False)


def rejected(payload, code=AdapterErrorCode.INVALID_RESPONSE, expected="Query"):
    with pytest.raises(AdapterError) as caught:
        probe.parse_named_type(payload, expected)
    error = caught.value
    assert error.code == code
    assert str(error) == code.value
    assert SECRET not in repr(error)
    assert SECRET not in repr(vars(error))
    assert error.__context__ is None
    assert error.__cause__ is None
    return error


def test_requests_are_fixed_introspection_documents_and_use_separate_variables():
    first = probe.query_root_request()
    assert first == {"query": "query JuttiQueryRoot { __schema { queryType { name } } }", "variables": {}}
    request = probe.named_type_request("DiscoveredMerchantType")
    assert request["query"] == probe.TYPE_QUERY
    assert "DiscoveredMerchantType" not in request["query"]
    assert request["variables"] == {"typeName": "DiscoveredMerchantType"}
    assert "__type(name: $typeName)" in request["query"]
    assert all(term not in request["query"] for term in
               ("currentMerchant", "orders", "payments", "customers", "defaultValue", "description"))
    first["variables"]["unsafe"] = SECRET
    request["variables"]["typeName"] = SECRET
    assert probe.query_root_request()["variables"] == {}
    assert probe.named_type_request("Query")["variables"] == {"typeName": "Query"}


@pytest.mark.parametrize("name", [None, True, 3, "", "1Query", "Query { customers { email } }", "Query\n", "Mérchant", "x" * 129])
def test_request_names_reject_injection_and_non_graphql_names(name):
    with pytest.raises(AdapterError) as caught:
        probe.named_type_request(name)
    assert caught.value.code == AdapterErrorCode.INVALID_RESPONSE
    assert caught.value.__context__ is None


@pytest.mark.parametrize("as_bytes", [False, True])
def test_discovers_actual_root_name_without_guessing_query(as_bytes):
    payload = encode(root("UnexpectedButLegalRoot"))
    assert probe.parse_query_root(payload.encode() if as_bytes else payload) == "UnexpectedButLegalRoot"


@pytest.mark.parametrize("value", [None, {}, {"queryType": None}, {"queryType": {}},
                                  {"queryType": {"name": None}}, {"queryType": {"name": "bad name"}},
                                  {"queryType": {"name": "Query", "token": SECRET}}])
def test_root_metadata_fails_closed_for_missing_null_or_unknown_values(value):
    with pytest.raises(AdapterError) as caught:
        probe.parse_query_root(encode({"data": {"__schema": value}}))
    assert caught.value.code == AdapterErrorCode.INVALID_RESPONSE
    assert SECRET not in str(caught.value)


def test_object_metadata_preserves_field_arguments_and_nested_nullability():
    ref = wrap("NON_NULL", wrap("LIST", wrap("NON_NULL", leaf("Location", "OBJECT"))))
    payload = named(fields=[field("locations", ref, [argument("filter", leaf("LocationFilter", "INPUT_OBJECT"))])])
    result = probe.parse_named_type(encode(payload), "Query")
    assert (result.name, result.kind) == ("Query", "OBJECT")
    assert result.fields[0].name == "locations"
    assert result.fields[0].type_signature == "[Location!]!"
    assert result.fields[0].arguments[0].type_signature == "LocationFilter"
    assert result.input_fields == ()
    assert (result.origin, result.evidence) == ("UNVERIFIED", "LOCALLY_VALIDATED_METADATA")
    with pytest.raises(FrozenInstanceError):
        result.origin = "VERIFIED"
    with pytest.raises(FrozenInstanceError):
        result.fields[0].name = "changed"
    assert isinstance(result.fields, tuple)
    assert isinstance(result.fields[0].arguments, tuple)


def test_input_object_accepts_legal_null_output_fields():
    result = probe.parse_named_type(encode(named("LocationFilter", "INPUT_OBJECT", inputs=[argument("id")])), "LocationFilter")
    assert result.fields == ()
    assert result.input_fields[0].name == "id"
    assert result.input_fields[0].type_signature == "ID"


@pytest.mark.parametrize("kind", ["SCALAR", "ENUM", "UNION"])
def test_non_field_types_accept_legal_null_field_collections(kind):
    result = probe.parse_named_type(encode(named("Currency", kind)), "Currency")
    assert result.kind == kind
    assert result.fields == result.input_fields == ()


@pytest.mark.parametrize("mutation", [
    lambda v: v.update(__type=None),
    lambda v: v.clear(),
    lambda v: v["__type"].update(name="DifferentType"),
    lambda v: v["__type"].update(fields=None),
    lambda v: v["__type"].update(inputFields=[]),
    lambda v: v["__type"].update(description=SECRET),
    lambda v: v.update(orders=[{"customer": SECRET}]),
])
def test_missing_type_wrong_name_and_unselected_data_are_not_accepted(mutation):
    payload = named()
    mutation(payload["data"])
    expected = AdapterErrorCode.SCHEMA_MISMATCH if payload["data"].get("__type", {}) and payload["data"]["__type"].get("name") == "DifferentType" else AdapterErrorCode.INVALID_RESPONSE
    rejected(encode(payload), expected)


@pytest.mark.parametrize("path", ["fields", "arguments", "input_fields"])
def test_duplicate_schema_member_names_are_rejected(path):
    if path == "input_fields":
        payload = named("Filter", "INPUT_OBJECT", inputs=[argument(), argument()])
        rejected(encode(payload), expected="Filter")
    else:
        payload = named(fields=[field(), field()] if path == "fields" else [field(args=[argument(), argument()])])
        rejected(encode(payload))


@pytest.mark.parametrize("payload", [
    '{"data":{"__type":null},"data":{"__type":null}}',
    '{"data":{"__type":{"kind":"OBJECT","name":"Query","name":"Other","fields":[],"inputFields":null}}}',
])
def test_duplicate_json_keys_are_rejected_before_projection(payload):
    rejected(payload)


@pytest.mark.parametrize("errors", [[{"message": SECRET, "extensions": {"token": SECRET}}], {"message": SECRET}, None])
def test_partial_and_malformed_graphql_errors_do_not_return_raw_error_bodies(errors):
    payload = named()
    payload["errors"] = errors
    rejected(encode(payload), AdapterErrorCode.PARTIAL_RESPONSE)


def test_empty_graphql_error_collection_is_allowed():
    payload = named()
    payload["errors"] = []
    assert probe.parse_named_type(encode(payload), "Query").name == "Query"


@pytest.mark.parametrize("key", ["extensions", "authorization", "customers"])
def test_unselected_envelope_siblings_cannot_enter_metadata(key):
    payload = named()
    payload[key] = SECRET
    rejected(encode(payload))


@pytest.mark.parametrize("ref", [
    {"kind": "LIST", "name": None},
    {"kind": "NON_NULL", "name": None, "ofType": None},
    {"kind": "LIST", "name": "Location", "ofType": leaf("Location", "OBJECT")},
    wrap("NON_NULL", wrap("NON_NULL", leaf())),
    {"kind": "SCALAR", "name": "String", "ofType": leaf()},
    {"kind": "SCALAR", "name": None, "ofType": None},
    {"kind": "UNKNOWN", "name": "String", "ofType": None},
    {"kind": "SCALAR", "name": "String", "ofType": None, "value": SECRET},
])
def test_truncated_and_incoherent_type_wrappers_are_rejected(ref):
    rejected(encode(named(fields=[field(ref=ref)])))


def test_terminal_reference_omits_of_type_only_at_the_fixed_selection_depth():
    ref = {"kind": "SCALAR", "name": "String"}
    for _ in range(probe.MAX_WRAPPERS):
        ref = wrap("LIST", ref)
    result = probe.parse_named_type(encode(named(fields=[field(ref=ref)])), "Query")
    assert result.fields[0].type_signature == "[" * probe.MAX_WRAPPERS + "String" + "]" * probe.MAX_WRAPPERS


@pytest.mark.parametrize("depth", range(probe.MAX_WRAPPERS))
def test_shallow_reference_cannot_omit_the_selected_of_type_key(depth):
    ref = {"kind": "SCALAR", "name": "String"}
    for _ in range(depth):
        ref = wrap("LIST", ref)
    rejected(encode(named(fields=[field(ref=ref)])))


def test_deep_terminal_cannot_include_an_unselected_of_type_key_even_when_null():
    ref = leaf()
    for _ in range(probe.MAX_WRAPPERS):
        ref = wrap("LIST", ref)
    rejected(encode(named(fields=[field(ref=ref)])))


def test_wrapper_limit_accepts_boundary_and_rejects_an_unresolved_terminal_wrapper():
    ref = {"kind": "SCALAR", "name": "String"}
    for _ in range(probe.MAX_WRAPPERS):
        ref = wrap("LIST", ref)
    assert probe.parse_named_type(encode(named(fields=[field(ref=ref)])), "Query").fields[0].type_signature == "[" * probe.MAX_WRAPPERS + "String" + "]" * probe.MAX_WRAPPERS

    # A further wrapper at the terminal selection has no selected child evidence.
    # Keep the response's exact selected keys rather than supplying an extra child.
    truncated = {"kind": "LIST", "name": None}
    for _ in range(probe.MAX_WRAPPERS):
        truncated = wrap("LIST", truncated)
    rejected(encode(named(fields=[field(ref=truncated)])))


@pytest.mark.parametrize("collection", ["fields", "arguments", "input_fields"])
def test_bounded_schema_collections_reject_oversized_results(collection):
    if collection == "fields":
        payload, expected = named(fields=[field("f" + str(i)) for i in range(probe.MAX_FIELDS + 1)]), "Query"
    elif collection == "arguments":
        payload, expected = named(fields=[field(args=[argument("a" + str(i)) for i in range(probe.MAX_ARGUMENTS + 1)])]), "Query"
    else:
        payload, expected = named("Filter", "INPUT_OBJECT", inputs=[argument("a" + str(i)) for i in range(probe.MAX_FIELDS + 1)]), "Filter"
    rejected(encode(payload), expected=expected)


@pytest.mark.parametrize("payload", [" " * (probe.MAX_BYTES + 1), b" " * (probe.MAX_BYTES + 1), "é" * (probe.MAX_BYTES // 2 + 1)])
def test_byte_limits_apply_before_json_decode_including_multibyte_text(payload):
    rejected(payload, AdapterErrorCode.CAPACITY_EXCEEDED)


@pytest.mark.parametrize("payload", ["not json", "{", b"\xff", "NaN", "Infinity", "[" * 2000 + "]" * 2000, {"data": {}}, None])
def test_malformed_nonfinite_deep_or_nontext_input_has_safe_errors(payload):
    rejected(payload)


def test_pure_queries_and_parsing_never_activate_square_or_contact_a_socket(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Metadata preparation attempted network access")
    monkeypatch.setattr(socket, "socket", forbidden)
    before = SquareVerificationStatus().model_dump()
    probe.query_root_request()
    probe.named_type_request("Query")
    probe.parse_query_root(encode(root()))
    probe.parse_named_type(encode(named()), "Query")
    assert SquareVerificationStatus().model_dump() == before
    assert before["network_available"] is before["live_admitted"] is False


@pytest.mark.parametrize("ref", [leaf("Filter", "INPUT_OBJECT"), wrap("LIST", leaf("Filter", "INPUT_OBJECT"))])
def test_output_fields_cannot_return_input_only_types(ref):
    rejected(encode(named(fields=[field(ref=ref)])))


@pytest.mark.parametrize("ref", [leaf("Location", "OBJECT"), leaf("Node", "INTERFACE"),
                                 leaf("Result", "UNION"), wrap("NON_NULL", leaf("Location", "OBJECT"))])
def test_arguments_and_input_fields_cannot_use_output_only_types(ref):
    rejected(encode(named(fields=[field(args=[argument(ref=ref)])])))
    rejected(encode(named("Filter", "INPUT_OBJECT", inputs=[argument(ref=ref)])), expected="Filter")


@pytest.mark.parametrize("value", ["1field", "bad name", "naïve", SECRET + "\n"])
def test_schema_member_names_follow_graphql_grammar(value):
    rejected(encode(named(fields=[field(value)])))
    rejected(encode(named(fields=[field(args=[argument(value)])])))
    rejected(encode(named("Filter", "INPUT_OBJECT", inputs=[argument(value)])), expected="Filter")


def test_utf16_encoded_json_is_not_silently_accepted_as_utf8_metadata():
    rejected(encode(named()).encode("utf-16"))


def test_unencodable_json_text_returns_a_safe_error():
    rejected("\ud800")


def test_field_and_argument_collection_limits_accept_the_declared_boundary():
    fields = [field("f" + str(i)) for i in range(probe.MAX_FIELDS)]
    fields[0]["args"] = [argument("a" + str(i)) for i in range(probe.MAX_ARGUMENTS)]
    result = probe.parse_named_type(encode(named(fields=fields)), "Query")
    assert len(result.fields) == probe.MAX_FIELDS
    assert len(result.fields[0].arguments) == probe.MAX_ARGUMENTS
