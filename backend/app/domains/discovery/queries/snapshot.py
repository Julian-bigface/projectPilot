"""趋势上一期快照的 SQLite 读写。"""

from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.queries.cache import parse_cached_at
from app.domains.discovery.schemas.snapshot import TrendingSnapshotEntry


def entries_from_json(payload_json: str) -> list[TrendingSnapshotEntry]:
    try:
        raw = json.loads(payload_json)
    except json.JSONDecodeError:
        return []
    if not isinstance(raw, list):
        return []
    entries: list[TrendingSnapshotEntry] = []
    for entry in raw:
        if isinstance(entry, dict):
            try:
                entries.append(TrendingSnapshotEntry.model_validate(entry))
            except ValueError:
                continue
        elif isinstance(entry, str):
            continue
    return entries


async def save_feed_snapshot(
    db: AsyncSession,
    cache_key: str,
    entries: list[TrendingSnapshotEntry],
    snapshot_at: datetime,
) -> None:
    payload = json.dumps(
        [item.model_dump(mode="json") for item in entries],
        ensure_ascii=False,
    )
    await db.execute(
        text(
            "INSERT INTO discovery_feed_snapshot (cache_key, payload_json, snapshot_at) "
            "VALUES (:key, :payload, :at) "
            "ON CONFLICT(cache_key) DO UPDATE SET "
            "payload_json = excluded.payload_json, "
            "snapshot_at = excluded.snapshot_at"
        ),
        {"key": cache_key, "payload": payload, "at": snapshot_at.isoformat()},
    )
    await db.commit()


async def load_feed_snapshot(
    db: AsyncSession, cache_key: str
) -> tuple[list[TrendingSnapshotEntry], datetime] | None:
    row = (
        await db.execute(
            text(
                "SELECT payload_json, snapshot_at FROM discovery_feed_snapshot "
                "WHERE cache_key = :key"
            ),
            {"key": cache_key},
        )
    ).fetchone()
    if row is None:
        return None
    payload_json, snapshot_at_raw = row[0], row[1]
    if not payload_json or not snapshot_at_raw:
        return None
    snapshot_at = parse_cached_at(str(snapshot_at_raw))
    if snapshot_at is None:
        return None
    entries = entries_from_json(str(payload_json))
    if not entries:
        return None
    return entries, snapshot_at
