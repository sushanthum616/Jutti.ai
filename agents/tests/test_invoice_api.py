import base64
import json
from datetime import date, datetime, timezone
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from agents.api import create_app
from agents.invoices.receipts import receipt_key
from agents.invoices.routes import APPLY_PATH, READ_PATH
from agents.schemas.invoice import InvoiceExtraction, InvoiceLine

TODAY = date(2026, 12, 2)
PNG = b"\x89PNG\r\n\x1a\n" + b"fake image body"
JPEG = b"\xff\xd8\xff\xe0" + b"fake image body"
PROPOSAL_ID = "7c1e2b0e-5d0a-4a43-9a51-3f1b8f0b9d1a"

INGREDIENTS = [
    {"id": 1, "name": "Basmati rice (dry)"},
    {"id": 2, "name": "Vegetable oil"},
    {"id": 3, "name": "Plain yoghurt"},
    {"id": 4, "name": "Sultanas"},
]


def ingredient_rows(restaurant_id: int = 2) -> list[dict]:
    return [
        {**row, "restaurant_id": restaurant_id, "unit": "grams", "unit_cost": "0.0000", "is_active": True}
        for row in INGREDIENTS
    ]


def line(description: str, quantity: str, unit: str, price: str) -> InvoiceLine:
    q, p = Decimal(quantity), Decimal(price)
    return InvoiceLine(description=description, quantity=q, unit=unit, unit_price=p, line_total=q * p)


READING = InvoiceExtraction(
    supplier="Delta Dry Goods Co.",
    invoice_number="DDG-26-0917",
    invoice_date="2026-11-24",
    lines=[
        line("Basmati Rice Extra Long Grain", "3", "bag 10 kg", "18.50"),
        line("Vegetable Oil", "2", "jug 20 L", "38.60"),
        line("Plain whole-milk yogurt, 32 oz", "10", "tub", "3.85"),
        line("Takeout container 16 oz", "2", "case", "32.50"),
    ],
    subtotal=Decimal("236.20"),
    tax=None,
    total=Decimal("236.20"),
)


class FakeStructured:
    def __init__(self, model, schema, include_raw):
        self.model, self.schema, self.include_raw = model, schema, include_raw

    def invoke(self, messages):
        self.model.calls.append(self.schema.__name__)
        if self.schema is InvoiceExtraction:
            if self.model.error:
                raise self.model.error
            if self.model.reading is None:
                return {"raw": None, "parsed": None, "parsing_error": ValueError("bad json")}
            return {"raw": None, "parsed": self.model.reading, "parsing_error": None}
        picks = [{"line": n, "ingredient": name} for n, name in self.model.suggestions.items()]
        return self.schema.model_validate({"picks": picks})


class FakeVisionModel:
    model = "fake-vision"

    def __init__(self, reading=READING, suggestions=None, error=None):
        self.reading, self.error = reading, error
        self.suggestions = suggestions if suggestions is not None else {3: "Plain yoghurt", 4: "none"}
        self.calls: list[str] = []

    def with_structured_output(self, schema, method=None, include_raw=False):
        return FakeStructured(self, schema, include_raw)


class FakeBackend:
    """Ingredients read + receipt writes, recording every receipt request.

    Receipts behave like the backend's: a repeated key with the same quantity
    returns the original receipt, and with another quantity is refused.
    """

    def __init__(self, receipt_status=201, receipt_body=None, ingredients=None, down=False, says_replayed=False):
        self.receipt_status, self.receipt_body = receipt_status, receipt_body
        self.says_replayed = says_replayed  # newer backends report "replayed" themselves
        self.ingredients = ingredients if ingredients is not None else ingredient_rows()
        self.down = down
        self.receipts: list[dict] = []
        self.stored: dict[str, dict] = {}

    def remember(self, key, quantity, created_at="2026-11-30T09:00:00Z"):
        """A receipt approved earlier (e.g. from a previous photo of the invoice)."""
        reason = "Invoice DDG-26-0917 from Delta Dry Goods Co. (read by the assistant, approved by the manager)"
        self.stored[str(key)] = {"quantity": quantity, "reason": reason, "created_at": created_at}

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("backend down", request=request)
        path = request.url.path
        if request.method == "GET" and path == "/api/v1/restaurants/2/ingredients":
            return httpx.Response(200, json=self.ingredients)
        if request.method == "POST" and path.endswith("/inventory/receipts"):
            body = json.loads(request.content)
            self.receipts.append({"path": path, **body})
            ingredient_id = int(path.split("/")[-3])
            if self.receipt_status in (200, 201) and self.receipt_body is None:
                earlier = self.stored.get(body["idempotency_key"])
                if earlier and earlier["quantity"] != body["quantity"]:
                    return httpx.Response(409, json={"detail": {"code": "idempotency_conflict"}})
                if earlier and earlier["reason"] != body["reason"]:
                    return httpx.Response(409, json={"detail": {"code": "idempotency_conflict"}})
                stored = earlier or {
                    "quantity": body["quantity"], "reason": body["reason"],
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                self.stored[body["idempotency_key"]] = stored
                receipt = {
                    "restaurant_id": 2, "ingredient_id": ingredient_id, "operation_id": 9, "movement_id": 9,
                    "quantity_received": body["quantity"], "unit": "grams", "created_at": stored["created_at"],
                }
                if self.says_replayed:
                    receipt["replayed"] = earlier is not None
                return httpx.Response(201, json=receipt)
            return httpx.Response(self.receipt_status, json=self.receipt_body or {})
        return httpx.Response(404, json={"detail": "Not Found"})


@pytest.fixture(autouse=True)
def restaurant_env(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_API_BASE_URL", "http://backend.test/api/v1")
    monkeypatch.setenv("RESTROPILOT_RESTAURANT_ID", "2")
    # The date check compares with the restaurant's today; pin it so READING stays recent.
    monkeypatch.setattr("agents.invoices.routes.restaurant_today", lambda: TODAY)


def client_for(model=None, backend=None, slots=2) -> tuple[TestClient, FakeVisionModel, FakeBackend]:
    model = model or FakeVisionModel()
    backend = backend or FakeBackend()
    http = httpx.Client(transport=httpx.MockTransport(backend.handler))
    app = create_app(graph=object(), vision_model=model, http_client=http, max_concurrent_queries=slots)
    return TestClient(app), model, backend


def read_body(data: bytes = PNG, media_type: str = "image/png") -> dict:
    return {"image": base64.b64encode(data).decode(), "media_type": media_type}


# --- read ---------------------------------------------------------------------


def test_read_returns_a_proposal_and_saves_nothing():
    client, model, backend = client_for()
    with client:
        response = client.post(READ_PATH, json=read_body())
    assert response.status_code == 200
    proposal = response.json()
    lines = {line["line"]: line for line in proposal["lines"]}
    assert lines[1]["status"] == "ready"
    assert (lines[1]["ingredient_name"], lines[1]["grams"], lines[1]["match"]) == ("Basmati rice (dry)", "30000", "matched")
    assert lines[1]["conversion"] == "3 × 10 kg = 30,000 g"
    assert (lines[2]["status"], lines[2]["grams"]) == ("needs_quantity", None)
    assert "Volume (20 L)" in lines[2]["conversion"]
    assert (lines[3]["match"], lines[3]["ingredient_name"], lines[3]["status"]) == ("suggested", "Plain yoghurt", "ready")
    assert lines[3]["grams"] == "9071.8474"  # 10 x 32 oz
    assert (lines[4]["match"], lines[4]["status"]) == ("none", "skip")
    assert proposal["invoice"]["total"] == "236.2"
    assert proposal["summary"] == (
        "Read 4 lines from Delta Dry Goods Co. invoice DDG-26-0917 ($236.20): "
        "2 ready, 1 needs a quantity, 1 not a stock item."
    )
    assert proposal["checks"] == []
    assert proposal["model"] == "fake-vision"
    assert backend.receipts == []
    # The model was asked only about the lines code couldn't match.
    assert model.calls == ["InvoiceExtraction", "Suggestions"]


def test_read_compares_prices_with_the_cost_on_file():
    rows = ingredient_rows()
    rows[0]["unit_cost"] = "0.0028"  # basmati $2.80/kg on file; the invoice is $1.85/kg
    rows[2]["unit_cost"] = "0.0042"  # yoghurt $4.20/kg; invoice $38.50 / 9.07 kg = $4.24/kg (+1%)
    client, _, _ = client_for(backend=FakeBackend(ingredients=rows))
    with client:
        proposal = client.post(READ_PATH, json=read_body()).json()
    lines = {line["line"]: line for line in proposal["lines"]}
    assert lines[1]["price"] == {
        "invoice_per_kg": "1.85", "on_file_per_kg": "2.80", "change_percent": "-33.9",
        "direction": "down", "alert": True,
        "text": "Price down 33.9%: $1.85/kg on this invoice vs $2.80/kg on file.",
    }
    assert (lines[3]["price"]["direction"], lines[3]["price"]["alert"]) == ("up", False)
    assert lines[2]["price"] is None  # litres: no weight, no comparison
    assert lines[4]["price"] is None  # not a stock item
    assert proposal["summary"].endswith("Prices: 1 down vs the cost on file.")


def test_read_without_costs_on_file_has_no_price_checks():
    client, _, _ = client_for()
    with client:
        proposal = client.post(READ_PATH, json=read_body()).json()
    assert all(line["price"] is None for line in proposal["lines"])
    assert "Prices:" not in proposal["summary"]


def test_read_flags_numbers_that_dont_add_up():
    wrong = READING.model_copy(update={"subtotal": Decimal("999.00")})
    client, _, _ = client_for(model=FakeVisionModel(reading=wrong))
    with client:
        proposal = client.post(READ_PATH, json=read_body()).json()
    assert proposal["checks"] and "subtotal says 999" in proposal["checks"][0]
    assert proposal["summary"].endswith("check the warnings.")


def test_read_flags_a_date_with_the_wrong_year():
    wrong = READING.model_copy(update={"invoice_date": "2025-11-24"})
    client, _, _ = client_for(model=FakeVisionModel(reading=wrong))
    with client:
        proposal = client.post(READ_PATH, json=read_body()).json()
    assert proposal["checks"] == ["invoice date 2025-11-24 is 373 days ago; check the year"]
    assert "Some of the reading looks wrong" in proposal["summary"]


def test_read_accepts_jpeg():
    client, _, _ = client_for()
    with client:
        assert client.post(READ_PATH, json=read_body(JPEG, "image/jpeg")).status_code == 200


@pytest.mark.parametrize(
    ("body", "status", "detail"),
    [
        ({"image": "not base64!!", "media_type": "image/png"}, 422, "valid base64"),
        (read_body(JPEG, "image/png"), 422, "isn't a PNG"),
        (read_body(PNG, "image/jpeg"), 422, "isn't a JPEG"),
        ({"image": "A" * 11_184_816, "media_type": "image/png"}, 413, "larger than 8 MB"),
    ],
)
def test_read_checks_the_image_before_the_model(body, status, detail):
    client, model, _ = client_for()
    with client:
        response = client.post(READ_PATH, json=body)
    assert response.status_code == status
    assert detail in response.json()["detail"]
    assert model.calls == []


@pytest.mark.parametrize("body", [{"image": "x"}, {**read_body(), "media_type": "image/gif"}, {**read_body(), "extra": 1}])
def test_read_rejects_malformed_requests(body):
    client, _, _ = client_for()
    with client:
        assert client.post(READ_PATH, json=body).status_code == 422


def test_unreadable_photo_is_a_422_with_advice():
    client, _, _ = client_for(model=FakeVisionModel(reading=None))
    with client:
        response = client.post(READ_PATH, json=read_body())
    assert response.status_code == 422
    assert "well-lit" in response.json()["detail"]


def test_model_failure_is_a_generic_503():
    client, _, _ = client_for(model=FakeVisionModel(error=httpx.ConnectError("secret host")))
    with client:
        response = client.post(READ_PATH, json=read_body())
    assert response.status_code == 503
    assert "secret" not in response.text


def test_backend_down_fails_before_the_model_runs():
    client, model, _ = client_for(backend=FakeBackend(down=True))
    with client:
        response = client.post(READ_PATH, json=read_body())
    assert response.status_code == 503
    assert "could not be reached" in response.json()["detail"]
    assert model.calls == []


def test_read_is_turned_away_when_busy():
    client, model, _ = client_for(slots=1)
    with client:
        client.app.state.query_slots.acquire()
        response = client.post(READ_PATH, json=read_body())
    assert response.status_code == 429
    assert model.calls == []


# --- apply --------------------------------------------------------------------


def apply_body(**changes) -> dict:
    body = {
        "proposal_id": PROPOSAL_ID,
        "supplier": "Delta Dry Goods Co.",
        "invoice_number": "DDG-26-0917",
        "lines": [{"line": 1, "ingredient_id": 1, "grams": "30000"}, {"line": 2, "ingredient_id": 2, "grams": "36800.5"}],
    }
    return body | changes


def test_apply_sends_one_receipt_per_approved_line():
    client, model, backend = client_for()
    with client:
        response = client.post(APPLY_PATH, json=apply_body())
    assert response.status_code == 200
    result = response.json()
    assert (result["recorded"], result["failed"]) == (2, 0)
    assert result["summary"] == "Added 2 of 2 lines to stock."
    first = backend.receipts[0]
    assert first["path"] == "/api/v1/restaurants/2/ingredients/1/inventory/receipts"
    assert (first["quantity"], first["unit"]) == ("30000.0000", "grams")
    assert first["reason"] == "Invoice DDG-26-0917 from Delta Dry Goods Co. (read by the assistant, approved by the manager)"
    assert backend.receipts[1]["quantity"] == "36800.5000"
    assert model.calls == []  # no model involved in writing


def test_approving_twice_sends_the_same_keys():
    client, _, backend = client_for()
    with client:
        client.post(APPLY_PATH, json=apply_body())
        client.post(APPLY_PATH, json=apply_body())
    keys = [receipt["idempotency_key"] for receipt in backend.receipts]
    assert keys[:2] == keys[2:]
    assert keys[0] == str(receipt_key("Delta Dry Goods Co.", "DDG-26-0917", 1, 1))


def test_a_new_photo_of_the_same_invoice_sends_the_same_keys():
    client, _, backend = client_for()
    other_reading = "0b6f1d0e-2b9c-4c1e-9f43-1d2a7e6b5c10"
    with client:
        client.post(APPLY_PATH, json=apply_body())
        client.post(APPLY_PATH, json=apply_body(proposal_id=other_reading, supplier="DELTA DRY GOODS  CO."))
    keys = [receipt["idempotency_key"] for receipt in backend.receipts]
    assert keys[:2] == keys[2:]


def test_the_key_depends_on_the_invoice_line_and_ingredient_not_the_grams():
    key = receipt_key("Delta", "DDG-1", 1, 1)
    assert key == receipt_key(" delta ", "ddg-1", 1, 1)
    assert len({key, receipt_key("Delta", "DDG-2", 1, 1), receipt_key("Delta", "DDG-1", 2, 1),
                receipt_key("Delta", "DDG-1", 1, 2), receipt_key("Echo", "DDG-1", 1, 1)}) == 5


def test_lines_approved_before_are_reported_as_already_added():
    backend = FakeBackend()
    backend.remember(receipt_key("Delta Dry Goods Co.", "DDG-26-0917", 1, 1), "30000.0000")
    client, _, _ = client_for(backend=backend)
    with client:
        result = client.post(APPLY_PATH, json=apply_body()).json()
    assert (result["recorded"], result["already_recorded"], result["failed"]) == (1, 1, 0)
    assert result["results"][0]["status"] == "already_recorded"
    assert result["results"][0]["detail"] == "Already added from this invoice earlier, so not added again."
    assert result["summary"] == (
        "Added 1 of 2 lines to stock. 1 was already added from this invoice earlier: Basmati rice (dry)."
    )


def test_a_repeat_with_different_grams_is_refused_not_added():
    backend = FakeBackend()
    backend.remember(receipt_key("Delta Dry Goods Co.", "DDG-26-0917", 1, 1), "25000.0000")
    client, _, _ = client_for(backend=backend)
    with client:
        result = client.post(APPLY_PATH, json=apply_body()).json()
    first = result["results"][0]
    assert first["status"] == "failed"
    assert first["detail"].startswith("This invoice line was already added to stock with a different quantity")
    assert result["recorded"] == 1


def test_the_backends_replayed_flag_wins_over_timestamps():
    backend = FakeBackend(says_replayed=True)
    client, _, _ = client_for(backend=backend)
    with client:
        first = client.post(APPLY_PATH, json=apply_body()).json()
        again = client.post(APPLY_PATH, json=apply_body()).json()  # within a second: timestamps can't tell
    assert (first["recorded"], first["already_recorded"]) == (2, 0)
    assert (again["recorded"], again["already_recorded"]) == (0, 2)


def test_a_replayed_false_receipt_is_new_even_with_an_old_timestamp():
    backend = FakeBackend(receipt_body={
        "ingredient_id": 1, "quantity_received": "30000.0000", "created_at": "2020-01-01T00:00:00Z", "replayed": False,
    })
    client, _, _ = client_for(backend=backend)
    with client:
        result = client.post(APPLY_PATH, json=apply_body(lines=[{"line": 1, "ingredient_id": 1, "grams": "30000"}])).json()
    assert result["results"][0]["status"] == "recorded"


def test_a_reread_with_different_casing_replays_instead_of_conflicting():
    backend = FakeBackend(says_replayed=True)
    client, _, _ = client_for(backend=backend)
    with client:
        client.post(APPLY_PATH, json=apply_body())
        again = client.post(
            APPLY_PATH, json=apply_body(supplier="DELTA DRY GOODS  CO.", invoice_number="ddg-26-0917")
        ).json()
    assert (again["already_recorded"], again["failed"]) == (2, 0)
    reasons = {receipt["reason"] for receipt in backend.receipts}
    assert reasons == {"Invoice DDG-26-0917 from Delta Dry Goods Co. (read by the assistant, approved by the manager)"}


def test_a_receipt_without_a_usable_timestamp_counts_as_new():
    backend = FakeBackend()
    backend.remember(receipt_key("Delta Dry Goods Co.", "DDG-26-0917", 1, 1), "30000.0000", created_at="not a date")
    client, _, _ = client_for(backend=backend)
    with client:
        result = client.post(APPLY_PATH, json=apply_body()).json()
    assert result["results"][0]["status"] == "recorded"


def test_a_refused_line_fails_with_a_plain_reason():
    backend = FakeBackend(receipt_status=409, receipt_body={"detail": {"code": "stock_not_initialized"}})
    client, _, _ = client_for(backend=backend)
    with client:
        result = client.post(APPLY_PATH, json=apply_body()).json()
    assert result["failed"] == 2
    assert result["results"][0]["detail"] == "Stock for this ingredient hasn't been opened, so a delivery can't be added."
    assert result["summary"] == "Added 0 of 2 lines to stock. 2 failed: Basmati rice (dry), Vegetable oil."


def test_a_receipt_answer_that_doesnt_match_is_not_counted_as_recorded():
    backend = FakeBackend(receipt_body={"ingredient_id": 1, "quantity_received": "1.0000"})
    client, _, _ = client_for(backend=backend)
    with client:
        result = client.post(APPLY_PATH, json=apply_body()).json()
    assert result["recorded"] == 0
    assert "didn't match" in result["results"][0]["detail"]


def test_ingredients_outside_the_restaurant_are_never_sent():
    client, _, backend = client_for()
    with client:
        result = client.post(APPLY_PATH, json=apply_body(lines=[{"line": 1, "ingredient_id": 99, "grams": "5"}])).json()
    assert result["results"][0]["detail"] == "This isn't one of the restaurant's ingredients."
    assert backend.receipts == []


def test_backend_unreachable_on_apply_is_a_503():
    client, _, _ = client_for(backend=FakeBackend(down=True))
    with client:
        response = client.post(APPLY_PATH, json=apply_body())
    assert response.status_code == 503


@pytest.mark.parametrize(
    "changes",
    [
        {"lines": [{"line": 1, "ingredient_id": 1, "grams": "0"}]},
        {"lines": [{"line": 1, "ingredient_id": 1, "grams": "1.00001"}]},
        {"lines": [{"line": 1, "ingredient_id": 1, "grams": "100000000"}]},
        {"lines": [{"line": 1, "ingredient_id": 1, "grams": "5"}, {"line": 1, "ingredient_id": 2, "grams": "5"}]},
        {"lines": []},
        {"proposal_id": "not-a-uuid"},
        {"restaurant_id": 1},
    ],
)
def test_apply_rejects_invalid_approvals(changes):
    client, _, backend = client_for()
    with client:
        assert client.post(APPLY_PATH, json=apply_body(**changes)).status_code == 422
    assert backend.receipts == []


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ({"detail": "Ingredient not found."}, "This ingredient wasn't found in the restaurant."),
        ({"detail": "Not Found"}, "The inventory service can't record deliveries (HTTP 404)."),
    ],
)
def test_only_the_backends_exact_404_means_the_ingredient(body, detail):
    client, _, _ = client_for(backend=FakeBackend(receipt_status=404, receipt_body=body))
    with client:
        result = client.post(APPLY_PATH, json=apply_body()).json()
    assert result["results"][0]["detail"] == detail
