"""标签与分类只读查询。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.models.project import Project
from app.domains.library.models.tag import FolderTag, ProjectTag, Tag, TagCategory
from app.domains.library.schemas.tag import TagRead
from app.domains.library.schemas.tag_category import TagCategoryRead


def tag_read_from_row(
    tag: Tag,
    category_name: str | None,
    project_usage: int,
    folder_usage: int,
) -> TagRead:
    return TagRead(
        id=tag.id,
        name=tag.name,
        category_id=tag.category_id,
        category_name=category_name,
        project_usage_count=project_usage,
        folder_usage_count=folder_usage,
        usage_count=project_usage + folder_usage,
    )


async def tag_usage_counts(db: AsyncSession, tag_id: int) -> tuple[int, int]:
    project_count = int(
        await db.scalar(
            select(func.count())
            .select_from(ProjectTag)
            .join(Project, ProjectTag.project_id == Project.id)
            .where(ProjectTag.tag_id == tag_id, Project.deleted_at.is_(None))
        )
        or 0
    )
    folder_count = int(
        await db.scalar(
            select(func.count()).select_from(FolderTag).where(FolderTag.tag_id == tag_id)
        )
        or 0
    )
    return project_count, folder_count


async def list_tags(
    db: AsyncSession,
    library_id: int,
    *,
    q: str | None,
    category_id: int | None,
    uncategorized: bool,
) -> list[TagRead]:
    project_usage_sq = (
        select(ProjectTag.tag_id.label("tid"), func.count(ProjectTag.project_id).label("uc"))
        .join(Project, ProjectTag.project_id == Project.id)
        .where(Project.deleted_at.is_(None))
        .group_by(ProjectTag.tag_id)
        .subquery()
    )
    folder_usage_sq = (
        select(FolderTag.tag_id.label("tid"), func.count(FolderTag.folder_id).label("uc"))
        .group_by(FolderTag.tag_id)
        .subquery()
    )
    stmt = (
        select(
            Tag,
            TagCategory.name,
            func.coalesce(project_usage_sq.c.uc, 0),
            func.coalesce(folder_usage_sq.c.uc, 0),
        )
        .outerjoin(TagCategory, Tag.category_id == TagCategory.id)
        .outerjoin(project_usage_sq, Tag.id == project_usage_sq.c.tid)
        .outerjoin(folder_usage_sq, Tag.id == folder_usage_sq.c.tid)
        .where(Tag.project_library_id == library_id)
        .order_by(Tag.name.asc())
    )
    if q:
        stmt = stmt.where(Tag.name.contains(q.strip()))
    if uncategorized:
        stmt = stmt.where(Tag.category_id.is_(None))
    elif category_id is not None:
        stmt = stmt.where(Tag.category_id == category_id)

    rows = (await db.execute(stmt)).all()
    return [
        tag_read_from_row(tag, category_name, int(project_usage or 0), int(folder_usage or 0))
        for tag, category_name, project_usage, folder_usage in rows
    ]


def _ranked_tag_names(rows: list[tuple[str, int]]) -> list[str]:
    merged: dict[str, int] = {}
    for name, usage in rows:
        merged[name] = merged.get(name, 0) + int(usage or 0)
    ranked = sorted(merged.items(), key=lambda item: (-item[1], item[0].lower()))
    return [name for name, _ in ranked]


async def _tags_with_usage(
    db: AsyncSession,
    *,
    category_ids: list[int] | None = None,
    uncategorized: bool = False,
) -> list[tuple[str, int]]:
    """跨库标签用量。与发现主题扩展历史口径一致：项目关联不排除软删除。"""
    project_usage_sq = (
        select(ProjectTag.tag_id.label("tid"), func.count(ProjectTag.project_id).label("uc"))
        .group_by(ProjectTag.tag_id)
        .subquery()
    )
    folder_usage_sq = (
        select(FolderTag.tag_id.label("tid"), func.count(FolderTag.folder_id).label("uc"))
        .group_by(FolderTag.tag_id)
        .subquery()
    )
    stmt = (
        select(
            Tag.name,
            func.coalesce(project_usage_sq.c.uc, 0) + func.coalesce(folder_usage_sq.c.uc, 0),
        )
        .outerjoin(project_usage_sq, Tag.id == project_usage_sq.c.tid)
        .outerjoin(folder_usage_sq, Tag.id == folder_usage_sq.c.tid)
    )
    if uncategorized:
        stmt = stmt.where(Tag.category_id.is_(None))
    elif category_ids:
        stmt = stmt.where(Tag.category_id.in_(category_ids))
    else:
        return []

    rows = (await db.execute(stmt)).all()
    return [(str(name), int(usage or 0)) for name, usage in rows]


async def list_ranked_tag_names_by_category(
    db: AsyncSession, category_name: str
) -> tuple[str, list[str]] | None:
    """按分类名跨库、忽略大小写，返回展示名与按用量排序的标签名。"""
    cat_rows = (
        await db.execute(
            select(TagCategory.id, TagCategory.name).where(
                func.lower(TagCategory.name) == category_name.casefold()
            )
        )
    ).all()
    if not cat_rows:
        return None

    category_ids = [int(row[0]) for row in cat_rows]
    display_name = str(cat_rows[0][1])
    ranked = _ranked_tag_names(await _tags_with_usage(db, category_ids=category_ids))
    return display_name, ranked


async def list_uncategorized_ranked_tag_names(db: AsyncSession) -> list[str]:
    """跨库未分类标签名，按用量排序。"""
    return _ranked_tag_names(await _tags_with_usage(db, uncategorized=True))


async def list_tag_categories(db: AsyncSession, library_id: int) -> list[TagCategoryRead]:
    rows = (
        (
            await db.execute(
                select(TagCategory)
                .where(TagCategory.project_library_id == library_id)
                .order_by(TagCategory.sort_order.asc(), TagCategory.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [TagCategoryRead.model_validate(row) for row in rows]
