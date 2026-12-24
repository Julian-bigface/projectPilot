from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.database import AsyncSession, get_db
from app.domains.discovery.api.deps import optional_github_token, require_github_token
from app.domains.discovery.api.errors import http_error
from app.domains.discovery.exceptions import DiscoveryError
from app.domains.discovery.schemas.discovery import (
    DiscoveryEnrichRead,
    DiscoveryEnrichRequest,
    DiscoveryPageRead,
    TrendingRange,
)
from app.domains.discovery.services.channels import (
    load_hot_release_channel_page,
    load_most_popular_channel_page,
    load_topic_channel_page,
    load_trending_channel_page,
)
from app.domains.discovery.services.content import (
    fetch_discovery_repo_readme,
    fetch_discovery_repo_releases,
)
from app.domains.discovery.services.enrich import enrich_repos_from_request
from app.domains.library import ProjectReadmeRead, ProjectReleasesRead

router = APIRouter()


@router.get("/trending", response_model=DiscoveryPageRead)
async def discovery_trending(
    db: AsyncSession = Depends(get_db),
    range: TrendingRange = Query("weekly", alias="range"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    fresh: bool = Query(False, description="忽略 RSS 缓存，重新拉取 GitHubTrendingRSS"),
) -> DiscoveryPageRead:
    try:
        return await load_trending_channel_page(
            db,
            time_range=range,
            page=page,
            per_page=per_page,
            fresh=fresh,
        )
    except DiscoveryError as err:
        raise http_error(err) from err


@router.post("/repos/enrich", response_model=DiscoveryEnrichRead)
async def discovery_repos_enrich(
    body: DiscoveryEnrichRequest,
    db: AsyncSession = Depends(get_db),
    token: str | None = Depends(optional_github_token),
) -> DiscoveryEnrichRead:
    """并行补全趋势 RSS 条目的 language / topics 等（走 GitHub API + SQLite 仓库缓存）。"""
    return await enrich_repos_from_request(db, body, token)


@router.get("/repos/{owner}/{repo}/readme", response_model=ProjectReadmeRead)
async def discovery_repo_readme(
    owner: str,
    repo: str,
    db: AsyncSession = Depends(get_db),
    path: str | None = Query(None, description="仓库内 Markdown 相对路径"),
    fresh: bool = Query(False, description="预览态始终从 GitHub 拉取；保留参数与项目详情 API 一致"),
) -> ProjectReadmeRead:
    """发现预览：按 owner/repo 拉 README，不写入 projects 表。"""
    try:
        return await fetch_discovery_repo_readme(db, owner, repo, path=path, fresh=fresh)
    except DiscoveryError as err:
        raise http_error(err) from err


@router.get("/repos/{owner}/{repo}/releases", response_model=ProjectReleasesRead)
async def discovery_repo_releases(
    owner: str,
    repo: str,
    db: AsyncSession = Depends(get_db),
    fresh: bool = Query(False, description="预览态始终从 GitHub 拉取"),
) -> ProjectReleasesRead:
    """发现预览：按 owner/repo 拉 Releases，不写入 projects 表。"""
    try:
        return await fetch_discovery_repo_releases(db, owner, repo, fresh=fresh)
    except DiscoveryError as err:
        raise http_error(err) from err


@router.get("/hot-release", response_model=DiscoveryPageRead)
async def discovery_hot_release(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(require_github_token),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    fresh: bool = Query(False),
) -> DiscoveryPageRead:
    try:
        return await load_hot_release_channel_page(
            db, page=page, per_page=per_page, token=token, fresh=fresh
        )
    except DiscoveryError as err:
        raise http_error(err) from err


@router.get("/most-popular", response_model=DiscoveryPageRead)
async def discovery_most_popular(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(require_github_token),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    fresh: bool = Query(False),
) -> DiscoveryPageRead:
    try:
        return await load_most_popular_channel_page(
            db, page=page, per_page=per_page, token=token, fresh=fresh
        )
    except DiscoveryError as err:
        raise http_error(err) from err


@router.get("/topic", response_model=DiscoveryPageRead)
async def discovery_topic(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(require_github_token),
    topic: str = Query(..., min_length=1, max_length=128),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    fresh: bool = Query(False),
) -> DiscoveryPageRead:
    try:
        return await load_topic_channel_page(
            db, topic=topic, page=page, per_page=per_page, token=token, fresh=fresh
        )
    except DiscoveryError as err:
        raise http_error(err) from err
