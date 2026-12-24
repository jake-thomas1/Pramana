"""
Public demo mode
----------------
Set DEMO_MODE=1 to put Pramana on the internet safely: visitors can only ask
about the bundled reports, and only through the website, within daily limits.

Counters live in memory, so run a single instance. They reset when it restarts.
"""
from __future__ import annotations

import hmac
import os
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from fastapi import Header, HTTPException

MAX_QUESTION_CHARS = 500
FAILED_MESSAGE = "The demo could not finish that answer. The free AI services may be busy, so try again in a minute."


def is_demo() -> bool:
    return os.getenv("DEMO_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


def _limit(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


class QuestionLimiter:
    """Caps questions per visitor per day, in total per day, and at the same time."""

    def __init__(self, per_visitor: int, total: int, at_once: int, today: Callable[[], str] = _today) -> None:
        self.per_visitor = per_visitor
        self.total = total
        self.at_once = at_once
        self._today = today
        self._day = today()
        self._asked: Counter[str] = Counter()
        self._active: set[str] = set()
        self._lock = threading.Lock()

    def start(self, visitor: str) -> None:
        with self._lock:
            if self._today() != self._day:
                self._day = self._today()
                self._asked.clear()
            if visitor in self._active:
                raise HTTPException(429, "Your last question is still being answered. Wait for it to finish.")
            if self._asked[visitor] >= self.per_visitor:
                raise HTTPException(429, f"You have used today's {self.per_visitor} demo questions. Come back tomorrow.")
            if self._asked.total() >= self.total:
                raise HTTPException(429, "The demo has reached its question limit for today. Come back tomorrow.")
            if len(self._active) >= self.at_once:
                raise HTTPException(429, "The demo is busy with other visitors. Try again in a minute.")
            self._asked[visitor] += 1
            self._active.add(visitor)

    def finish(self, visitor: str) -> None:
        with self._lock:
            self._active.discard(visitor)


limiter = QuestionLimiter(
    per_visitor=_limit("DEMO_VISITOR_DAILY_LIMIT", 10),
    total=_limit("DEMO_TOTAL_DAILY_LIMIT", 100),
    at_once=_limit("DEMO_MAX_AT_ONCE", 2),
)


def get_visitor(
    x_demo_key: str = Header(""),
    x_visitor_id: str = Header("", max_length=128),
) -> str | None:
    """Who is asking, or None outside the demo. Only the website knows the demo key."""
    if not is_demo():
        return None
    expected = os.getenv("DEMO_KEY", "")
    if not expected:
        raise HTTPException(503, "The demo is not set up yet: DEMO_KEY is missing.")
    if not hmac.compare_digest(x_demo_key.encode(), expected.encode()) or not x_visitor_id:
        raise HTTPException(403, "Ask through the demo website.")
    return x_visitor_id


def check_question(question: str) -> None:
    if is_demo() and len(question) > MAX_QUESTION_CHARS:
        raise HTTPException(422, f"Demo questions can be up to {MAX_QUESTION_CHARS} characters long.")


@contextmanager
def question_slot(visitor: str | None) -> Iterator[None]:
    """Count a question and hold its place until the answer is done."""
    start_question(visitor)
    try:
        yield
    finally:
        finish_question(visitor)


def start_question(visitor: str | None) -> None:
    if visitor is not None:
        limiter.start(visitor)


def finish_question(visitor: str | None) -> None:
    if visitor is not None:
        limiter.finish(visitor)
