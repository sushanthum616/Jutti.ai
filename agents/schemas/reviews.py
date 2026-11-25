from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Rating = Annotated[int, Field(ge=1, le=5)]


class SampleReview(BaseModel):
    """One review in agents/data/sample_reviews.json. Dates are stored as days
    before today, so the demo always has recent reviews."""

    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(min_length=1, max_length=20)]
    days_ago: Annotated[int, Field(ge=0, le=365)]
    rating: Rating
    author: Annotated[str, Field(min_length=1, max_length=60)]
    text: Annotated[str, Field(min_length=1, max_length=1000)]


class SampleReviewFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Annotated[str, Field(min_length=1)]
    platform: Annotated[str, Field(min_length=1)]
    reviews: list[SampleReview]


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    date: str
    rating: Rating
    author: str
    text: str


class ReviewSummary(BaseModel):
    """What get_reviews returns to the model."""

    model_config = ConfigDict(extra="forbid")

    # Always says where the reviews come from; sample data is labelled as such.
    source: str
    platform: str
    first_day: str
    last_day: str
    max_rating: Rating | None
    review_count: int
    average_rating: float | None
    low_rating_count: int
    reviews: list[Review]
    summary: str
