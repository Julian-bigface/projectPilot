from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.queries.cache import get_repo_cache, set_repo_cache_batch
from app.domains.discovery.rules import (
    merge_enriched,
    needs_github_enrich,
    repo_from_github_json,
    repo_from_rss_stub,
)
from app.domains.discovery.schemas.discovery import (
    DiscoveryEnrichRead,
    DiscoveryEnrichRequest,
    DiscoveryRepoRead,
)
from app.domains.discovery.services.translations import attach_description_translations
from app.services.github_client import github_auth_headers

_ENRICH_CONCURRENCY = 10
_GITHUB_TIMEOUT = httpx.Timeout(25.0)


async def _fetch_github_repo(
    client: httpx.AsyncClient,
    base: DiscoveryRepoRead,
    token: str,
) -> DiscoveryRepoRead | None:
    parts = base.full_name.split("/", 1)
    if len(parts) != 2:
        return None
    owner, repo = parts
    headers = github_auth_headers(token)
    try:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=headers,
        )
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    try:
        data = response.json()
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, dict):
        return None
    return repo_from_github_json(data, rank=base.rank)


async def _resolve_from_cache_or_base(
    db: AsyncSession,
    item: DiscoveryRepoRead,
    token: str | None,
) -> tuple[DiscoveryRepoRead, bool]:
    """返回 (当前最佳条目, 是否仍需 GitHub)。"""
    cached = await get_repo_cache(db, item.full_name)
    if cached:
        merged = merge_enriched(item, cached)
        if not needs_github_enrich(merged):
            return merged, False
        if not token:
            return merged, False
        return merged, True

    if not needs_github_enrich(item):
        return item, False
    if not token:
        return item, False
    return item, True


async def enrich_discovery_repos(
    db: AsyncSession,
    items: list[DiscoveryRepoRead],
    token: str | None,
) -> list[DiscoveryRepoRead]:
    if not items:
        return []

    resolved: list[DiscoveryRepoRead | None] = [None] * len(items)
    github_jobs: list[tuple[int, DiscoveryRepoRead]] = []

    for index, item in enumerate(items):
        current, needs_github = await _resolve_from_cache_or_base(db, item, token)
        if not needs_github:
            resolved[index] = current
        else:
            github_jobs.append((index, current))

    if github_jobs and token:
        sem = asyncio.Semaphore(_ENRICH_CONCURRENCY)
        async with httpx.AsyncClient(timeout=_GITHUB_TIMEOUT) as client:

            async def run_job(index: int, base: DiscoveryRepoRead) -> tuple[int, DiscoveryRepoRead]:
                async with sem:
                    enriched = await _fetch_github_repo(client, base, token)
                if enriched:
                    return index, merge_enriched(base, enriched)
                return index, base

            github_results = await asyncio.gather(
                *[run_job(index, base) for index, base in github_jobs]
            )
        for index, merged in github_results:
            resolved[index] = merged

    final = [row if row is not None else items[i] for i, row in enumerate(resolved)]

    if token:
        to_cache = [r for r in final if r.language and r.stars > 0]
        if to_cache:
            await set_repo_cache_batch(db, to_cache)

    return final


async def enrich_discovery_repos_by_name(
    db: AsyncSession,
    entries: list[tuple[str, int]],
    stubs: dict[str, DiscoveryRepoRead],
    token: str | None,
) -> list[DiscoveryRepoRead]:
    """按 full_name + rank 补全；stubs 提供 RSS 基础字段。"""
    items: list[DiscoveryRepoRead] = []
    for full_name, rank in entries:
        stub = stubs.get(full_name)
        if stub:
            items.append(stub.model_copy(update={"rank": rank}))
        else:
            owner, _, repo_name = full_name.partition("/")
            items.append(
                DiscoveryRepoRead(
                    rank=rank,
                    full_name=full_name,
                    name=repo_name or full_name,
                    github_url=f"https://github.com/{full_name}",
                    html_url=f"https://github.com/{full_name}",
                    owner_login=owner or None,
                    owner_avatar_url=f"https://github.com/{owner}.png" if owner else None,
                )
            )
    return await enrich_discovery_repos(db, items, token)


async def enrich_repos_from_request(
    db: AsyncSession,
    body: DiscoveryEnrichRequest,
    token: str | None,
) -> DiscoveryEnrichRead:
    stubs: dict[str, DiscoveryRepoRead] = {}
    entries: list[tuple[str, int]] = []
    for entry in body.items:
        fn = entry.full_name.strip()
        entries.append((fn, entry.rank))
        html_url = entry.html_url or f"https://github.com/{fn}"
        stubs[fn] = repo_from_rss_stub(
            rank=entry.rank,
            full_name=fn,
            html_url=html_url,
            description=entry.description,
            stars=entry.stars,
            forks=entry.forks,
        )
        if entry.name:
            stubs[fn] = stubs[fn].model_copy(update={"name": entry.name})

    enriched = await enrich_discovery_repos_by_name(db, entries, stubs, token)
    enriched = await attach_description_translations(db, enriched)
    return DiscoveryEnrichRead(items=enriched, fetched_at=datetime.now(UTC))
