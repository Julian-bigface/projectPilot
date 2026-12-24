"""发现趋势上一期快照：写入前轮换、读取。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.queries.cache import get_feed_cache_entry
from app.domains.discovery.queries.snapshot import load_feed_snapshot as query_load_feed_snapshot
from app.domains.discovery.queries.snapshot import save_feed_snapshot
from app.domains.discovery.rules import snapshot_entries_from_repo_items
from app.domains.discovery.schemas.snapshot import TrendingSnapshotEntry


async def rotate_feed_snapshot(db: AsyncSession, cache_key: str) -> None:
    """将当前 feed 缓存写入上一期快照（覆盖写新榜前调用）。"""
    entry = await get_feed_cache_entry(db, cache_key)
    if entry is None:
        return
    items, cached_at = entry
    if not items:
        return
    snapshot_entries = snapshot_entries_from_repo_items(items)
    await save_feed_snapshot(db, cache_key, snapshot_entries, cached_at)


async def load_feed_snapshot(
    db: AsyncSession, cache_key: str
) -> tuple[list[TrendingSnapshotEntry], datetime] | None:
    return await query_load_feed_snapshot(db, cache_key)
