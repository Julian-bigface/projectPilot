"""文件夹只读查询与 DTO 水合。"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.models.folder import Folder
from app.domains.library.models.tag import FolderTag, Tag
from app.domains.library.schemas.folder import FolderRead
from app.domains.library.schemas.project import TagBrief


async def load_tags_map_for_folders(
    db: AsyncSession, folder_ids: list[int]
) -> dict[int, list[TagBrief]]:
    if not folder_ids:
        return {}
    stmt = (
        select(FolderTag.folder_id, Tag.id, Tag.name, Tag.category_id)
        .join(Tag, FolderTag.tag_id == Tag.id)
        .where(FolderTag.folder_id.in_(folder_ids))
        .order_by(Tag.name.asc())
    )
    rows = (await db.execute(stmt)).all()
    mapped: dict[int, list[TagBrief]] = defaultdict(list)
    for fid, tid, name, cid in rows:
        mapped[fid].append(TagBrief(id=tid, name=name, category_id=cid))
    return dict(mapped)


async def folder_to_read(db: AsyncSession, folder: Folder) -> FolderRead:
    tags = (await load_tags_map_for_folders(db, [folder.id])).get(folder.id, [])
    return FolderRead.model_validate(folder).model_copy(update={"tags": tags})


async def folders_to_read(db: AsyncSession, folders: list[Folder]) -> list[FolderRead]:
    if not folders:
        return []
    tags = await load_tags_map_for_folders(db, [f.id for f in folders])
    return [
        FolderRead.model_validate(folder).model_copy(update={"tags": tags.get(folder.id, [])})
        for folder in folders
    ]


async def get_folder_in_library(
    db: AsyncSession, folder_id: int, library_id: int
) -> Folder | None:
    row = await db.get(Folder, folder_id)
    if row is None or row.project_library_id != library_id:
        return None
    return row


async def list_folders_flat(db: AsyncSession, library_id: int) -> list[Folder]:
    rows = (
        (
            await db.execute(
                select(Folder)
                .where(Folder.project_library_id == library_id)
                .order_by(
                    Folder.parent_id.asc(),
                    Folder.sort_order.asc(),
                    Folder.name.asc(),
                )
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


async def list_library_folders(db: AsyncSession, library_id: int) -> list[Folder]:
    rows = (
        (await db.execute(select(Folder).where(Folder.project_library_id == library_id)))
        .scalars()
        .all()
    )
    return list(rows)


async def list_active_library_projects(db: AsyncSession, library_id: int):
    from app.domains.library.models.project import Project

    rows = (
        (
            await db.execute(
                select(Project).where(
                    Project.deleted_at.is_(None),
                    Project.project_library_id == library_id,
                )
            )
        )
        .scalars()
        .all()
    )
    return list(rows)
