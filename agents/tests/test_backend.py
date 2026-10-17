import httpx
import pytest

from agents.tools.backend import BackendFailure, get_json

INGREDIENT_404 = {"Ingredient not found.": "that ingredient was not found for this restaurant"}


def respond(status: int, **kwargs) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(status, **kwargs)))


def failure_detail(client: httpx.Client, **kwargs) -> str:
    with pytest.raises(BackendFailure) as failure:
        get_json("/x", data_name="Waste data", service="inventory service", client=client, **kwargs)
    assert failure.value.result["error"] == "data_unavailable"
    return failure.value.result["detail"]


def test_404_without_a_mapping_keeps_the_restaurant_explanation():
    detail = failure_detail(respond(404, json={"detail": "Restaurant not found."}))

    assert detail == "Waste data is unavailable: the restaurant was not found."


def test_mapped_404_detail_gets_its_own_explanation():
    detail = failure_detail(respond(404, json={"detail": "Ingredient not found."}), not_found=INGREDIENT_404)

    assert detail == "Waste data is unavailable: that ingredient was not found for this restaurant."


@pytest.mark.parametrize(
    "kwargs",
    [
        {"json": {"detail": "Not Found"}},  # wrong route or proxy
        {"json": {"detail": "ingredient not found"}},  # only the exact backend text counts
        {"json": ["Ingredient not found."]},
        {"text": "<html>not found</html>"},
    ],
)
def test_unmapped_404_is_generic_and_claims_nothing(kwargs):
    detail = failure_detail(respond(404, **kwargs), not_found=INGREDIENT_404)

    assert detail == "Waste data is unavailable: the inventory service returned HTTP 404."
