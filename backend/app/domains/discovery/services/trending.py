from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.exceptions import UpstreamError
from app.domains.discovery.queries.cache import (
    TRENDING_FEED_TTL,
    get_feed_cache,
    get_feed_cache_entry,
    set_feed_cache,
    trending_feed_cache_key,
)
from app.domains.discovery.rules import (
    apply_trending_deltas,
    compute_trending_deltas,
    parse_trending_rss_xml,
    trending_rss_url,
)
from app.domains.discovery.schemas.discovery import (
    DiscoveryPageRead,
    DiscoveryRepoRead,
    TrendingRange,
)
from app.domains.discovery.services.history import record_trending_history
from app.domains.discovery.services.snapshot import load_feed_snapshot, rotate_feed_snapshot


def _upstream_detail(prefix: str, err: BaseException) -> str:
    message = str(err).strip()
    if message:
        return f"{prefix}：{message}"
    return f"{prefix}（{err.__class__.__name__}）"


async def fetch_trending_rss_xml(time_range: TrendingRange) -> str:
    url = trending_rss_url(time_range)
    headers = {"Accept": "application/rss+xml, application/xml, text/xml"}
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url, headers=headers)
            break
        except httpx.RequestError:
            if attempt == 0:
                continue
            raise
    if response.status_code != 200:
        raise httpx.HTTPStatusError(
            f"RSS fetch failed: HTTP {response.status_code}",
            request=response.request,
            response=response,
        )
    return response.text


async def load_trending_feed(
    db: AsyncSession,
    time_range: TrendingRange,
    *,
    fresh: bool = False,
) -> list[DiscoveryRepoRead]:
    cache_key = trending_feed_cache_key(time_range)
    if not fresh:
        cached = await get_feed_cache(db, cache_key, TRENDING_FEED_TTL)
        if cached is not None:
            return cached

    try:
        xml_text = await fetch_trending_rss_xml(time_range)
        all_items = parse_trending_rss_xml(xml_text)
    except (httpx.HTTPError, ET.ParseError):
        # 普通打开时网络抖动：有过期缓存就先用旧榜，避免整页 500。
        if not fresh:
            stale = await get_feed_cache_entry(db, cache_key)
            if stale is not None and stale[0]:
                return stale[0]
        raise

    await rotate_feed_snapshot(db, cache_key)
    await set_feed_cache(db, cache_key, all_items)
    await record_trending_history(db, time_range, all_items)
    return all_items


async def fetch_trending_page(
    db: AsyncSession,
    *,
    time_range: TrendingRange,
    page: int,
    per_page: int,
    fresh: bool = False,
) -> DiscoveryPageRead:
    cache_key = trending_feed_cache_key(time_range)
    try:
        all_items = await load_trending_feed(db, time_range, fresh=fresh)
    except httpx.HTTPStatusError as err:
        raise UpstreamError(_upstream_detail("无法拉取趋势 RSS", err)) from err
    except httpx.RequestError as err:
        raise UpstreamError(_upstream_detail("无法连接趋势 RSS", err)) from err
    except ET.ParseError as err:
        raise UpstreamError(_upstream_detail("趋势 RSS 解析失败", err)) from err

    total = len(all_items)
    start = (page - 1) * per_page
    end = start + per_page
    page_items = all_items[start:end]

    baseline_at: datetime | None = None
    snapshot = await load_feed_snapshot(db, cache_key)
    if snapshot is not None:
        previous_entries, baseline_at = snapshot
        deltas = compute_trending_deltas(all_items, previous_entries)
        page_items = apply_trending_deltas(page_items, deltas)

    return DiscoveryPageRead(
        items=page_items,
        page=page,
        per_page=per_page,
        has_more=end < total,
        total_count=total,
        fetched_at=datetime.now(UTC),
        source="rss",
        baseline_at=baseline_at,
    )
