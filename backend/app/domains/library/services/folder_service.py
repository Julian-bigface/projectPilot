"""文件夹写操作与树不变量。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.exceptions import FolderNotFound, ValidationError
from app.domains.library.models.folder import Folder
from app.domains.library.models.project import Project
from app.domains.library.models.tag import FolderTag, Tag
from app.domains.library.queries.folder_queries import (
    collect_parent_chain,
    collect_subtree_folder_ids_postorder,
    folder_to_read,
    folders_to_read,
    get_folder_in_library,
    list_folders_flat,
    list_sibling_folders,
    next_sort_order,
)
from app.domains.library.rules import (
    blank_to_none,
    consecutive_sort_orders,
    is_complete_reorder,
    would_create_folder_cycle,
)
from app.domains.library.schemas.folder import FolderCreate, FolderRead, FolderReorder, FolderUpdate

_TAG_IDS_OMIT = object()


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def require_folder(db: AsyncSession, folder_id: int, library_id: int) -> Folder:
    folder = await get_folder_in_library(db, folder_id, library_id)
    if folder is None:
        raise FolderNotFound()
    return folder


async def list_folders_read(db: AsyncSession, library_id: int) -> list[FolderRead]:
    return await folders_to_read(db, await list_folders_flat(db, library_id))


async def hydrate_folder(db: AsyncSession, folder: Folder) -> FolderRead:
    return await folder_to_read(db, folder)


async def hydrate_folders(db: AsyncSession, folders: list[Folder]) -> list[FolderRead]:
    return await folders_to_read(db, folders)


async def sync_folder_tags(
    db: AsyncSession, folder_id: int, tag_ids: list[int], library_id: int
) -> None:
    ordered = list(dict.fromkeys(tag_ids))
    if ordered:
        found = set(
            (
                await db.execute(
                    select(Tag.id).where(Tag.id.in_(ordered), Tag.project_library_id == library_id)
                )
            )
            .scalars()
            .all()
        )
        if found != set(ordered):
            raise ValidationError("tag_ids 包含不存在的标签")
    await db.execute(delete(FolderTag).where(FolderTag.folder_id == folder_id))
    for tag_id in ordered:
        db.add(FolderTag(folder_id=folder_id, tag_id=tag_id))


async def normalize_siblings(
    db: AsyncSession,
    parent_id: int | None,
    library_id: int,
    *,
    exclude_folder_id: int | None = None,
) -> None:
    rows = await list_sibling_folders(
        db, parent_id, library_id, exclude_folder_id=exclude_folder_id
    )
    sort_map = consecutive_sort_orders([row.id for row in rows])
    for row in rows:
        row.sort_order = sort_map[row.id]


async def reorder_folders(
    db: AsyncSession, library_id: int, body: FolderReorder
) -> list[Folder]:
    expected = await list_sibling_folders(db, body.parent_id, library_id)
    expected_ids = {folder.id for folder in expected}
    if not is_complete_reorder(expected_ids, body.ordered_ids):
        raise ValidationError("ordered_ids 必须与当前父级下的子文件夹完全一致（各出现一次）")
    by_id = {folder.id: folder for folder in expected}
    sort_map = consecutive_sort_orders(body.ordered_ids)
    for folder_id, order in sort_map.items():
        by_id[folder_id].sort_order = order
    await db.commit()
    return [by_id[folder_id] for folder_id in body.ordered_ids]


async def create_folder(db: AsyncSession, library_id: int, body: FolderCreate) -> Folder:
    if body.parent_id is not None:
        parent = await get_folder_in_library(db, body.parent_id, library_id)
        if parent is None:
            raise ValidationError("parent_id 不存在")
    folder = Folder(
        project_library_id=library_id,
        parent_id=body.parent_id,
        name=body.name.strip(),
        sort_order=await next_sort_order(db, body.parent_id, library_id),
    )
    db.add(folder)
    await db.commit()
    await db.refresh(folder)
    return folder


async def update_folder(
    db: AsyncSession, library_id: int, folder_id: int, body: FolderUpdate
) -> Folder:
    folder = await require_folder(db, folder_id, library_id)
    payload = body.model_dump(exclude_unset=True)
    tag_ids_update = payload.pop("tag_ids", _TAG_IDS_OMIT)

    if tag_ids_update is not _TAG_IDS_OMIT:
        if not isinstance(tag_ids_update, list):
            raise ValidationError("tag_ids 须为整数数组")
        await sync_folder_tags(db, folder_id, [int(x) for x in tag_ids_update], library_id)

    if "parent_id" in payload:
        new_parent = payload["parent_id"]
        if new_parent == folder_id:
            raise ValidationError("不能将文件夹设为自己的子级")
        if new_parent is not None:
            parent = await get_folder_in_library(db, new_parent, library_id)
            if parent is None:
                raise ValidationError("parent_id 不存在")
            parent_chain = await collect_parent_chain(db, new_parent, library_id)
            if would_create_folder_cycle(folder_id, parent_chain):
                raise ValidationError("不能将文件夹移动到其子文件夹下")
        if new_parent != folder.parent_id:
            await normalize_siblings(
                db, folder.parent_id, library_id, exclude_folder_id=folder.id
            )
            folder.parent_id = new_parent
            folder.sort_order = await next_sort_order(db, new_parent, library_id)

    if "name" in payload and payload["name"] is not None:
        folder.name = payload["name"].strip()

    if "description" in payload:
        folder.description = blank_to_none(payload["description"])

    await db.commit()
    await db.refresh(folder)
    return folder


async def delete_folder_subtree(db: AsyncSession, library_id: int, folder_id: int) -> None:
    folder = await require_folder(db, folder_id, library_id)
    parent_id = folder.parent_id
    subtree = await collect_subtree_folder_ids_postorder(db, folder_id)
    now = _utcnow()

    # 先解除项目对文件夹的引用，再按后序删除，避免 parent_id RESTRICT。
    await db.execute(
        update(Project)
        .where(Project.folder_id.in_(subtree), Project.deleted_at.is_(None))
        .values(deleted_at=now, updated_at=now, folder_id=None)
    )
    await db.execute(
        update(Project).where(Project.folder_id.in_(subtree)).values(folder_id=None)
    )

    for fid in subtree:
        row = await db.get(Folder, fid)
        if row is not None:
            await db.delete(row)
            await db.flush()

    await normalize_siblings(db, parent_id, library_id)
    await db.commit()
