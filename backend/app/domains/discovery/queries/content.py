"""发现预览 README / Releases 缓存的 SQLite 读写。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.queries.cache import parse_cached_at, utcnow

REPO_CONTENT_TTL = timedelta(hours=24)

RepoContentKind = Literal["readme", "releases"]


async def load_repo_content(
    db: AsyncSession, full_name: str, kind: RepoContentKind
) -> tuple[str, datetime] | None:
    row = (
        await db.execute(
            text(
                "SELECT payload_json, fetched_at FROM discovery_repo_content "
                "WHERE full_name = :fn AND kind = :kind"
            ),
            {"fn": full_name, "kind": kind},
        )
    ).fetchone()
    if row is None or not row[0] or not row[1]:
        return None
    fetched_at = parse_cached_at(str(row[1]))
    if fetched_at is None:
        return None
    if utcnow() - fetched_at >= REPO_CONTENT_TTL:
        return None
    return str(row[0]), fetched_at


async def save_repo_content(
    db: AsyncSession,
    full_name: str,
    kind: RepoContentKind,
    payload_json: str,
    at: datetime,
) -> None:
    await db.execute(
        text(
            "INSERT INTO discovery_repo_content (full_name, kind, payload_json, fetched_at) "
            "VALUES (:fn, :kind, :payload, :at) "
            "ON CONFLICT(full_name, kind) DO UPDATE SET "
            "payload_json = excluded.payload_json, fetched_at = excluded.fetched_at"
        ),
        {"fn": full_name, "kind": kind, "payload": payload_json, "at": at.isoformat()},
    )
    await db.commit()
