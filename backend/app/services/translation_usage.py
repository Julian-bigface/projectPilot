"""火山引擎翻译月度用量：本地记账，临近免费额度时触发回退。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

VOLCENGINE_PROVIDER = "volcengine"
VOLCENGINE_MONTHLY_FREE_CHARS = 2_000_000
VOLCENGINE_FALLBACK_RATIO = 0.90


def current_period_key(now: datetime | None = None) -> str:
    moment = now or datetime.now(UTC)
    return moment.strftime("%Y-%m")


def fallback_threshold_chars() -> int:
    return int(VOLCENGINE_MONTHLY_FREE_CHARS * VOLCENGINE_FALLBACK_RATIO)


async def get_month_usage(
    db: AsyncSession,
    *,
    provider: str = VOLCENGINE_PROVIDER,
    period_key: str | None = None,
) -> int:
    period = period_key or current_period_key()
    value = await db.scalar(
        text(
            "SELECT chars_used FROM translation_usage "
            "WHERE provider = :provider AND period_key = :period"
        ),
        {"provider": provider, "period": period},
    )
    return int(value or 0)


async def add_month_usage(
    db: AsyncSession,
    chars: int,
    *,
    provider: str = VOLCENGINE_PROVIDER,
    period_key: str | None = None,
) -> int:
    if chars <= 0:
        return await get_month_usage(db, provider=provider, period_key=period_key)
    period = period_key or current_period_key()
    now = datetime.now(UTC).isoformat()
    await db.execute(
        text(
            "INSERT INTO translation_usage (provider, period_key, chars_used, updated_at) "
            "VALUES (:provider, :period, :chars, :at) "
            "ON CONFLICT(provider, period_key) DO UPDATE SET "
            "chars_used = chars_used + excluded.chars_used, updated_at = excluded.updated_at"
        ),
        {"provider": provider, "period": period, "chars": chars, "at": now},
    )
    await db.commit()
    return await get_month_usage(db, provider=provider, period_key=period)


def quota_snapshot(
    used_chars: int, *, period_key: str | None = None
) -> dict[str, int | float | str | bool]:
    used = max(0, used_chars)
    quota = VOLCENGINE_MONTHLY_FREE_CHARS
    remaining = max(0, quota - used)
    threshold = fallback_threshold_chars()
    ratio = used / quota if quota else 0.0
    return {
        "period": period_key or current_period_key(),
        "quota_chars": quota,
        "used_chars": used,
        "remaining_chars": remaining,
        "used_ratio": round(ratio, 4),
        "fallback_threshold_chars": threshold,
        "fallback_threshold_ratio": VOLCENGINE_FALLBACK_RATIO,
        "fallback_active": used >= threshold,
    }
