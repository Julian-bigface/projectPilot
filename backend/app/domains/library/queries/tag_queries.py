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
