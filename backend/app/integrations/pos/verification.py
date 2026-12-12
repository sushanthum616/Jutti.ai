"""Atomic in-memory preview verification, never business persistence or sync.

Checkpoints are private trusted Python snapshots, not browser input, durable jobs,
or evidence of database locking. No provider DTO, credential or raw body is stored.
"""
from dataclasses import dataclass, field
from typing import Any

from app.contracts.pos import (
    ImportDecision, ObjectKind, PosFact, assess_revision, content_fingerprint,
    delivery_key, object_key, parse_pos_record, revision_key, validate_order_bundle,
)
from app.integrations.pos.boundary import (
    AdapterError, AdapterErrorCode, AdapterPage, PrivateCursor, ReadOperation,
    ReadQuery, checked_cursor, checked_page, checked_query, digest,
)

MAX_OBJECTS = 10000
MAX_PAGES = 1000
MAX_EVENTS = 1000
MAX_HISTORY = 30000
_SEAL = object()


@dataclass(frozen=True)
class PreviewReceipt:
    page_number: int
    accepted: int = 0
    replays: int = 0
    revised: int = 0
    advanced: int = 0
    stale: int = 0
    removed_lines: int = 0
    current_objects: int = 0
    complete: bool = False
    page_replay: bool = False


@dataclass(frozen=True, repr=False)
class VerificationCheckpoint:
    """Same-process restart evidence. All contents excluded from default repr."""
    query_key: str
    source_snapshot_key: str | None
    latest: tuple[PosFact, ...] = field(repr=False)
    current_keys: tuple[str, ...] = field(repr=False)
    snapshots: tuple[tuple[str, str], ...] = field(repr=False)
    pages: tuple[tuple[int, str], ...] = field(repr=False)
    inputs: tuple[tuple[int, str | None], ...] = field(repr=False)
    deliveries: tuple[tuple[str, str], ...] = field(repr=False)
    seen_tokens: tuple[str, ...] = field(repr=False)
    history: tuple[str, ...] = field(repr=False)
    expected_cursor: PrivateCursor | None = field(repr=False)
    next_page: int
    complete: bool
    integrity: str = field(repr=False)
    _seal: Any = field(repr=False, compare=False)

    def __repr__(self):
        return "VerificationCheckpoint(private in-memory snapshot)"


def _token(cursor):
    return None if cursor is None else digest(cursor.value.get_secret_value())


def _records_digest(records):
    return digest(sorted((object_key(r.identity), revision_key(r)) for r in records))


def _page_key(page):
    return digest({
        "query": page.query.key, "snapshot": page.source_snapshot_key, "page": page.page_number,
        "records": _records_digest(page.records),
        "orders": sorted(page.complete_order_ids), "evidence": page.evidence,
        "next": None if page.next_cursor is None else {
            "query": page.next_cursor.query_key, "page": page.next_cursor.page_number,
            "token_digest": _token(page.next_cursor)},
    })


def _delivery_digest(page):
    return digest({"records": _records_digest(page.records), "orders": sorted(page.complete_order_ids)})


def _order_groups(records):
    orders = {}; lines = {}
    for record in records:
        if record.identity.object_kind == ObjectKind.ORDER:
            orders[record.identity.external_object_id] = record
        elif record.identity.object_kind == ObjectKind.ORDER_LINE:
            lines.setdefault(record.order_id, []).append(record)
    return orders, lines


def _snapshot_digest(order, lines):
    return _records_digest((order, *lines))


def _check_line_clock(order, lines):
    # Never invent a child timestamp from the parent. A claimed complete snapshot
    # cannot contain a child update later than the parent snapshot's source time.
    if any(line.revision.source_updated_at > order.revision.source_updated_at for line in lines):
        raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)


def _checkpoint_payload(checkpoint):
    return {
        "query": checkpoint.query_key, "snapshot": checkpoint.source_snapshot_key,
        "latest": _records_digest(checkpoint.latest),
        "current": checkpoint.current_keys, "snapshots": checkpoint.snapshots,
        "pages": checkpoint.pages, "inputs": checkpoint.inputs,
        "deliveries": checkpoint.deliveries, "tokens": checkpoint.seen_tokens,
        "history": checkpoint.history, "next_page": checkpoint.next_page,
        "complete": checkpoint.complete,
        "cursor": None if checkpoint.expected_cursor is None else {
            "query": checkpoint.expected_cursor.query_key,
            "page": checkpoint.expected_cursor.page_number,
            "token_digest": _token(checkpoint.expected_cursor)},
    }


class PreviewVerificationSession:
    """Bounded current normalized preview plus private replay evidence.

    accept() stages every change and commits local state only after the whole page
    passes. Counts describe preview facts, not created orders, revenue or stock.
    """
    def __init__(self, query: ReadQuery):
        self._query = checked_query(query)
        self._source_snapshot_key = None
        self._latest = {}
        self._current = set()
        self._snapshots = {}
        self._pages = {}
        self._inputs = {}
        self._deliveries = {}
        self._seen_tokens = set()
        self._history = []
        self._expected_cursor = None
        self._next_page = 1
        self._complete = False

    @property
    def query(self):
        return self._query

    @property
    def next_cursor(self):
        return self._expected_cursor

    @property
    def complete(self):
        return self._complete

    @property
    def current_records(self):
        return tuple(self._latest[key] for key in sorted(self._current))

    @property
    def history_count(self):
        return len(self._history)

    def checkpoint(self):
        values = dict(
            query_key=self.query.key, source_snapshot_key=self._source_snapshot_key,
            latest=tuple(self._latest[key] for key in sorted(self._latest)),
            current_keys=tuple(sorted(self._current)), snapshots=tuple(sorted(self._snapshots.items())),
            pages=tuple(sorted(self._pages.items())), inputs=tuple(sorted(self._inputs.items())),
            deliveries=tuple(sorted(self._deliveries.items())), seen_tokens=tuple(sorted(self._seen_tokens)),
            history=tuple(self._history), expected_cursor=self._expected_cursor,
            next_page=self._next_page, complete=self._complete, integrity="", _seal=_SEAL)
        candidate = VerificationCheckpoint(**values)
        values["integrity"] = digest(_checkpoint_payload(candidate))
        return VerificationCheckpoint(**values)

    @classmethod
    def from_checkpoint(cls, query, checkpoint):
        result = None; code = None
        try:
            query = checked_query(query)
            if type(checkpoint) is not VerificationCheckpoint or checkpoint._seal is not _SEAL:
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            if (checkpoint.query_key != query.key or len(checkpoint.latest) > MAX_OBJECTS
                    or len(checkpoint.history) > MAX_HISTORY or len(checkpoint.pages) > MAX_PAGES
                    or len(checkpoint.deliveries) > MAX_EVENTS or len(checkpoint.seen_tokens) > MAX_PAGES):
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            if checkpoint.integrity != digest(_checkpoint_payload(checkpoint)):
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            latest = {}
            for raw in checkpoint.latest:
                record = parse_pos_record(raw.identity.object_kind, raw, features=query.features)
                key = object_key(record.identity)
                if key in latest:
                    raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
                actual = {k: getattr(record.identity, k) for k in type(query.scope).model_fields}
                if actual != query.scope.model_dump() or not query.window_start <= record.revision.source_updated_at < query.window_end:
                    raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
                latest[key] = record
            current = set(checkpoint.current_keys)
            if len(current) != len(checkpoint.current_keys) or not current <= set(latest):
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            pages = dict(checkpoint.pages); inputs = dict(checkpoint.inputs)
            snapshot = checkpoint.source_snapshot_key
            if (pages and (type(snapshot) is not str or len(snapshot) != 64
                           or any(c not in '0123456789abcdef' for c in snapshot))
                    or not pages and snapshot is not None):
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            if (len(pages) != len(checkpoint.pages) or set(pages) != set(range(1, len(pages)+1))
                    or set(inputs) != set(pages) or checkpoint.next_page != len(pages)+1
                    or type(checkpoint.complete) is not bool):
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            cursor = checked_cursor(checkpoint.expected_cursor, query)
            if (checkpoint.complete and cursor is not None or not checkpoint.complete and pages and cursor is None
                    or cursor is not None and (cursor.page_number != checkpoint.next_page or _token(cursor) not in checkpoint.seen_tokens)):
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            records = tuple(latest[k] for k in current)
            orders, lines = _order_groups(records)
            snapshots = dict(checkpoint.snapshots)
            if query.operation == ReadOperation.ORDERS:
                if not set(lines) <= set(orders):
                    raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
                expected = {}
                for order_id, order in orders.items():
                    children = tuple(lines.get(order_id, ()))
                    validate_order_bundle(order, children)
                    _check_line_clock(order, children)
                    expected[object_key(order.identity)] = _snapshot_digest(order, children)
                if expected != snapshots:
                    raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            elif snapshots:
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            result = cls(query)
            result._source_snapshot_key = snapshot
            result._latest = latest; result._current = current; result._snapshots = snapshots
            result._pages = pages; result._inputs = inputs
            result._deliveries = dict(checkpoint.deliveries); result._seen_tokens = set(checkpoint.seen_tokens)
            result._history = list(checkpoint.history); result._expected_cursor = cursor
            result._next_page = checkpoint.next_page; result._complete = checkpoint.complete
        except AdapterError as exc:
            code = exc.code
        except (ValueError, TypeError, AttributeError, OverflowError, KeyError):
            code = AdapterErrorCode.CURSOR_REJECTED
        if code is not None:
            raise AdapterError(code)
        return result

    def accept(self, page: AdapterPage, supplied_cursor: PrivateCursor | None = None):
        receipt = None; code = None
        try:
            page = checked_page(page)
            supplied = checked_cursor(supplied_cursor, self.query)
            if page.query.key != self.query.key:
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            if self._source_snapshot_key is not None and page.source_snapshot_key != self._source_snapshot_key:
                raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)
            if supplied is not None and supplied.page_number != page.page_number:
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            page_key = _page_key(page)
            event_key = None if page.delivery_event_id is None else delivery_key(self.query.scope, page.delivery_event_id)
            event_digest = _delivery_digest(page)
            deliveries = dict(self._deliveries)
            if event_key is not None:
                prior = deliveries.get(event_key)
                if prior is not None and prior != event_digest:
                    raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)
                deliveries[event_key] = event_digest
            if len(deliveries) > MAX_EVENTS:
                raise AdapterError(AdapterErrorCode.CAPACITY_EXCEEDED)
            if page.page_number in self._pages:
                if self._pages[page.page_number] != page_key or self._inputs[page.page_number] != _token(supplied):
                    raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)
                self._deliveries = deliveries
                return PreviewReceipt(page_number=page.page_number, replays=len(page.records),
                    current_objects=len(self._current), complete=self._complete, page_replay=True)
            if (self._complete or page.page_number != self._next_page
                    or _token(supplied) != _token(self._expected_cursor)):
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            next_token = _token(page.next_cursor)
            if next_token is not None and (next_token in self._seen_tokens or next_token == _token(supplied)):
                raise AdapterError(AdapterErrorCode.CURSOR_REJECTED)
            latest = dict(self._latest); current = set(self._current)
            snapshots = dict(self._snapshots); history = list(self._history)
            counts = dict(accepted=0, replays=0, revised=0, advanced=0, stale=0, removed_lines=0)
            orders, lines = _order_groups(page.records)
            processed = set()

            def assess(record):
                key = object_key(record.identity)
                try:
                    decision = assess_revision(record, latest.get(key))
                except (ValueError, TypeError, AttributeError):
                    raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT) from None
                return key, decision

            def apply(record, key, decision):
                if decision == ImportDecision.STALE:
                    counts['stale'] += 1; return
                if decision == ImportDecision.EXACT_REPLAY:
                    counts['replays'] += 1
                else:
                    counter = {ImportDecision.FIRST_IMPORT:'accepted', ImportDecision.REVISED:'revised',
                               ImportDecision.ADVANCED_NO_EFFECT:'advanced'}[decision]
                    counts[counter] += 1
                    latest[key] = record; history.append(revision_key(record))
                current.add(key)

            if self.query.operation == ReadOperation.ORDERS:
                for order_id, order in orders.items():
                    children = tuple(lines.get(order_id, ()))
                    _check_line_clock(order, children)
                    key, decision = assess(order)
                    group = (order, *children)
                    processed.update(object_key(r.identity) for r in group)
                    if decision == ImportDecision.STALE:
                        # A stale parent cannot introduce a newer child or restore removed lines.
                        for child in children:
                            old = latest.get(object_key(child.identity))
                            if old is not None and assess_revision(child, old) not in {ImportDecision.STALE, ImportDecision.EXACT_REPLAY}:
                                raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)
                        counts['stale'] += len(group); continue
                    snapshot = _snapshot_digest(order, children)
                    if decision == ImportDecision.EXACT_REPLAY and snapshots.get(key) != snapshot:
                        raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)
                    decisions = [(order, key, decision)]
                    for child in children:
                        child_key, child_decision = assess(child)
                        if child_decision == ImportDecision.STALE:
                            raise AdapterError(AdapterErrorCode.SOURCE_CONFLICT)
                        decisions.append((child, child_key, child_decision))
                    old_lines = {k for k in current if latest[k].identity.object_kind == ObjectKind.ORDER_LINE and latest[k].order_id == order_id}
                    new_lines = {object_key(r.identity) for r in children}
                    removed = old_lines-new_lines
                    current.difference_update(removed); counts['removed_lines'] += len(removed)
                    for item, item_key, item_decision in decisions:
                        apply(item, item_key, item_decision)
                    snapshots[key] = snapshot
            for record in page.records:
                key = object_key(record.identity)
                if key not in processed:
                    item_key, decision = assess(record)
                    apply(record, item_key, decision)
            if len(latest) > MAX_OBJECTS or len(history) > MAX_HISTORY or len(self._pages) >= MAX_PAGES:
                raise AdapterError(AdapterErrorCode.CAPACITY_EXCEEDED)
            pages = dict(self._pages); pages[page.page_number] = page_key
            inputs = dict(self._inputs); inputs[page.page_number] = _token(supplied)
            seen_tokens = set(self._seen_tokens)
            if next_token is not None:seen_tokens.add(next_token)
            complete = page.next_cursor is None
            receipt = PreviewReceipt(page_number=page.page_number, **counts,
                                     current_objects=len(current), complete=complete)
            # One local commit point: validation above has not touched accepted state.
            self._source_snapshot_key=page.source_snapshot_key
            self._latest=latest; self._current=current; self._snapshots=snapshots
            self._history=history; self._pages=pages; self._inputs=inputs
            self._deliveries=deliveries; self._seen_tokens=seen_tokens
            self._expected_cursor=page.next_cursor; self._next_page=page.page_number+1; self._complete=complete
        except AdapterError as exc:
            code = exc.code
        except (ValueError,TypeError,AttributeError,OverflowError,KeyError):
            code = AdapterErrorCode.SOURCE_CONFLICT
        if code is not None:
            raise AdapterError(code)
        return receipt
