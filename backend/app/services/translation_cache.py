"""机器翻译结果本地缓存：按 (原文 sha256, 类型, 目标语言, provider) 存译文。"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

TranslationKind = Literal["text", "md_block"]

# SQLite 单条语句绑定参数上限较低，IN 查询分批
_LOOKUP_BATCH = 200


def source_hash(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


async def lookup_many(
    db: AsyncSession,
    kind: TranslationKind,
    sources: list[str],
    target_lang: str,
    provider: str | None = None,
) -> dict[str, str]:
    """返回 原文 -> 译文（仅命中项）。provider 为空时跨通道复用已有缓存。"""
    by_hash: dict[str, str] = {}
    for source in sources:
        if source:
            by_hash.setdefault(source_hash(source), source)
    if not by_hash:
        return {}

    hits: dict[str, str] = {}
    hit_rank: dict[str, int] = {}
    hashes = list(by_hash)
    rank = {"volcengine": 0, "google": 1}
    for start in range(0, len(hashes), _LOOKUP_BATCH):
        batch = hashes[start : start + _LOOKUP_BATCH]
        params: dict[str, str] = {"kind": kind, "lang": target_lang}
        placeholders = []
        for i, h in enumerate(batch):
            params[f"h{i}"] = h
            placeholders.append(f":h{i}")
        provider_clause = ""
        if provider:
            params["provider"] = provider
            provider_clause = "AND provider = :provider "
        rows = (
            await db.execute(
                text(
                    "SELECT source_hash, translated_text, provider FROM translation_cache "
                    "WHERE kind = :kind AND target_lang = :lang "
                    f"{provider_clause}"
                    f"AND source_hash IN ({', '.join(placeholders)})"
                ),
                params,
            )
        ).fetchall()
        for h, translated, row_provider in rows:
            source = by_hash.get(h)
            if source is None or not translated:
                continue
            current_rank = rank.get(str(row_provider), 9)
            if source not in hits or current_rank < hit_rank.get(source, 9):
                hits[source] = translated
                hit_rank[source] = current_rank
    return hits


async def lookup_one(
    db: AsyncSession,
    kind: TranslationKind,
    source: str,
    target_lang: str,
    provider: str | None = None,
) -> str | None:
    return (await lookup_many(db, kind, [source], target_lang, provider)).get(source)


async def store_many(
    db: AsyncSession,
    kind: TranslationKind,
    pairs: dict[str, str],
    target_lang: str,
    provider: str,
) -> None:
    """写入 原文 -> 译文（已存在则覆盖），写完即提交。"""
    if not pairs:
        return
    now = datetime.now(UTC).isoformat()
    for source, translated in pairs.items():
        if not source or not translated:
            continue
        await db.execute(
            text(
                "INSERT INTO translation_cache "
                "(source_hash, kind, target_lang, provider, source_text, translated_text, created_at) "
                "VALUES (:h, :kind, :lang, :provider, :src, :dst, :at) "
                "ON CONFLICT(source_hash, kind, target_lang, provider) DO UPDATE SET "
                "translated_text = excluded.translated_text, created_at = excluded.created_at"
            ),
            {
                "h": source_hash(source),
                "kind": kind,
                "lang": target_lang,
                "provider": provider,
                "src": source,
                "dst": translated,
                "at": now,
            },
        )
    await db.commit()
