"""文件夹写操作与树不变量。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.exceptions import FolderNotFound, ValidationError
from app.domains.library.models.folder import Folder
from app.domains.library.models.project import Project
from app.domains.library.models.tag import FolderTag, Tag
from app.domains.library.queries.folder_queries import get_folder_in_library
from app.domains.library.rules import blank_to_none
from app.domains.library.schemas.folder import FolderCreate, FolderReorder, FolderUpdate

_TAG_IDS_OMIT = object()


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def require_folder(db: AsyncSession, folder_id: int, library_id: int) -> Folder:
    folder = await get_folder_in_library(db, folder_id, library_id)
    if folder is None:
        raise FolderNotFound()
    return folder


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


async def folder_is_ancestor_of(db: AsyncSession, ancestor_id: int, node_id: int | None) -> bool:
    current = node_id
    seen: set[int] = set()
    while current is not None:
        if current in seen:
            break
        seen.add(current)
        if current == ancestor_id:
            return True
        row = await db.get(Folder, current)
        if row is None:
            break
        current = row.parent_id
    return False


async def next_sort_order(db: AsyncSession, parent_id: int | None, library_id: int) -> int:
    current = await db.scalar(
        select(func.max(Folder.sort_order)).where(
            Folder.parent_id == parent_id, Folder.project_library_id == library_id
        )
    )
    return (current if current is not None else -1) + 1


async def collect_subtree_folder_ids_postorder(db: AsyncSession, root_id: int) -> list[int]:
    child_ids = (
        (
            await db.execute(
                select(Folder.id).where(Folder.parent_id == root_id).order_by(Folder.id.asc())
            )
        )
        .scalars()
        .all()
    )
    out: list[int] = []
    for child_id in child_ids:
        out.extend(await collect_subtree_folder_ids_postorder(db, child_id))
    out.append(root_id)
    return out


async def normalize_siblings(
    db: AsyncSession,
    parent_id: int | None,
    library_id: int,
    *,
    exclude_folder_id: int | None = None,
) -> None:
    stmt = select(Folder).where(
        Folder.parent_id == parent_id, Folder.project_library_id == library_id
    )
    if exclude_folder_id is not None:
        stmt = stmt.where(Folder.id != exclude_folder_id)
    rows = (
        (await db.execute(stmt.order_by(Folder.sort_order.asc(), Folder.name.asc()))).scalars().all()
    )
    for index, row in enumerate(rows):
        row.sort_order = index


async def reorder_folders(
    db: AsyncSession, library_id: int, body: FolderReorder
) -> list[Folder]:
    expected = (
        (
            await db.execute(
                select(Folder).where(
                    Folder.parent_id == body.parent_id,
                    Folder.project_library_id == library_id,
                )
            )
        )
        .scalars()
        .all()
    )
    expected_ids = {folder.id for folder in expected}
    if expected_ids != set(body.ordered_ids) or len(body.ordered_ids) != len(expected_ids):
        raise ValidationError("ordered_ids 必须与当前父级下的子文件夹完全一致（各出现一次）")
    by_id = {folder.id: folder for folder in expected}
    for index, folder_id in enumerate(body.ordered_ids):
        by_id[folder_id].sort_order = index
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
            if await folder_is_ancestor_of(db, folder_id, new_parent):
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
