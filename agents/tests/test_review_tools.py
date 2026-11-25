import json
from datetime import date

import pytest

from agents.tools.review_tools import LOW_RATING_MAX, get_reviews, reviews_for

TODAY = date(2026, 12, 5)
SAMPLE = {
    "source": "Sample reviews, not real guests.",
    "platform": "Google (sample)",
    "reviews": [
        {"id": "a", "days_ago": 0, "rating": 2, "author": "Maya R.", "text": "Slow."},
        {"id": "b", "days_ago": 1, "rating": 5, "author": "Dan K.", "text": "Great."},
        {"id": "c", "days_ago": 3, "rating": 3, "author": "Aisha N.", "text": "Missing naan."},
        {"id": "d", "days_ago": 10, "rating": 1, "author": "Kev B.", "text": "Dirty."},
    ],
}


def run(**kwargs) -> dict:
    return reviews_for(today=TODAY, data=SAMPLE, **kwargs)


def test_recent_reviews_newest_first_with_real_dates():
    result = run(days=7)

    assert [(r["id"], r["date"]) for r in result["reviews"]] == [
        ("a", "2026-12-05"),
        ("b", "2026-12-04"),
        ("c", "2026-12-02"),
    ]
    assert result["first_day"] == "2026-11-29" and result["last_day"] == "2026-12-05"


def test_counts_average_and_low_ratings():
    result = run(days=7)

    assert result["review_count"] == 3
    assert result["average_rating"] == 3.3
    assert result["low_rating_count"] == 2
    assert LOW_RATING_MAX == 3


def test_max_rating_filter_keeps_only_bad_reviews():
    result = run(days=30, max_rating=3)

    assert [r["id"] for r in result["reviews"]] == ["a", "c", "d"]


def test_source_is_always_labelled_as_sample():
    result = run(days=7)

    assert result["source"] == "Sample reviews, not real guests."
    assert result["platform"] == "Google (sample)"


def test_summary_states_the_facts_in_plain_words():
    summary = run(days=7)["summary"]

    assert "3 reviews" in summary and "average 3.3" in summary and "2 rated 3 stars or lower" in summary
    assert "Maya R. (2 stars): Slow." in summary


def test_no_reviews_in_range_says_so_instead_of_averaging_nothing():
    result = run(days=1, max_rating=1)

    assert result["review_count"] == 0
    assert result["average_rating"] is None
    assert "No reviews" in result["summary"]


@pytest.mark.parametrize(("kwargs", "word"), [({"days": 0}, "days"), ({"days": 400}, "days"), ({"days": 7, "max_rating": 6}, "max_rating")])
def test_out_of_range_arguments_are_invalid_requests(kwargs, word):
    result = run(**kwargs)

    assert result["error"] == "invalid_request"
    assert word in result["detail"]


def test_unreadable_sample_file_is_reported_unavailable(tmp_path, monkeypatch):
    broken = tmp_path / "reviews.json"
    broken.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr("agents.tools.review_tools.REVIEWS_FILE", broken)

    result = reviews_for(today=TODAY)

    assert result["error"] == "data_unavailable"


def test_shipped_sample_file_loads_for_today():
    result = reviews_for(days=7)

    assert result["review_count"] > 0
    assert result["low_rating_count"] > 0


def test_tool_schema_exposes_days_and_max_rating():
    schema = get_reviews.tool_call_schema.model_json_schema()

    assert set(schema["properties"]) == {"days", "max_rating"}
    json.dumps(get_reviews.invoke({"days": 7}))
