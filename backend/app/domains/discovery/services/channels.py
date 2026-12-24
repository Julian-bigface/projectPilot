"""发现频道列表组装：拉榜 + 回填译文。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.queries.cache import MOST_POPULAR_FEED_TTL
from app.domains.discovery.rules import (
    TopicSearchMeta,
    build_hot_release_query,
    build_most_popular_query,
    clamp_per_page,
)
from app.domains.discovery.schemas.discovery import (
    DiscoveryPageRead,
    DiscoveryTopicSearchMetaRead,
    TrendingRange,
)
from app.domains.discovery.services.search import fetch_search_channel_page
from app.domains.discovery.services.topic import resolve_topic_search
from app.domains.discovery.services.translations import with_page_translations
from app.domains.discovery.services.trending import fetch_trending_page


def _topic_search_meta_to_read(meta: TopicSearchMeta) -> DiscoveryTopicSearchMetaRead:
    return DiscoveryTopicSearchMetaRead(
        mode=meta.mode,
        terms=list(meta.terms),
        category_name=meta.category_name,
        translated=meta.translated,
        translation_failed=meta.translation_failed,
    )


async def load_trending_channel_page(
    db: AsyncSession,
    *,
    time_range: TrendingRange,
    page: int,
    per_page: int,
    fresh: bool,
) -> DiscoveryPageRead:
    page_read = await fetch_trending_page(
        db,
        time_range=time_range,
        page=page,
        per_page=clamp_per_page(per_page),
        fresh=fresh,
    )
    return await with_page_translations(db, page_read)


async def load_hot_release_channel_page(
    db: AsyncSession,
    *,
    page: int,
    per_page: int,
    token: str,
    fresh: bool,
) -> DiscoveryPageRead:
    page_read = await fetch_search_channel_page(
        db,
        channel="hot-release",
        query=build_hot_release_query(),
        sort="updated",
        page=page,
        per_page=clamp_per_page(per_page),
        token=token,
        fresh=fresh,
    )
    return await with_page_translations(db, page_read)


async def load_most_popular_channel_page(
    db: AsyncSession,
    *,
    page: int,
    per_page: int,
    token: str,
    fresh: bool,
) -> DiscoveryPageRead:
    page_read = await fetch_search_channel_page(
        db,
        channel="most-popular",
        query=build_most_popular_query(),
        sort="stars",
        page=page,
        per_page=clamp_per_page(per_page),
        token=token,
        fresh=fresh,
        ttl=MOST_POPULAR_FEED_TTL,
    )
    return await with_page_translations(db, page_read)


async def load_topic_channel_page(
    db: AsyncSession,
    *,
    topic: str,
    page: int,
    per_page: int,
    token: str,
    fresh: bool,
) -> DiscoveryPageRead:
    query, search_meta = await resolve_topic_search(db, topic)
    page_read = await fetch_search_channel_page(
        db,
        channel="topic",
        query=query,
        sort="stars",
        page=page,
        per_page=clamp_per_page(per_page),
        token=token,
        fresh=fresh,
    )
    page_read = await with_page_translations(db, page_read)
    return page_read.model_copy(update={"search_meta": _topic_search_meta_to_read(search_meta)})
