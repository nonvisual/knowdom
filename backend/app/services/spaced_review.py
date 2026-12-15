from collections.abc import Sequence
from datetime import UTC, date, datetime, time

from fsrs import Card, Rating, Scheduler

from app.core.practice import DailyReview

RATINGS = {"again": Rating.Again, "hard": Rating.Hard, "good": Rating.Good}


def due_reviews(history: Sequence[DailyReview], day: date) -> list[DailyReview]:
    scheduler = Scheduler(learning_steps=(), relearning_steps=(), enable_fuzzing=False)
    cards: dict[str, Card] = {}
    latest: dict[str, DailyReview] = {}
    for review in sorted(history, key=lambda row: row.day):
        if review.day >= day or (review.topic in latest and latest[review.topic].day == review.day):
            continue
        instant = datetime.combine(review.day, time.min, tzinfo=UTC)
        previous = cards.get(review.topic) or Card(card_id=0, due=instant)
        card, _ = scheduler.review_card(previous, RATINGS[review.rating], review_datetime=instant)
        cards[review.topic] = card
        latest[review.topic] = review
    return [
        latest[topic] for topic in sorted(cards, key=lambda key: (cards[key].due, key))
        if cards[topic].due.date() <= day
    ]
