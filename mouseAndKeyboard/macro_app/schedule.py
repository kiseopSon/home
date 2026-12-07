"""벽시계 기준의 다음 실행 시각."""

from __future__ import annotations

from datetime import datetime, timedelta


def next_run(mode: str, every: int, now: datetime) -> datetime:
    """0시 0분부터 every 간격으로 맞춘 다음 시각을 돌려준다.

    now가 정확히 경계라면 그 시각은 이미 지난 것으로 보고 다음 경계를 고른다.
    """
    every = max(1, int(every))
    if mode == "hour":
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        slot = (now.hour // every) * every
        candidate = day_start + timedelta(hours=slot)
        if candidate <= now:
            candidate += timedelta(hours=every)
        return candidate

    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elapsed = now.hour * 60 + now.minute
    slot = (elapsed // every) * every
    candidate = day_start + timedelta(minutes=slot)
    if candidate <= now:
        candidate += timedelta(minutes=every)
    return candidate
