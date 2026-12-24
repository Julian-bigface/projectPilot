"""发现列表返回前，从本地翻译缓存回填简介译文（只查缓存，不发起翻译）。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.rules import is_rss_aggregate_description
from app.domains.discovery.schemas.discovery import DiscoveryPageRead, DiscoveryRepoRead
from app.services.translation_ephemeral import lookup_cached_descriptions


def _translatable_description(item: DiscoveryRepoRead) -> str | None:
    text = (item.description or "").strip()
    if not text or is_rss_aggregate_description(text):
        return None
    return text


async def attach_description_translations(
    db: AsyncSession, items: list[DiscoveryRepoRead]
) -> list[DiscoveryRepoRead]:
    sources = [_translatable_description(item) for item in items]
    hits = await lookup_cached_descriptions(db, sources)
    if not hits:
        return [item.model_copy(update={"description_translated": None}) for item in items]
    return [
        item.model_copy(
            update={"description_translated": hits.get(source) if source else None}
        )
        for item, source in zip(items, sources, strict=True)
    ]


async def with_page_translations(db: AsyncSession, page: DiscoveryPageRead) -> DiscoveryPageRead:
    items = await attach_description_translations(db, page.items)
    return page.model_copy(update={"items": items})
