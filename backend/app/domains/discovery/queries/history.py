"""趋势榜按期留档的 SQLite 读写。"""

from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.schemas.discovery import TrendingRange
from app.domains.discovery.schemas.snapshot import TrendingSnapshotEntry


async def upsert_trending_history(
    db: AsyncSession,
    *,
    time_range: TrendingRange,
    period_key: str,
    entries: list[TrendingSnapshotEntry],
    fetched_at: datetime,
) -> None:
    await db.execute(
        text(
            "INSERT INTO discovery_trending_history (range, period_key, payload_json, fetched_at) "
            "VALUES (:range, :period, :payload, :at) "
            "ON CONFLICT(range, period_key) DO UPDATE SET "
            "payload_json = excluded.payload_json, fetched_at = excluded.fetched_at"
        ),
        {
            "range": time_range,
            "period": period_key,
            "payload": json.dumps(
                [entry.model_dump(mode="json") for entry in entries],
                ensure_ascii=False,
            ),
            "at": fetched_at.isoformat(),
        },
    )
    await db.commit()


async def list_trending_history_rows(
    db: AsyncSession, time_range: TrendingRange
) -> list[tuple[str, list[TrendingSnapshotEntry]]]:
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
