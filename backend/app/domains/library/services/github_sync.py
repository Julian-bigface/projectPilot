"""GitHub 富化与 topics 同步。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domains.library.models.project import Project
from app.domains.library.models.tag import ProjectTag, Tag
from app.domains.library.rules import normalize_tag_name
from app.services.github_client import fetch_latest_release_tag, fetch_repository_json
from app.services.github_parse import parse_owner_repo
from app.services.settings_github import effective_github_token, get_github_token_row


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _parse_github_datetime(iso: str | None) -> datetime | None:
    if not iso or not isinstance(iso, str):
        return None
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None


def _apply_license_from_repo_data(project: Project, data: dict) -> None:
    lic = data.get("license")
    if isinstance(lic, dict):
        spdx = lic.get("spdx_id")
        name = lic.get("name")
        if isinstance(spdx, str) and spdx.strip() and spdx.strip() != "NOASSERTION":
            project.license = spdx.strip()
        elif isinstance(name, str) and name.strip():
            project.license = name.strip()


async def sync_project_tags_from_github_topics(
    db: AsyncSession,
    project_id: int,
    topic_names: list[str] | None,
    *,
    library_id: int,
) -> None:
    if not topic_names:
        return

    ordered_unique: list[str] = []
    for raw in topic_names:
        name = normalize_tag_name(raw)
        if not name or name in ordered_unique:
            continue
        ordered_unique.append(name)

    for name in ordered_unique:
        tag = (
            await db.execute(
                select(Tag).where(Tag.project_library_id == library_id, Tag.name == name)
            )
        ).scalar_one_or_none()
        if tag is None:
            tag = Tag(name=name, category_id=None, project_library_id=library_id)
            db.add(tag)
            await db.flush()

        existing = (
            await db.execute(
                select(ProjectTag).where(
                    ProjectTag.project_id == project_id,
                    ProjectTag.tag_id == tag.id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(ProjectTag(project_id=project_id, tag_id=tag.id))


async def try_enrich_project_from_github(
    db: AsyncSession, project: Project, *, stats_only: bool = False
) -> bool:
    token = effective_github_token(await get_github_token_row(db), settings.github_token)
    if not token:
        return False
    parsed = parse_owner_repo(project.full_name, project.github_url)
    if not parsed:
        return False
    owner, repo = parsed
    data = await fetch_repository_json(owner, repo, token)
    if not data:
        return False

    project.stars = int(data.get("stargazers_count") or 0)
    project.forks = int(data.get("forks") or 0)
    pushed = data.get("pushed_at")
    project.github_pushed_at = (
        _parse_github_datetime(pushed) if isinstance(pushed, str) else None
    )
    _apply_license_from_repo_data(project, data)
    project.github_release_tag = await fetch_latest_release_tag(owner, repo, token)

    if stats_only:
        project.updated_at = _utcnow()
        await db.commit()
        await db.refresh(project)
        return True

    full_name = data.get("full_name")
    if isinstance(full_name, str) and full_name.strip():
        project.full_name = full_name.strip()
    desc = data.get("description")
    project.description = desc if isinstance(desc, str) else None
    lang = data.get("language")
    project.language = lang if isinstance(lang, str) else None
    owner_obj = data.get("owner")
    if isinstance(owner_obj, dict):
        login = owner_obj.get("login")
        if isinstance(login, str) and login.strip():
            project.author = login.strip()
    topics_raw = data.get("topics")
    if isinstance(topics_raw, list):
        project.topics = [t for t in topics_raw if isinstance(t, str)]
    else:
        project.topics = []
    project.updated_at = _utcnow()
    await sync_project_tags_from_github_topics(
        db, project.id, project.topics, library_id=project.project_library_id
    )
    await db.commit()
    await db.refresh(project)
    return True
