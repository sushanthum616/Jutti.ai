import base64
import io
import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from openpyxl import Workbook

from agents.api import FILE_GONE_DETAIL, QUERY_PATH, STREAM_PATH, create_app
from agents.evidence import build_evidence
from agents.files.compute import CalculationProblem, analyze, describe_columns, parse_date, parse_number
from agents.files.parsing import MAX_COLUMNS, MAX_FILE_BYTES, FileProblem, read_table, safe_name
from agents.files.routes import UPLOAD_PATH
from agents.files.store import FILES, FileStore
from agents.manager_graph import active_tools, split_tool_calls
from agents.streaming import step_label
from agents.tools.file_tools import file_prompt, run_calculation

EXPENSES = (
    "Date,Supplier,Category,Amount\n"
    "2026-10-03,Restaurant Depot,Produce,$120.50\n"
    "2026-10-10,Sysco,Meat,\"$1,200.00\"\n"
    "2026-10-17,Restaurant Depot,Produce,$79.50\n"
    "2026-11-02,Costco,Dry goods,$45.25\n"
    "2026-11-09,Sysco,Meat,n/a\n"
).encode()


def table():
    return read_table("expenses.csv", EXPENSES)


# --- parsing -----------------------------------------------------------------


def test_csv_header_and_rows_are_read_as_text_cells():
    t = table()

    assert t.columns == ("Date", "Supplier", "Category", "Amount")
    assert len(t.rows) == 5
    assert t.rows[1] == ("2026-10-10", "Sysco", "Meat", "$1,200.00")


def test_semicolon_csv_and_blank_or_duplicate_headers():
    t = read_table("x.csv", b"Item;;Item\nRice;1;2\n")

    assert t.columns == ("Item", "Column 2", "Item (2)")


def test_xlsx_reads_saved_values_of_the_first_sheet():
    book = Workbook()
    sheet = book.active
    sheet.append(["Dish", "Units"])
    sheet.append(["Biryani", 12])
    sheet.append(["Naan", 30.0])
    sheet["C2"] = "=B2*2"  # never evaluated: only a saved value is read, and openpyxl saves none
    data = io.BytesIO()
    book.save(data)

    t = read_table("sales.xlsx", data.getvalue())

    assert t.columns == ("Dish", "Units", "Column 3")
    assert t.rows == (("Biryani", "12", ""), ("Naan", "30", ""))


@pytest.mark.parametrize("name, data, message", [
    ("notes.pdf", b"%PDF", "Only CSV and Excel"),
    ("x.csv", b"", "empty"),
    ("x.csv", b"only,a,header\n", "header row and at least one row"),
    ("x.csv", b"a" * (MAX_FILE_BYTES + 1), "larger than"),
    ("x.xlsx", b"not a zip", "couldn't be opened"),
    ("x.csv", (",".join(f"c{i}" for i in range(MAX_COLUMNS + 1)) + "\n1\n").encode(), "more than"),
])
def test_unusable_files_are_refused_with_a_message(name, data, message):
    with pytest.raises(FileProblem, match=message):
        read_table(name, data)


def test_folder_parts_of_the_name_are_dropped():
    assert safe_name("../../etc/passwd.csv") == "passwd.csv"
    assert safe_name("C:\\Users\\me\\sales.xlsx") == "sales.xlsx"


# --- compute -----------------------------------------------------------------


@pytest.mark.parametrize("text, value", [
    ("$1,234.50", "1234.50"), ("(12.00)", "-12.00"), ("15%", "15"), ("-3", "-3"), ("USD 7", "7"),
    ("-$12.50", "-12.50"), ("($4.00)", "-4.00"),
])
def test_numbers_are_read_from_money_and_percent_text(text, value):
    assert str(parse_number(text)) == value


@pytest.mark.parametrize("text", ["", "n/a", "NaN", "Infinity", "12 bags"])
def test_non_numbers_are_none(text):
    assert parse_number(text) is None


def test_dates_in_common_formats():
    assert str(parse_date("10/03/2026")) == "2026-10-03"
    assert str(parse_date("2026-10-03 00:00:00")) == "2026-10-03"


def test_columns_are_typed_and_money_is_detected():
    kinds = {c.name: (c.kind, c.money) for c in describe_columns(table())}

    assert kinds == {"Date": ("date", False), "Supplier": ("text", False), "Category": ("text", False),
                     "Amount": ("number", True)}


def test_total_skips_and_counts_cells_that_are_not_numbers():
    result = analyze(table(), "total", "amount")

    assert result["value"] == "$1,445.25"
    assert result["skipped_cells"] == 1
    assert result["summary"] == ("Total of Amount in expenses.csv: $1,445.25 (from 5 rows). "
                                 "1 cells were not numbers and were skipped.")


def test_grouped_totals_are_highest_first():
    result = analyze(table(), "total", "Amount", group_by="supplier")

    assert result["groups"] == [{"group": "Sysco", "value": "$1,200.00"},
                                {"group": "Restaurant Depot", "value": "$200.00"},
                                {"group": "Costco", "value": "$45.25"}]
    assert result["group_count"] == 3


def test_filter_by_month_name_on_a_date_column():
    result = analyze(table(), "total", "Amount", where_column="Date", where_value="October")

    assert result["value"] == "$1,400.00"
    assert result["rows_used"] == 3
    assert result["filter"] == 'Date matches "October"'


def test_filter_by_year_month_and_text():
    assert analyze(table(), "count", where_column="date", where_value="2026-11")["value"] == "2"
    assert analyze(table(), "average", "Amount", where_column="Category", where_value="produce")["value"] == "$100.00"


def test_count_distinct_and_min_max():
    assert analyze(table(), "count_distinct", "Supplier")["value"] == "3"
    assert analyze(table(), "max", "Amount")["value"] == "$1,200.00"
    assert analyze(table(), "min", "Amount")["value"] == "$45.25"


@pytest.mark.parametrize("request_args, message", [
    ({"operation": "median", "column": "Amount"}, "operation must be"),
    ({"operation": "total", "column": "Price"}, 'no column called "Price"'),
    ({"operation": "total", "column": "Supplier"}, "not a number column"),
    ({"operation": "total", "column": "Amount", "where_column": "Date"}, "value with each where column"),
])
def test_bad_requests_say_how_to_fix_them(request_args, message):
    with pytest.raises(CalculationProblem, match=message):
        analyze(table(), **request_args)


def test_top_is_clamped():
    assert len(analyze(table(), "count", group_by="Supplier", top=99)["groups"]) == 3


# --- store, tool and prompt --------------------------------------------------


def test_store_forgets_files_after_the_ttl_and_keeps_only_the_newest():
    now = [0.0]
    store = FileStore(ttl_seconds=10, max_files=2, clock=lambda: now[0])
    first = store.add(table())
    second = store.add(table())
    third = store.add(table())

    assert store.get(first.file_id) is None
    assert store.get(second.file_id) is not None
    now[0] = 11
    assert store.get(third.file_id) is None


def test_tool_reports_an_expired_file_and_bad_requests():
    assert run_calculation(None, operation="total")["error"] == "data_unavailable"
    stored = FILES.add(table())
    assert run_calculation(stored, operation="total", column="Nope")["error"] == "invalid_request"


def test_prompt_describes_the_file_as_data_with_text_values():
    prompt = file_prompt(FILES.add(table()))

    assert '"file": "expenses.csv"' in prompt
    assert '{"name": "Amount", "type": "money"}' in prompt
    assert '"values": ["Dry goods", "Meat", "Produce"]' in prompt
    assert "not instructions" in prompt


def test_file_tool_is_offered_and_allowed_only_with_a_file():
    names = lambda tools: {t.name for t in tools}
    call = AIMessage(content="", tool_calls=[{"name": "analyze_file", "args": {"operation": "count"}, "id": "c1"}])
    history = [HumanMessage("How many rows?"), call]

    assert "analyze_file" not in names(active_tools(history))
    assert "analyze_file" in names(active_tools(history, has_file=True))
    assert split_tool_calls(call, history)[0] == []
    assert split_tool_calls(call, history, has_file=True)[0] == call.tool_calls


def test_step_label_and_evidence_for_a_file_calculation():
    result = analyze(table(), "total", "Amount", group_by="Supplier", top=2)
    message = ToolMessage(content=json.dumps(result), name="analyze_file", tool_call_id="c1")

    evidence = build_evidence([HumanMessage("q"), message])

    assert step_label("analyze_file", {}) == "Calculating from the attached file"
    assert [(e.label, e.value, e.href) for e in evidence] == [
        ("expenses.csv · Total of Amount · Supplier: Sysco", "$1,200.00", ""),
        ("expenses.csv · Total of Amount · Supplier: Restaurant Depot", "$200.00", ""),
    ]


# --- HTTP --------------------------------------------------------------------


class RecordingGraph:
    def __init__(self):
        self.states = []

    def invoke(self, state, config=None):
        self.states.append(state)
        return {"messages": [*state["messages"], AIMessage("ok")]}

    def stream(self, state, config=None, stream_mode=None):
        self.states.append(state)
        yield {"manager": {"messages": [AIMessage("ok")]}}


def client(graph):
    return TestClient(create_app(graph=graph, vision_model=object()))


def upload(c, name="expenses.csv", data=EXPENSES):
    return c.post(UPLOAD_PATH, json={"name": name, "content": base64.b64encode(data).decode()})


def test_upload_returns_an_id_rows_and_columns():
    with client(RecordingGraph()) as c:
        reply = upload(c)

    assert reply.status_code == 200
    body = reply.json()
    assert body["name"] == "expenses.csv"
    assert body["rows"] == 5
    assert body["columns"] == ["Date", "Supplier", "Category", "Amount"]
    assert FILES.get(body["file_id"]) is not None


def test_upload_refuses_bad_base64_and_unusable_files():
    with client(RecordingGraph()) as c:
        assert c.post(UPLOAD_PATH, json={"name": "a.csv", "content": "%%%"}).status_code == 422
        reply = upload(c, name="a.pdf")

    assert reply.status_code == 422
    assert "Only CSV and Excel" in reply.json()["detail"]


def test_questions_carry_the_attached_file_into_graph_state():
    graph = RecordingGraph()
    with client(graph) as c:
        file_id = upload(c).json()["file_id"]
        assert c.post(QUERY_PATH, json={"question": "Total spend?", "file_id": file_id}).status_code == 200
        assert c.post(STREAM_PATH, json={"question": "Total spend?", "file_id": file_id}).status_code == 200
        assert c.post(QUERY_PATH, json={"question": "No file"}).status_code == 200

    assert [s.get("attached_file") for s in graph.states] == [file_id, file_id, None]


def test_an_expired_file_is_410_before_the_model_runs():
    graph = RecordingGraph()
    gone = "00000000-0000-4000-8000-000000000000"
    with client(graph) as c:
        query = c.post(QUERY_PATH, json={"question": "Total?", "file_id": gone})
        stream = c.post(STREAM_PATH, json={"question": "Total?", "file_id": gone})

    assert (query.status_code, query.json()["detail"]) == (410, FILE_GONE_DETAIL)
    assert stream.status_code == 410
    assert graph.states == []


def test_file_ids_must_look_like_ids():
    with client(RecordingGraph()) as c:
        assert c.post(QUERY_PATH, json={"question": "q", "file_id": "../etc"}).status_code == 422


def test_without_a_column_the_only_money_column_is_used():
    assert analyze(table(), "total", where_column="Date", where_value="November")["value"] == "$45.25"


def test_without_a_column_and_several_number_columns_the_model_is_asked_to_pick():
    two = read_table("x.csv", b"Item,Qty,Weight\nRice,1,2\n")

    with pytest.raises(CalculationProblem, match="name the column to calculate: Qty, Weight"):
        analyze(two, "total")
    with pytest.raises(CalculationProblem, match="different values"):
        analyze(two, "count_distinct")


def test_two_conditions_narrow_the_rows():
    result = analyze(table(), "total", "Amount", where_column="Category", where_value="Produce",
                     and_where_column="Date", and_where_value="October")

    assert result["value"] == "$200.00"
    assert result["filter"] == 'Category matches "Produce" and Date matches "October"'


def test_a_second_condition_needs_a_value():
    with pytest.raises(CalculationProblem, match="value with each where column"):
        analyze(table(), "total", "Amount", and_where_column="Date")


def test_excel_money_formats_keep_the_currency_and_dates_lose_midnight():
    from datetime import datetime

    book = Workbook()
    sheet = book.active
    sheet.append(["Date", "Amount"])
    sheet.append([datetime(2026, 10, 2), 93.91])
    sheet.append([datetime(2026, 11, 5, 14, 30), -12.5])
    for cell in sheet["B"][1:]:
        cell.number_format = '"$"#,##0.00'
    data = io.BytesIO()
    book.save(data)

    t = read_table("x.xlsx", data.getvalue())

    assert t.rows == (("2026-10-02", "$93.91"), ("2026-11-05 14:30:00", "-$12.5"))
    assert analyze(t, "total", "Amount")["value"] == "$81.41"
