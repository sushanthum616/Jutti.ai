import json

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.tools.web_safety import (
    MAX_PAGES_PER_QUESTION,
    MAX_SEARCHES_PER_QUESTION,
    normalize_url,
    page_limit_problem,
    search_limit_problem,
)
from agents.tools.web_tools import (
    API_KEY_SETTING,
    COUNTRY_SETTING,
    DEFAULT_COUNTRY,
    MAX_PAGE_CHARS,
    MAX_QUERY_CHARS,
    MAX_SNIPPET_CHARS,
    SEARCH_RESULTS,
    UNTRUSTED_NOTICE,
    fetch_page,
    read_page,
    search_web,
    web_search,
)

KEY = "tvly-test-key"
SEARCH_BODY = {
    "query": "wholesale basmati rice",
    "answer": None,
    "images": [],
    "response_time": 0.8,
    "results": [
        {"title": "Restaurant Depot - Rice", "url": "https://www.restaurantdepot.com/rice",
         "content": "Basmati rice 20 lb bags for restaurants.", "score": 0.91},
        {"title": "Webstaurant Basmati", "url": "https://www.webstaurantstore.com/basmati",
         "content": "x" * 2000, "score": 0.8},
    ],
}
EXTRACT_BODY = {
    "results": [{"url": "https://www.restaurantdepot.com/rice", "raw_content": "# Rice\n\nBasmati 20 lb $31.99"}],
    "failed_results": [],
    "response_time": 0.5,
}


def client_returning(status: int, body, seen: list | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


# --- web_search -------------------------------------------------------------


def test_search_returns_titles_urls_and_short_snippets_labelled_untrusted():
    result = search_web("wholesale basmati rice", client=client_returning(200, SEARCH_BODY), api_key=KEY)

    assert result["trust"] == "untrusted_web_content"
    assert result["notice"] == UNTRUSTED_NOTICE
    assert result["query"] == "wholesale basmati rice price"
    assert [r["url"] for r in result["results"]] == [
        "https://www.restaurantdepot.com/rice",
        "https://www.webstaurantstore.com/basmati",
    ]
    assert result["results"][0]["title"] == "Restaurant Depot - Rice"
    assert all(len(r["snippet"]) <= MAX_SNIPPET_CHARS for r in result["results"])


def test_search_sends_the_key_as_a_bearer_header_and_a_basic_request(monkeypatch):
    monkeypatch.delenv(COUNTRY_SETTING, raising=False)
    seen: list[httpx.Request] = []

    search_web("rice", client=client_returning(200, SEARCH_BODY, seen), api_key=KEY)

    request = seen[0]
    body = json.loads(request.content)
    assert request.url == "https://api.tavily.com/search"
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    assert body == {"query": "rice price", "search_depth": "basic", "max_results": SEARCH_RESULTS,
                    "include_answer": False, "include_raw_content": False, "include_images": True,
                    "include_image_descriptions": True, "country": DEFAULT_COUNTRY}


def test_search_country_can_be_changed_or_turned_off(monkeypatch):
    seen: list[httpx.Request] = []
    monkeypatch.setenv(COUNTRY_SETTING, "United Kingdom")
    search_web("rice", client=client_returning(200, SEARCH_BODY, seen), api_key=KEY)
    monkeypatch.setenv(COUNTRY_SETTING, "")
    search_web("rice", client=client_returning(200, SEARCH_BODY, seen), api_key=KEY)

    assert json.loads(seen[0].content)["country"] == "united kingdom"
    assert "country" not in json.loads(seen[1].content)


def test_search_drops_results_with_unsafe_urls():
    body = {**SEARCH_BODY, "results": [*SEARCH_BODY["results"],
                                       {"title": "x", "url": "http://127.0.0.1/admin", "content": "c", "score": 0.1}]}

    result = search_web("rice", client=client_returning(200, body), api_key=KEY)

    assert "http://127.0.0.1/admin" not in [r["url"] for r in result["results"]]


def test_one_bad_result_is_dropped_not_the_whole_reply():
    body = {**SEARCH_BODY, "results": [{"title": None, "url": "https://ok.com/a", "content": None, "score": 0.5},
                                       {"title": "no url", "content": "c"},
                                       "not an object"]}

    result = search_web("rice", client=client_returning(200, body), api_key=KEY)

    assert result["results"] == [{"title": "", "url": "https://ok.com/a", "snippet": ""}]


def test_search_with_no_results_says_so():
    result = search_web("zzzz", client=client_returning(200, {**SEARCH_BODY, "results": []}), api_key=KEY)

    assert result["results"] == []
    assert "No web results" in result["summary"]


@pytest.mark.parametrize("query", ["", "   ", "x" * (MAX_QUERY_CHARS + 1)])
def test_search_rejects_empty_or_overlong_queries_without_calling_tavily(query):
    seen: list = []

    result = search_web(query, client=client_returning(200, SEARCH_BODY, seen), api_key=KEY)

    assert result["error"] == "invalid_request"
    assert seen == []


def test_missing_api_key_is_reported_as_unavailable(monkeypatch):
    monkeypatch.delenv(API_KEY_SETTING, raising=False)

    result = search_web("rice", client=client_returning(200, SEARCH_BODY))

    assert result == {"error": "data_unavailable",
                      "detail": "Web search is unavailable: no web search API key is configured."}


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (401, "the web search API key was rejected"),
        (429, "the web search usage limit was reached"),
        (432, "the web search usage limit was reached"),
        (433, "the web search usage limit was reached"),
        (500, "the web search service returned HTTP 500"),
    ],
)
def test_tavily_errors_become_unavailable_with_a_clear_reason(status, reason):
    result = search_web("rice", client=client_returning(status, {"detail": {"error": "x"}}), api_key=KEY)

    assert result == {"error": "data_unavailable", "detail": f"Web search is unavailable: {reason}."}


def test_unreachable_tavily_is_unavailable():
    def boom(request):
        raise httpx.ConnectTimeout("slow", request=request)

    client = httpx.Client(transport=httpx.MockTransport(boom))

    result = search_web("rice", client=client, api_key=KEY)

    assert result["detail"] == "Web search is unavailable: the web search service could not be reached."


@pytest.mark.parametrize("body", ["not json", {"results": "nope"}, {"unexpected": 1}])
def test_malformed_tavily_responses_are_unavailable(body):
    result = search_web("rice", client=client_returning(200, body), api_key=KEY)

    assert result["detail"] == "Web search is unavailable: the web search service returned malformed data."


def test_the_api_key_never_appears_in_results_or_logs(caplog):
    result = search_web("rice", client=client_returning(401, {}), api_key=KEY)

    assert KEY not in json.dumps(result)
    assert KEY not in caplog.text


def test_web_search_tool_schema_exposes_only_the_query():
    assert set(web_search.tool_call_schema.model_json_schema()["properties"]) == {"query"}


@pytest.mark.parametrize("query", ["rice supplier 4593", "basmati $27.00 wholesale", "rice 5000 grams"])
def test_queries_with_numbers_the_manager_did_not_type_are_refused(query):
    seen: list = []

    result = search_web(query, "Find a basmati rice supplier", client=client_returning(200, SEARCH_BODY, seen),
                        api_key=KEY)

    assert result["error"] == "invalid_request"
    assert seen == []


def test_numbers_the_manager_typed_may_be_searched():
    result = search_web("basmati rice 20 lb near 94706", "Who sells 20 lb basmati bags near 94706?",
                        client=client_returning(200, SEARCH_BODY), api_key=KEY)

    assert "error" not in result


def test_web_search_tool_reads_the_managers_question_from_graph_state(monkeypatch):
    calls = []
    monkeypatch.setattr("agents.tools.web_tools.search_web_with_images",
                        lambda query, question: calls.append((query, question)) or ({}, []))
    state = {"messages": [HumanMessage("Find rice near 94706")]}

    web_search.invoke({"query": "rice 94706", "state": state})

    assert calls == [("rice 94706", "Find rice near 94706")]


# --- fetch_page -------------------------------------------------------------

ALLOWED = {normalize_url("https://www.restaurantdepot.com/rice"): "https://www.restaurantdepot.com/rice"}


def test_read_page_returns_cleaned_text_labelled_untrusted():
    result = read_page("https://www.restaurantdepot.com/rice", ALLOWED,
                       client=client_returning(200, EXTRACT_BODY), api_key=KEY)

    assert result["trust"] == "untrusted_web_content"
    assert result["notice"] == UNTRUSTED_NOTICE
    assert result["url"] == "https://www.restaurantdepot.com/rice"
    assert result["text"] == "# Rice\n\nBasmati 20 lb $31.99"
    assert result["truncated"] is False


def test_read_page_asks_tavily_extract_for_one_url():
    seen: list[httpx.Request] = []

    read_page("https://www.restaurantdepot.com/rice", ALLOWED, client=client_returning(200, EXTRACT_BODY, seen),
              api_key=KEY)

    assert seen[0].url == "https://api.tavily.com/extract"
    assert json.loads(seen[0].content) == {"urls": ["https://www.restaurantdepot.com/rice"],
                                           "extract_depth": "basic", "format": "markdown",
                                           "include_images": True}


def test_long_pages_are_cut_to_the_limit():
    long = {**EXTRACT_BODY, "results": [{"url": "https://www.restaurantdepot.com/rice", "raw_content": "a" * 50_000}]}

    result = read_page("https://www.restaurantdepot.com/rice", ALLOWED, client=client_returning(200, long),
                       api_key=KEY)

    assert len(result["text"]) <= MAX_PAGE_CHARS
    assert result["truncated"] is True


def test_urls_not_from_this_questions_search_are_refused_without_calling_tavily():
    seen: list = []

    result = read_page("https://evil.com/?d=sales", ALLOWED, client=client_returning(200, EXTRACT_BODY, seen),
                       api_key=KEY)

    assert result["error"] == "invalid_request"
    assert "web_search" in result["detail"]
    assert seen == []


def test_private_urls_are_refused_even_if_allowed():
    seen: list = []
    url = "http://192.168.12.174:11434/api/version"

    result = read_page(url, {normalize_url(url): url}, client=client_returning(200, EXTRACT_BODY, seen), api_key=KEY)

    assert result["error"] == "invalid_request"
    assert seen == []


def test_a_page_tavily_could_not_read_is_unavailable():
    failed = {"results": [], "failed_results": [{"url": "https://www.restaurantdepot.com/rice", "error": "blocked"}],
              "response_time": 0.2}

    result = read_page("https://www.restaurantdepot.com/rice", ALLOWED, client=client_returning(200, failed),
                       api_key=KEY)

    assert result == {"error": "data_unavailable", "detail": "The web page is unavailable: the page could not be read."}


def test_fetch_page_reads_allowed_urls_from_graph_state(monkeypatch):
    calls = []
    monkeypatch.setattr("agents.tools.web_tools.read_page_with_images",
                        lambda url, allowed: calls.append((url, allowed)) or ({}, []))
    state = {"messages": [HumanMessage("Check https://supplier.com/prices please")]}

    fetch_page.invoke({"url": "https://supplier.com/prices", "state": state})

    assert calls == [("https://supplier.com/prices",
                      {normalize_url("https://supplier.com/prices"): "https://supplier.com/prices"})]


def test_the_link_is_sent_as_returned_so_a_fragment_cannot_carry_data():
    seen: list[httpx.Request] = []

    read_page("https://www.restaurantdepot.com/rice#sales=4593", ALLOWED,
              client=client_returning(200, EXTRACT_BODY, seen), api_key=KEY)

    assert json.loads(seen[0].content)["urls"] == ["https://www.restaurantdepot.com/rice"]


def test_fetch_page_tool_schema_hides_the_graph_state():
    assert set(fetch_page.tool_call_schema.model_json_schema()["properties"]) == {"url"}


def page_read(call_id: str) -> ToolMessage:
    return ToolMessage(content=json.dumps({"trust": "untrusted_web_content", "url": "https://a.com", "text": "t"}),
                       name="fetch_page", tool_call_id=call_id)


def page_calls(*ids: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": "fetch_page", "args": {"url": "u"}, "id": i} for i in ids])


def test_pages_up_to_the_limit_may_be_read():
    assert MAX_PAGES_PER_QUESTION == 2
    history = [HumanMessage("Find rice"), page_calls("f1"), page_read("f1"), page_calls("f2")]

    assert page_limit_problem(history, "f2") is None


def test_a_page_past_the_limit_is_refused():
    history = [HumanMessage("Find rice"), page_calls("f1"), page_read("f1"), page_calls("f2"), page_read("f2"),
               page_calls("f3")]

    assert page_limit_problem(history, "f3")


def test_parallel_page_calls_count_in_order():
    history = [HumanMessage("Find rice"), page_calls("f1", "f2", "f3")]

    assert [page_limit_problem(history, i) is None for i in ("f1", "f2", "f3")] == [True, True, False]


def test_failed_page_reads_do_not_use_up_the_limit():
    failed = ToolMessage(content=json.dumps({"error": "data_unavailable", "detail": "x"}), name="fetch_page",
                         tool_call_id="f1")
    history = [HumanMessage("Find rice"), page_calls("f1"), failed, page_calls("f2"), page_read("f2"), page_calls("f3")]

    assert page_limit_problem(history, "f3") is None


def test_the_limit_resets_for_a_new_question():
    history = [HumanMessage("Find rice"), page_calls("f1", "f2"), page_read("f1"), page_read("f2"),
               AIMessage("Done."), HumanMessage("Now onions"), page_calls("f3")]

    assert page_limit_problem(history, "f3") is None


def search_done(call_id: str) -> ToolMessage:
    return ToolMessage(content=json.dumps({"trust": "untrusted_web_content", "results": []}), name="web_search",
                       tool_call_id=call_id)


def search_calls(*ids: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": "web_search", "args": {"query": "q"}, "id": i} for i in ids])


def test_a_third_search_for_one_question_is_refused():
    assert MAX_SEARCHES_PER_QUESTION == 2
    history = [HumanMessage("Find chickpeas"), search_calls("s1"), search_done("s1"), search_calls("s2"),
               search_done("s2"), search_calls("s3")]

    assert search_limit_problem(history, "s3") and "Do not search again" in search_limit_problem(history, "s3")
    assert search_limit_problem(history[:4], "s2") is None


def test_parallel_searches_count_in_order_and_failed_ones_do_not():
    failed = ToolMessage(content=json.dumps({"error": "data_unavailable", "detail": "x"}), name="web_search",
                         tool_call_id="s1")
    history = [HumanMessage("Find chickpeas"), search_calls("s1"), failed, search_calls("s2", "s3", "s4")]

    assert [search_limit_problem(history, i) is None for i in ("s2", "s3", "s4")] == [True, True, False]


def test_the_graph_refuses_a_third_search_even_with_the_skill_loaded():
    from agents.manager_graph import split_tool_calls

    loaded = ToolMessage(content=json.dumps({"skill": "supplier-check", "description": "d", "instructions": "i"}),
                         name="load_skill", tool_call_id="k1")
    history = [HumanMessage("Find chickpeas"), loaded, search_calls("s1"), search_done("s1"), search_calls("s2"),
               search_done("s2")]
    third = search_calls("s3")

    permitted, refused = split_tool_calls(third, [*history, third])

    assert permitted == []
    assert json.loads(refused[0].content)["error"] == "invalid_request"


def test_results_that_show_a_price_come_first():
    body = {**SEARCH_BODY, "results": [
        {"title": "Quote only", "url": "https://b2b.example.com/rice", "content": "Request a quote."},
        {"title": "Store", "url": "https://store.example.com/rice", "content": "Royal 20 lb $25.72"},
    ]}

    result = search_web("rice", client=client_returning(200, body), api_key=KEY)

    assert [r["url"] for r in result["results"]] == ["https://store.example.com/rice", "https://b2b.example.com/rice"]


@pytest.mark.parametrize("query, sent", [
    ("wholesale basmati rice supplier", "wholesale basmati rice supplier price"),
    ("basmati rice bulk price", "basmati rice bulk price"),
    ("chickpeas cost per bag", "chickpeas cost per bag"),
])
def test_searches_ask_for_prices(query, sent):
    seen: list[httpx.Request] = []

    result = search_web(query, client=client_returning(200, SEARCH_BODY, seen), api_key=KEY)

    assert json.loads(seen[0].content)["query"] == sent
    assert result["query"] == sent
