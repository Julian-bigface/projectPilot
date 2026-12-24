"""项目写操作与生命周期。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.exceptions import ConflictError, ProjectNotFound, ValidationError
from app.domains.library.models.folder import Folder
from app.domains.library.models.project import Project
from app.domains.library.models.tag import ProjectTag, Tag
from app.domains.library.queries.folder_queries import get_folder_in_library
from app.domains.library.queries.project_queries import (
    list_projects as query_projects,
)
from app.domains.library.queries.project_queries import (
    project_to_read,
    projects_to_read,
)
from app.domains.library.rules import is_valid_project_state
from app.domains.library.schemas.project import (
    PROJECT_STATES,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
)
from app.domains.library.services.github_sync import (
    sync_project_tags_from_github_topics,
    try_enrich_project_from_github,
)

_TAG_IDS_OMIT = object()


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def ensure_folder_in_library(
    db: AsyncSession, folder_id: int | None, library_id: int | None
) -> None:
    if folder_id is None:
        return
    if library_id is not None:
        folder = await get_folder_in_library(db, folder_id, library_id)
        if folder is None:
            raise ValidationError("folder_id 不存在")
        return
    folder = await db.get(Folder, folder_id)
    if folder is None:
        raise ValidationError("folder_id 不存在")


async def sync_project_tags(
    db: AsyncSession, project_id: int, tag_ids: list[int], library_id: int | None = None
) -> None:
    ordered = list(dict.fromkeys(tag_ids))
    if ordered:
        stmt = select(Tag.id).where(Tag.id.in_(ordered))
        if library_id is not None:
            stmt = stmt.where(Tag.project_library_id == library_id)
        found = set((await db.execute(stmt)).scalars().all())
        if found != set(ordered):
            raise ValidationError("tag_ids 包含不存在的标签")
    await db.execute(delete(ProjectTag).where(ProjectTag.project_id == project_id))
    for tag_id in ordered:
        db.add(ProjectTag(project_id=project_id, tag_id=tag_id))


def _require_active(project: Project | None) -> Project:
    if project is None or project.deleted_at is not None:
        raise ProjectNotFound()
    return project


async def get_active_project(db: AsyncSession, project_id: int) -> Project:
    return _require_active(await db.get(Project, project_id))


async def hydrate_project(db: AsyncSession, project: Project) -> ProjectRead:
    return await project_to_read(db, project)


async def list_projects_read(
    db: AsyncSession,
    *,
    library_id: int | None,
    state: str | None,
    missing_tags: bool,
    deleted_only: bool,
    full_name: str | None,
    start: int,
    end: int | None,
) -> tuple[list[ProjectRead], int]:
    rows, total = await query_projects(
        db,
        library_id=library_id,
        state=state,
        missing_tags=missing_tags,
        deleted_only=deleted_only,
        full_name=full_name,
        start=start,
        end=end,
    )
    return await projects_to_read(db, rows), total


async def create_project(db: AsyncSession, library_id: int, body: ProjectCreate) -> Project:
    await ensure_folder_in_library(db, body.folder_id, library_id)
    if not is_valid_project_state(body.state):
        raise ValidationError(f"state 须为: {', '.join(PROJECT_STATES)}")
    now = _utcnow()
    project = Project(
        project_library_id=library_id,
        github_url=body.github_url.strip(),
        name=body.name.strip(),
        full_name=body.full_name.strip(),
        folder_id=body.folder_id,
        description=body.description,
        stars=body.stars,
        language=body.language,
        author=body.author,
        license=body.license,
        ai_summary=body.ai_summary,
        deploy_methods=body.deploy_methods,
        state=body.state,
        state_changed_at=now if body.state != "未体验" else None,
        created_at=now,
        updated_at=now,
    )
    db.add(project)
    try:
        await db.commit()
    except IntegrityError as err:
        await db.rollback()
        raise ConflictError("数据约束冲突（例如 folder_id 无效）") from err
    await db.refresh(project)
    enriched = await try_enrich_project_from_github(db, project)
    await db.refresh(project)
    if not enriched and body.topics:
        await sync_project_tags_from_github_topics(
            db, project.id, list(body.topics), library_id=library_id
        )
        await db.commit()
        await db.refresh(project)
    return project


def _apply_updates(project: Project, data: ProjectUpdate) -> None:
    payload = data.model_dump(exclude_unset=True)
    state_before = project.state
    for key, value in payload.items():
        setattr(project, key, value)
    if "state" in payload and payload["state"] != state_before:
        project.state_changed_at = _utcnow()
    project.updated_at = _utcnow()


async def update_project(db: AsyncSession, project_id: int, body: ProjectUpdate) -> Project:
    project = await get_active_project(db, project_id)
    payload = body.model_dump(exclude_unset=True)
    tag_ids_update = payload.pop("tag_ids", _TAG_IDS_OMIT)

    if "folder_id" in payload:
        await ensure_folder_in_library(db, payload["folder_id"], project.project_library_id)

    if tag_ids_update is not _TAG_IDS_OMIT:
        if not isinstance(tag_ids_update, list):
            raise ValidationError("tag_ids 须为整数数组")
        await sync_project_tags(
            db, project_id, [int(x) for x in tag_ids_update], project.project_library_id
        )

    if payload:
        _apply_updates(project, ProjectUpdate(**payload))

    try:
        await db.commit()
    except IntegrityError as err:
        await db.rollback()
        raise ConflictError("数据约束冲突（例如 folder_id 无效）") from err
    await db.refresh(project)
    return project


async def soft_delete_project(db: AsyncSession, project_id: int) -> Project:
    project = await get_active_project(db, project_id)
    project.deleted_at = _utcnow()
    project.updated_at = _utcnow()
    await db.commit()
    await db.refresh(project)
    return project


async def restore_project(db: AsyncSession, project_id: int) -> Project:
    project = await db.get(Project, project_id)
    if project is None or project.deleted_at is None:
        raise ProjectNotFound()
    project.deleted_at = None
    project.updated_at = _utcnow()
    await db.commit()
    await db.refresh(project)
    return project


async def purge_deleted_project(db: AsyncSession, project_id: int) -> None:
    project = await db.get(Project, project_id)
    if project is None:
        raise ProjectNotFound()
    if project.deleted_at is None:
        raise ValidationError("仅可彻底删除回收站中的项目；请先在资料库将项目移入回收站。")
    await db.delete(project)
    await db.commit()


async def uncollect_project(db: AsyncSession, project_id: int) -> None:
    project = await get_active_project(db, project_id)
    await db.delete(project)
    await db.commit()


async def refresh_project_github(
    db: AsyncSession, project_id: int, *, stats_only: bool
) -> Project:
    project = await get_active_project(db, project_id)
    ok = await try_enrich_project_from_github(db, project, stats_only=stats_only)
    if not ok:
        from app.domains.library.exceptions import DependencyError

        raise DependencyError(
            "无法从 GitHub 更新：请配置 Token，或确认仓库为 github.com 且 "
            "full_name / 链接可解析为 owner/repo。"
        )
    return project
