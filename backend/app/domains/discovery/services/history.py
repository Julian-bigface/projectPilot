"""趋势榜按期留档：日榜按 UTC 日、周榜按 ISO 周、月榜按月，同一期内以最新一次拉取为准。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.queries.history import (
    list_trending_history_rows,
    upsert_trending_history,
)
from app.domains.discovery.rules import snapshot_entries_from_repo_items, trending_period_key
from app.domains.discovery.schemas.discovery import DiscoveryRepoRead, TrendingRange
from app.domains.discovery.schemas.snapshot import TrendingSnapshotEntry


async def record_trending_history(
    db: AsyncSession,
    time_range: TrendingRange,
    items: list[DiscoveryRepoRead],
    *,
    at: datetime | None = None,
) -> None:
    if not items:
        return
    fetched_at = at or datetime.now(UTC)
    entries = snapshot_entries_from_repo_items(items)
    await upsert_trending_history(
        db,
        time_range=time_range,
        period_key=trending_period_key(time_range, fetched_at),
        entries=entries,
        fetched_at=fetched_at,
    )


async def list_trending_history(
    db: AsyncSession, time_range: TrendingRange
) -> list[tuple[str, list[TrendingSnapshotEntry]]]:
    """按期倒序返回 (period_key, 条目列表)。"""
    return await list_trending_history_rows(db, time_range)
