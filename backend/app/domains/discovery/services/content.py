"""发现预览：按 owner/repo 从 GitHub 拉 README / Releases（不写入 projects 表）。

默认 README 与 Releases 缓存在 discovery_repo_content；指定 path 的文稿始终实时拉取。
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domains.discovery.exceptions import DependencyError, ValidationError
from app.domains.discovery.queries.cache import utcnow
from app.domains.discovery.queries.content import load_repo_content, save_repo_content
from app.domains.library import (
    GITHUB_FAILED_DETAIL,
    ProjectReadmeRead,
    ProjectReleaseRead,
    ProjectReleasesRead,
    map_release_item,
)
from app.services.github_client import (
    fetch_readme_from_github,
    fetch_releases,
    fetch_repo_file_raw,
)
from app.services.readme_path import normalize_repo_markdown_path
from app.services.settings_github import effective_github_token, get_github_token_row


async def _resolve_github_token(db: AsyncSession) -> str:
    token = effective_github_token(await get_github_token_row(db), settings.github_token)
    if not token:
        raise DependencyError(GITHUB_FAILED_DETAIL)
    return token


def _validate_owner_repo(owner: str, repo: str) -> tuple[str, str]:
    o = owner.strip()
    r = repo.strip()
    if not o or not r:
        raise ValidationError("owner 与 repo 不能为空")
    return o, r


def _content_key(owner: str, repo: str) -> str:
    return f"{owner}/{repo}".lower()


async def fetch_discovery_repo_readme(
    db: AsyncSession,
    owner: str,
    repo: str,
    *,
    path: str | None = None,
    fresh: bool = False,
) -> ProjectReadmeRead:
    o, r = _validate_owner_repo(owner, repo)

    normalized: str | None = None
    if path is not None and path.strip():
        normalized = normalize_repo_markdown_path(path)

    if normalized is not None:
        token = await _resolve_github_token(db)
        content = await fetch_repo_file_raw(o, r, token, normalized)
        if content is None:
            raise DependencyError(
                f"无法获取文件 {normalized}：请确认路径存在且为 Markdown 文件。"
            )
        return ProjectReadmeRead(
            content=content,
            source="github",
            path=normalized,
            is_default=False,
        )

    key = _content_key(o, r)
    if not fresh:
        cached = await load_repo_content(db, key, "readme")
        if cached is not None:
            payload_json, fetched_at = cached
            read = ProjectReadmeRead.model_validate_json(payload_json)
            return read.model_copy(update={"source": "cache", "cached_at": fetched_at})

    token = await _resolve_github_token(db)
    live = await fetch_readme_from_github(o, r, token)
    if live is None:
        raise DependencyError(GITHUB_FAILED_DETAIL)

    now = utcnow()
    read = ProjectReadmeRead(
        content=live.content,
        source="github",
        path=live.path,
        is_default=True,
        cached_at=now,
        github_sha=live.sha,
        content_changed=False,
    )
    await save_repo_content(db, key, "readme", read.model_dump_json(), now)
    return read


async def fetch_discovery_repo_releases(
    db: AsyncSession,
    owner: str,
    repo: str,
    *,
    fresh: bool = False,
) -> ProjectReleasesRead:
    o, r = _validate_owner_repo(owner, repo)
    key = _content_key(o, r)
    if not fresh:
        cached = await load_repo_content(db, key, "releases")
        if cached is not None:
            payload_json, fetched_at = cached
            read = ProjectReleasesRead.model_validate_json(payload_json)
            return read.model_copy(update={"source": "cache", "cached_at": fetched_at})

    token = await _resolve_github_token(db)
    raw_list = await fetch_releases(o, r, token)
    items: list[ProjectReleaseRead] = []
    for raw in raw_list:
        mapped = map_release_item(raw)
        if mapped is not None:
            items.append(mapped)

    now = utcnow()
    read = ProjectReleasesRead(
        items=items,
        source="github",
        cached_at=now,
        content_changed=False,
    )
    # fetch_releases 失败也返回空列表，空结果不缓存，避免把网络错误记成“无 Release”
    if items:
        await save_repo_content(db, key, "releases", read.model_dump_json(), now)
    return read
