"""项目库写操作。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.exceptions import ValidationError
from app.domains.library.models.folder import Folder
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.models.project import Project
from app.domains.library.models.tag import Tag, TagCategory
from app.domains.library.queries.folder_queries import (
    collect_subtree_folder_ids_postorder,
    list_library_folder_ids,
    list_root_folder_ids,
)
from app.domains.library.queries.library_queries import (
    get_library_tree as query_library_tree,
)
from app.domains.library.queries.library_queries import (
    list_project_libraries as query_project_libraries,
)
from app.domains.library.queries.library_queries import (
    project_libraries_to_read,
    project_library_to_read,
)
from app.domains.library.rules import blank_to_none, next_sort_order_from_max
from app.domains.library.schemas.library import LibraryTreeResponse
from app.domains.library.schemas.project_library import (
    ProjectLibraryCreate,
    ProjectLibraryRead,
    ProjectLibraryUpdate,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def list_libraries_read(db: AsyncSession) -> list[ProjectLibraryRead]:
    return await project_libraries_to_read(db, await query_project_libraries(db))


async def hydrate_library(db: AsyncSession, row: ProjectLibrary) -> ProjectLibraryRead:
    return await project_library_to_read(db, row)


async def get_tree_read(db: AsyncSession, library_id: int) -> LibraryTreeResponse:
    return await query_library_tree(db, library_id)


async def create_library(db: AsyncSession, body: ProjectLibraryCreate) -> ProjectLibrary:
    name = body.name.strip()
    if not name:
        raise ValidationError("名称不能为空")
    max_order = await db.scalar(select(func.max(ProjectLibrary.sort_order)))
    sort_order = next_sort_order_from_max(max_order)
    row = ProjectLibrary(
        name=name, description=blank_to_none(body.description), sort_order=sort_order
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def update_library(
    db: AsyncSession, library: ProjectLibrary, body: ProjectLibraryUpdate
) -> ProjectLibrary:
    payload = body.model_dump(exclude_unset=True)
    if "name" in payload and payload["name"] is not None:
        name = payload["name"].strip()
        if not name:
            raise ValidationError("名称不能为空")
        library.name = name
    if "description" in payload:
        library.description = blank_to_none(payload["description"])
    if "is_pinned" in payload and payload["is_pinned"] is not None:
        library.is_pinned = payload["is_pinned"]
    if "sort_order" in payload and payload["sort_order"] is not None:
        library.sort_order = payload["sort_order"]
    library.updated_at = _utcnow()
    await db.commit()
    await db.refresh(library)
    return library


async def delete_library_cascade(db: AsyncSession, library: ProjectLibrary) -> None:
    library_id = library.id
    await db.execute(delete(Project).where(Project.project_library_id == library_id))

    ordered: list[int] = []
    for root_id in await list_root_folder_ids(db, library_id):
        ordered.extend(await collect_subtree_folder_ids_postorder(db, root_id))
    # 兜底：若存在 parent 指向库外或环，仍按后序清掉剩余文件夹。
    remaining = await list_library_folder_ids(db, library_id)
    for folder_id in remaining:
        if folder_id not in ordered:
            ordered.extend(await collect_subtree_folder_ids_postorder(db, folder_id))

    seen: set[int] = set()
    for folder_id in ordered:
        if folder_id in seen:
            continue
        seen.add(folder_id)
        await db.execute(
            update(Folder).where(Folder.parent_id == folder_id).values(parent_id=None)
        )
        row = await db.get(Folder, folder_id)
        if row is not None:
            await db.delete(row)
            await db.flush()

    await db.execute(delete(Tag).where(Tag.project_library_id == library_id))
    await db.execute(delete(TagCategory).where(TagCategory.project_library_id == library_id))
    await db.delete(library)
    await db.commit()


async def get_or_create_default_library(db: AsyncSession) -> int:
    row = await db.scalar(select(ProjectLibrary.id).order_by(ProjectLibrary.id.asc()).limit(1))
    if row is None:
        library = ProjectLibrary(name="默认项目库", is_pinned=True)
        db.add(library)
        await db.flush()
        return int(library.id)
    return int(row)
