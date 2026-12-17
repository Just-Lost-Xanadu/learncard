"""SM-2 简化版间隔重复。

评分 0-5：
  <3 → 忘记，间隔重置为 1 天
  >=3 → 按 ease 系数延长
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

MIN_EASE = 1.3
MAX_EASE = 2.8


def next_state(
    ease: float,
    interval_days: int,
    reps: int,
    lapses: int,
    rating: int,
) -> tuple[float, int, int, int]:
    """返回 (ease, interval_days, reps, lapses)。"""
    if rating < 3:
        lapses += 1
        reps = 0
        interval = 1
        ease = max(MIN_EASE, ease - 0.2)
        return round(ease, 2), interval, reps, lapses

    if reps == 0:
        interval = 1
    elif reps == 1:
        interval = 3
    else:
        interval = max(1, round(interval_days * ease))

    reps += 1
    ease = ease + (0.1 - (5 - rating) * (0.08 + (5 - rating) * 0.02))
    ease = min(MAX_EASE, max(MIN_EASE, ease))
    return round(ease, 2), interval, reps, lapses


def next_review_at(interval_days: int, now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now + timedelta(days=interval_days)
