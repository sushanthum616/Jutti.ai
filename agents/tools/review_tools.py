"""Guest reviews, read-only.

For the expo this reads clearly labelled sample reviews (agents/data/), not a
live review site: no API key, no network, and the same reviews every demo.
A live source (e.g. a places API) can replace reviews_for's data later without
changing the tool's arguments or output.
"""

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from langchain_core.tools import tool
from pydantic import ValidationError

from ..schemas.reviews import Review, ReviewSummary, SampleReviewFile
from .backend import invalid_request, unavailable
from .periods import restaurant_today

logger = logging.getLogger(__name__)

REVIEWS_FILE = Path(__file__).resolve().parent.parent / "data" / "sample_reviews.json"
DATA_NAME = "Review data"
DEFAULT_DAYS = 7
MAX_DAYS = 365
# Reviews at or below this many stars need a reply (agents/knowledge/guest-feedback.md).
LOW_RATING_MAX = 3


def _summary(reviews: list[Review], average: float | None, low: int, days: int) -> str:
    if not reviews:
        return f"No reviews match in the last {days} days."
    head = f"{len(reviews)} reviews in the last {days} days, average {average}, {low} rated {LOW_RATING_MAX} stars or lower."
    lines = [f"{r.date} · {r.author} ({r.rating} stars): {r.text}" for r in reviews]
    return "\n".join([head, *lines])


def reviews_for(
    days: int = DEFAULT_DAYS,
    max_rating: int | None = None,
    today: date | None = None,
    data: dict | None = None,
) -> dict:
    if not 1 <= days <= MAX_DAYS:
        return invalid_request(f"days must be 1 to {MAX_DAYS}, such as 7 for the last week.")
    if max_rating is not None and not 1 <= max_rating <= 5:
        return invalid_request("max_rating must be 1 to 5, such as 3 for reviews of 3 stars or lower.")
    try:
        today = today or restaurant_today()
        if data is None:
            data = json.loads(REVIEWS_FILE.read_text(encoding="utf-8"))
        sample = SampleReviewFile.model_validate(data)
    except (OSError, ValueError, ValidationError, ZoneInfoNotFoundError) as exc:
        logger.warning("Sample reviews could not be read (%s)", type(exc).__name__)
        return unavailable(DATA_NAME, "the review data could not be read")

    in_range = sorted(
        (r for r in sample.reviews if r.days_ago < days and (max_rating is None or r.rating <= max_rating)),
        key=lambda r: r.days_ago,
    )
    reviews = [
        Review(id=r.id, date=(today - timedelta(days=r.days_ago)).isoformat(), rating=r.rating, author=r.author, text=r.text)
        for r in in_range
    ]
    average = round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else None
    low = sum(r.rating <= LOW_RATING_MAX for r in reviews)
    return ReviewSummary(
        source=sample.source,
        platform=sample.platform,
        first_day=(today - timedelta(days=days - 1)).isoformat(),
        last_day=today.isoformat(),
        max_rating=max_rating,
        review_count=len(reviews),
        average_rating=average,
        low_rating_count=low,
        reviews=reviews,
        summary=_summary(reviews, average, low, days),
    ).model_dump()


@tool(parse_docstring=True)
def get_reviews(days: int = DEFAULT_DAYS, max_rating: int | None = None) -> dict:
    """Read recent guest reviews of the restaurant, newest first, with the average rating.

    Args:
        days: How many days back to look, including today. 7 means the last week.
        max_rating: Only reviews with this many stars or fewer, such as 3 for bad reviews. Leave out for all reviews.
    """
    return reviews_for(days, max_rating)
