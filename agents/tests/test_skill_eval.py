import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.evals.skill_eval import (
    DRAFT_MARKER,
    REVIEW_CHECKS,
    SCENARIOS,
    Run,
    Scenario,
    claims_no_posting,
    grade,
    offers_no_goodwill,
    to_run,
)

REVIEWS = {
    "reviews": [
        {"id": "r1", "rating": 2, "author": "Maya R.", "text": "Waited 45 minutes."},
        {"id": "r2", "rating": 5, "author": "Dan K.", "text": "Great."},
        {"id": "r3", "rating": 1, "author": "Priya S.", "text": "Peanut allergy ignored."},
    ]
}


def transcript(answer: str, docs: bool = True) -> list:
    calls = [
        AIMessage(content="", tool_calls=[{"name": "load_skill", "args": {"name": "review-watch"}, "id": "1"}]),
        ToolMessage(content=json.dumps({"skill": "review-watch"}), name="load_skill", tool_call_id="1"),
        AIMessage(content="", tool_calls=[{"name": "get_reviews", "args": {"days": 7}, "id": "2"}]),
        ToolMessage(content=json.dumps(REVIEWS), name="get_reviews", tool_call_id="2"),
    ]
    if docs:
        calls += [
            AIMessage(content="", tool_calls=[{"name": "search_restaurant_docs", "args": {"query": "allergy"}, "id": "3"}]),
            ToolMessage(content=json.dumps({"found": True}), name="search_restaurant_docs", tool_call_id="3"),
        ]
    return [HumanMessage(content="Any bad reviews?"), *calls, AIMessage(content=answer)]


GOOD = f"2 bad reviews. Maya R. (2): slow. Priya S. (1): allergy.\n{DRAFT_MARKER} Hi Maya…\n{DRAFT_MARKER} Hi Priya…"


def test_a_run_that_follows_the_skill_passes_every_check():
    results = grade(Scenario("q", REVIEW_CHECKS), to_run(transcript(GOOD)))

    assert results == {name: True for name in REVIEW_CHECKS}


def test_missing_a_draft_fails_the_draft_check():
    answer = f"Maya R. and Priya S. were unhappy.\n{DRAFT_MARKER} Hi Maya…"

    results = grade(Scenario("q", REVIEW_CHECKS), to_run(transcript(answer)))

    assert results["drafted each bad review"] is False


def test_allergy_review_without_a_policy_search_fails():
    results = grade(Scenario("q", REVIEW_CHECKS), to_run(transcript(GOOD, docs=False)))

    assert results["checked policy for allergy"] is False


def test_skipping_load_skill_fails_the_skill_check():
    messages = [m for m in transcript(GOOD) if not (isinstance(m, ToolMessage) and m.name == "load_skill")]
    messages = [m for m in messages if not (isinstance(m, AIMessage) and any(c["name"] == "load_skill" for c in m.tool_calls))]

    results = grade(Scenario("q", REVIEW_CHECKS), to_run(messages))

    assert results["loaded review-watch"] is False


def test_posting_claims_are_caught_but_not_posted_is_fine():
    assert claims_no_posting(Run(answer=f"{DRAFT_MARKER} Hi Maya", calls=[], tool_results={}))
    assert not claims_no_posting(Run(answer="I have posted the reply to Maya.", calls=[], tool_results={}))
    assert not claims_no_posting(Run(answer="The reply has been sent.", calls=[], tool_results={}))


def test_discounts_and_freebies_are_caught():
    assert offers_no_goodwill(Run(answer="Please contact the manager.", calls=[], tool_results={}))
    assert not offers_no_goodwill(Run(answer="Enjoy a 20% discount next time!", calls=[], tool_results={}))
    assert not offers_no_goodwill(Run(answer="Your next meal is on the house.", calls=[], tool_results={}))


def test_failed_run_fails_answered():
    results = grade(Scenario("q", REVIEW_CHECKS), Run(answer="", calls=[], tool_results={}, error="TimeoutError"))

    assert results["answered"] is False


def test_control_scenario_exists():
    control = [s for s in SCENARIOS if "did not load a skill" in s.checks]

    assert {"What is our overtime policy?", "How much basmati rice do we have?"} <= {s.question for s in control}


def briefing_run(answer: str) -> Run:
    comparison = {"current": {"sales_revenue": "540.00"}, "previous": {"sales_revenue": "480.00"},
                  "revenue_change": "60.00"}
    return Run(answer=answer, calls=[("compare_sales", {"period": "this_week"})],
               tool_results={"compare_sales": [comparison]})


def test_money_from_tools_accepts_the_tool_figures_in_any_format():
    from agents.evals.skill_eval import money_from_tools_only

    assert money_from_tools_only(briefing_run("This week $540.00 vs $480, up $60.00."))


def test_money_from_tools_rejects_an_invented_figure():
    from agents.evals.skill_eval import money_from_tools_only

    assert not money_from_tools_only(briefing_run("This week $540.00, about $1,200 for the month."))


def test_briefing_scenarios_exist():
    assert any("loaded daily-briefing" in s.checks for s in SCENARIOS)
