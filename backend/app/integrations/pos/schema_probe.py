"""Pure, manual GraphQL metadata preparation. No transport or provider admission.

Results are locally validated metadata with unverified origin. They do not prove
permissions, merchant/location binding, freshness or source revision semantics.
"""
from dataclasses import dataclass, field
import json
import re

from app.integrations.pos.boundary import AdapterError, AdapterErrorCode

MAX_BYTES = 256 * 1024
MAX_FIELDS = 256
MAX_ARGUMENTS = 32
MAX_WRAPPERS = 6
_NAME = re.compile(r"[_A-Za-z][_0-9A-Za-z]{0,127}", re.ASCII)
_NAMED_KINDS = frozenset({"SCALAR", "OBJECT", "INTERFACE", "UNION", "ENUM", "INPUT_OBJECT"})

ROOT_QUERY = "query JuttiQueryRoot { __schema { queryType { name } } }"
# One bounded type reference selection, not a recursively executed schema walk.
_TYPE_SELECTION = "kind name"
for _ in range(MAX_WRAPPERS):
    _TYPE_SELECTION = "kind name ofType { " + _TYPE_SELECTION + " }"
TYPE_QUERY = (
    "query JuttiNamedType($typeName: String!) { "
    "__type(name: $typeName) { kind name fields { name type { "
    + _TYPE_SELECTION + " } args { name type { " + _TYPE_SELECTION
    + " } } } inputFields { name type { " + _TYPE_SELECTION + " } } } }"
)


@dataclass(frozen=True)
class ArgumentMetadata:
    name: str
    type_signature: str


@dataclass(frozen=True)
class FieldMetadata:
    name: str
    type_signature: str
    arguments: tuple[ArgumentMetadata, ...]


@dataclass(frozen=True)
class TypeMetadata:
    name: str
    kind: str
    fields: tuple[FieldMetadata, ...]
    input_fields: tuple[ArgumentMetadata, ...]
    origin: str = field(init=False, default="UNVERIFIED")
    evidence: str = field(init=False, default="LOCALLY_VALIDATED_METADATA")


def _name(value):
    if type(value) is not str or _NAME.fullmatch(value) is None:
        raise ValueError("Invalid metadata name")
    return value


def query_root_request():
    return {"query": ROOT_QUERY, "variables": {}}


def named_type_request(type_name):
    # Name is a variable, never interpolated into the fixed query document.
    result = None
    try:
        result = {"query": TYPE_QUERY, "variables": {"typeName": _name(type_name)}}
    except (ValueError, TypeError):
        pass
    type_name = None
    if result is None:
        raise AdapterError(AdapterErrorCode.INVALID_RESPONSE)
    return result


def _object(value, required):
    if type(value) is not dict or set(value) != set(required):
        raise ValueError("Unexpected metadata shape")
    return value


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _decode(payload):
    if type(payload) not in (str, bytes):
        raise ValueError("JSON text required")
    if len(payload) > MAX_BYTES:
        raise _ProbeFailure(AdapterErrorCode.CAPACITY_EXCEEDED)
    if type(payload) is str and len(payload.encode("utf-8")) > MAX_BYTES:
        raise _ProbeFailure(AdapterErrorCode.CAPACITY_EXCEEDED)
    if type(payload) is bytes:
        payload = payload.decode("utf-8")
    value = json.loads(payload, object_pairs_hook=_pairs,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
    # No business roots, debugging extensions, raw messages or response archives.
    if type(value) is not dict or not set(value) <= {"data", "errors"}:
        raise ValueError("Unexpected envelope")
    if "errors" in value and (type(value["errors"]) is not list or value["errors"]):
        raise _ProbeFailure(AdapterErrorCode.PARTIAL_RESPONSE)
    if type(value.get("data")) is not dict:
        raise ValueError("Metadata data required")
    return value["data"]


class _ProbeFailure(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code.value)


def _type_ref(value, depth=0, *, input_type=False):
    expected_keys = {"kind", "name", "ofType"} if depth < MAX_WRAPPERS else {"kind", "name"}
    if type(value) is not dict or set(value) != expected_keys:
        raise ValueError("Invalid type reference selection")
    kind = value["kind"]
    if kind in ("LIST", "NON_NULL"):
        if depth >= MAX_WRAPPERS or value["name"] is not None or "ofType" not in value:
            raise ValueError("Truncated wrapper")
        inner = value["ofType"]
        if kind == "NON_NULL" and type(inner) is dict and inner.get("kind") == "NON_NULL":
            raise ValueError("Nested non-null wrapper")
        signature = _type_ref(inner, depth + 1, input_type=input_type)
        return "[" + signature + "]" if kind == "LIST" else signature + "!"
    allowed = {"SCALAR", "ENUM", "INPUT_OBJECT"} if input_type else _NAMED_KINDS - {"INPUT_OBJECT"}
    if kind not in allowed or value.get("ofType") is not None:
        raise ValueError("Invalid named type")
    return _name(value["name"])


def _inputs(values, limit):
    if type(values) is not list or len(values) > limit:
        raise ValueError("Invalid input collection")
    result = []
    seen = set()
    for item in values:
        _object(item, {"name", "type"})
        name = _name(item["name"])
        if name in seen:
            raise ValueError("Duplicate input name")
        seen.add(name)
        result.append(ArgumentMetadata(name, _type_ref(item["type"], input_type=True)))
    return tuple(result)


def _root(data, expected):
    _object(data, {"__schema"})
    schema = _object(data["__schema"], {"queryType"})
    root = _object(schema["queryType"], {"name"})
    return _name(root["name"])


def _named(data, expected):
    _name(expected)
    _object(data, {"__type"})
    value = _object(data["__type"], {"kind", "name", "fields", "inputFields"})
    if _name(value["name"]) != expected:
        raise _ProbeFailure(AdapterErrorCode.SCHEMA_MISMATCH)
    kind = value["kind"]
    if type(kind) is not str or kind not in _NAMED_KINDS:
        raise ValueError("Unexpected type kind")
    fields = []
    if kind in {"OBJECT", "INTERFACE"}:
        if type(value["fields"]) is not list or len(value["fields"]) > MAX_FIELDS or value["inputFields"] is not None:
            raise ValueError("Invalid object metadata")
        seen = set()
        for item in value["fields"]:
            _object(item, {"name", "type", "args"})
            name = _name(item["name"])
            if name in seen:
                raise ValueError("Duplicate field name")
            seen.add(name)
            fields.append(FieldMetadata(name, _type_ref(item["type"]), _inputs(item["args"], MAX_ARGUMENTS)))
    elif value["fields"] is not None:
        raise ValueError("Unexpected fields")
    inputs = _inputs(value["inputFields"], MAX_FIELDS) if kind == "INPUT_OBJECT" else ()
    if kind != "INPUT_OBJECT" and value["inputFields"] is not None:
        raise ValueError("Unexpected input fields")
    return TypeMetadata(expected, kind, tuple(fields), inputs)


def _validate(payload, parser, expected=None):
    result = None
    code = AdapterErrorCode.INVALID_RESPONSE
    try:
        result = parser(_decode(payload), expected)
    except _ProbeFailure as error:
        code = error.code
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        pass
    # Raise outside parsing exception context; never attach a provider body.
    payload = None
    expected = None
    if result is None:
        raise AdapterError(code)
    return result


def parse_query_root(payload):
    """Return a locally validated root name, not authenticated provider evidence."""
    return _validate(payload, _root)


def parse_named_type(payload, expected_type_name):
    """Validate exactly the requested type; do not walk or enable any capability."""
    return _validate(payload, _named, expected_type_name)
