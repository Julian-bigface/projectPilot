"""趋势榜按期留档：日榜按 UTC 日、周榜按 ISO 周、月榜按月，同一期内以最新一次拉取为准。"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.discovery import DiscoveryRepoRead, TrendingRange
from app.services.discovery_snapshot import TrendingSnapshotEntry


def trending_period_key(time_range: TrendingRange, at: datetime) -> str:
    moment = at.astimezone(UTC) if at.tzinfo else at.replace(tzinfo=UTC)
    if time_range == "daily":
        return moment.strftime("%Y-%m-%d")
    if time_range == "weekly":
        iso_year, iso_week, _ = moment.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    return moment.strftime("%Y-%m")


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
    entries = [
        TrendingSnapshotEntry(
            full_name=item.full_name,
            rank=item.rank,
            stars=item.stars,
            forks=item.forks,
        ).model_dump(mode="json")
        for item in items
    ]
    await db.execute(
        text(
            "INSERT INTO discovery_trending_history (range, period_key, payload_json, fetched_at) "
            "VALUES (:range, :period, :payload, :at) "
            "ON CONFLICT(range, period_key) DO UPDATE SET "
            "payload_json = excluded.payload_json, fetched_at = excluded.fetched_at"
        ),
        {
            "range": time_range,
            "period": trending_period_key(time_range, fetched_at),
            "payload": json.dumps(entries, ensure_ascii=False),
            "at": fetched_at.isoformat(),
        },
    )
    await db.commit()


async def list_trending_history(
    db: AsyncSession, time_range: TrendingRange
) -> list[tuple[str, list[TrendingSnapshotEntry]]]:
    """按期倒序返回 (period_key, 条目列表)。"""
    rows = (
        await db.execute(
            text(
                "SELECT period_key, payload_json FROM discovery_trending_history "
                "WHERE range = :range ORDER BY period_key DESC"
            ),
            {"range": time_range},
        )
    ).fetchall()
    result: list[tuple[str, list[TrendingSnapshotEntry]]] = []
    for period_key, payload_json in rows:
        try:
            raw = json.loads(payload_json)
        except json.JSONDecodeError:
            continue
        entries = [
            TrendingSnapshotEntry.model_validate(e) for e in raw if isinstance(e, dict)
        ]
        result.append((str(period_key), entries))
    return result
