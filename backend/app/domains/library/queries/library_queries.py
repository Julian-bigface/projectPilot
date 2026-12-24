"""项目库只读查询。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.models.library import ProjectLibrary
from app.domains.library.models.project import Project
from app.domains.library.queries.folder_queries import (
    list_active_library_projects,
    list_library_folders,
    load_tags_map_for_folders,
)
from app.domains.library.queries.project_queries import (
    load_tags_map_for_projects,
    project_read_with_folder_name,
)
from app.domains.library.rules import build_folder_tree
from app.domains.library.schemas.library import LibraryTreeResponse
from app.domains.library.schemas.project_library import ProjectLibraryRead


async def project_libraries_to_read(
    db: AsyncSession, rows: list[ProjectLibrary]
) -> list[ProjectLibraryRead]:
    if not rows:
        return []
    ids = [r.id for r in rows]
    counts_stmt = (
        select(Project.project_library_id, func.count(Project.id))
        .where(Project.project_library_id.in_(ids), Project.deleted_at.is_(None))
        .group_by(Project.project_library_id)
    )
    count_map = {int(lid): int(c) for lid, c in (await db.execute(counts_stmt)).all()}
    return [
        ProjectLibraryRead(
            id=row.id,
            name=row.name,
            description=row.description,
            is_pinned=row.is_pinned,
            sort_order=row.sort_order,
            project_count=count_map.get(row.id, 0),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


async def project_library_to_read(db: AsyncSession, row: ProjectLibrary) -> ProjectLibraryRead:
    return (await project_libraries_to_read(db, [row]))[0]


async def list_project_libraries(db: AsyncSession) -> list[ProjectLibrary]:
    rows = (
        (
            await db.execute(
                select(ProjectLibrary).order_by(
                    ProjectLibrary.is_pinned.desc(),
                    ProjectLibrary.sort_order.asc(),
                    ProjectLibrary.name.asc(),
                )
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


async def get_library_tree(db: AsyncSession, library_id: int) -> LibraryTreeResponse:
    folders = await list_library_folders(db, library_id)
    projects = await list_active_library_projects(db, library_id)
    orphans = [p for p in projects if p.folder_id is None]
    orphans.sort(key=lambda p: p.updated_at, reverse=True)
    project_tag_map = await load_tags_map_for_projects(db, [p.id for p in projects])
    folder_tag_map = await load_tags_map_for_folders(db, [f.id for f in folders])
    roots = build_folder_tree(
        folders,
        projects,
        None,
        project_tag_map,
        folder_tag_map,
        project_read_with_folder_name,
    )
    return LibraryTreeResponse(
        folders=roots,
        orphan_projects=[
            project_read_with_folder_name(p, None, project_tag_map.get(p.id, []))
            for p in orphans
        ],
    )
