"""项目只读查询与 DTO 水合。"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.models.folder import Folder
from app.domains.library.models.project import Project
from app.domains.library.models.tag import ProjectTag, Tag
from app.domains.library.schemas.project import PROJECT_STATES, ProjectRead, TagBrief


async def load_tags_map_for_projects(
    db: AsyncSession, project_ids: list[int]
) -> dict[int, list[TagBrief]]:
    if not project_ids:
        return {}
    stmt = (
        select(ProjectTag.project_id, Tag.id, Tag.name, Tag.category_id)
        .join(Tag, ProjectTag.tag_id == Tag.id)
        .where(ProjectTag.project_id.in_(project_ids))
        .order_by(Tag.name.asc())
    )
    rows = (await db.execute(stmt)).all()
    mapped: dict[int, list[TagBrief]] = defaultdict(list)
    for pid, tid, name, cid in rows:
        mapped[pid].append(TagBrief(id=tid, name=name, category_id=cid))
    return dict(mapped)


def project_read_with_folder_name(
    project: Project,
    folder_name: str | None,
    tags: list[TagBrief] | None = None,
) -> ProjectRead:
    tag_list = tags if tags is not None else []
    return ProjectRead.model_validate(project).model_copy(
        update={"folder_name": folder_name, "tags": tag_list}
    )


async def project_to_read(db: AsyncSession, project: Project) -> ProjectRead:
    folder_name: str | None = None
    if project.folder_id is not None:
        folder = await db.get(Folder, project.folder_id)
        folder_name = folder.name if folder is not None else None
    tags = (await load_tags_map_for_projects(db, [project.id])).get(project.id, [])
    return ProjectRead.model_validate(project).model_copy(
        update={"folder_name": folder_name, "tags": tags}
    )


async def projects_to_read(db: AsyncSession, projects: list[Project]) -> list[ProjectRead]:
    if not projects:
        return []
    tmap = await load_tags_map_for_projects(db, [p.id for p in projects])
    ids = {p.folder_id for p in projects if p.folder_id is not None}
    id_to_name: dict[int, str] = {}
    if ids:
        rows = (await db.execute(select(Folder).where(Folder.id.in_(ids)))).scalars().all()
        id_to_name = {f.id: f.name for f in rows}

    out: list[ProjectRead] = []
    for project in projects:
        folder_name = id_to_name.get(project.folder_id) if project.folder_id is not None else None
        out.append(
            ProjectRead.model_validate(project).model_copy(
                update={"folder_name": folder_name, "tags": tmap.get(project.id, [])}
            )
        )
    return out


async def get_project_row(db: AsyncSession, project_id: int) -> Project | None:
    return await db.get(Project, project_id)


async def list_projects(
    db: AsyncSession,
    *,
    library_id: int | None,
    state: str | None,
    missing_tags: bool,
    deleted_only: bool,
    full_name: str | None,
    start: int,
    end: int | None,
) -> tuple[list[Project], int]:
    count_stmt = select(func.count()).select_from(Project)
    list_stmt = select(Project).order_by(Project.updated_at.desc())

    if library_id is not None:
        count_stmt = count_stmt.where(Project.project_library_id == library_id)
        list_stmt = list_stmt.where(Project.project_library_id == library_id)

    if deleted_only:
        count_stmt = count_stmt.where(Project.deleted_at.isnot(None))
        list_stmt = list_stmt.where(Project.deleted_at.isnot(None))
    else:
        count_stmt = count_stmt.where(Project.deleted_at.is_(None))
        list_stmt = list_stmt.where(Project.deleted_at.is_(None))
        if missing_tags:
            no_tag = ~exists().where(ProjectTag.project_id == Project.id)
            count_stmt = count_stmt.where(no_tag)
            list_stmt = list_stmt.where(no_tag)

    if state is not None:
        if state not in PROJECT_STATES:
            raise ValueError(f"state 须为: {', '.join(PROJECT_STATES)}")
        count_stmt = count_stmt.where(Project.state == state)
        list_stmt = list_stmt.where(Project.state == state)

    if full_name is not None and full_name.strip():
        name = full_name.strip()
        count_stmt = count_stmt.where(Project.full_name == name)
        list_stmt = list_stmt.where(Project.full_name == name)

    total = int(await db.scalar(count_stmt) or 0)
    page_end = end if end is not None else start + 10
    limit = max(0, min(page_end - start, 500))
    rows = (await db.execute(list_stmt.offset(start).limit(limit))).scalars().all()
    return list(rows), total
