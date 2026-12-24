"""标签与标签分类写操作。"""

from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.exceptions import (
    ConflictError,
    TagCategoryNotFound,
    TagNotFound,
    ValidationError,
)
from app.domains.library.models.tag import FolderTag, ProjectTag, Tag, TagCategory
from app.domains.library.queries.tag_queries import (
    list_tag_categories as query_tag_categories,
)
from app.domains.library.queries.tag_queries import (
    list_tags as query_tags,
)
from app.domains.library.queries.tag_queries import (
    tag_read_from_row,
    tag_usage_counts,
)
from app.domains.library.rules import normalize_category_name, normalize_tag_name
from app.domains.library.schemas.tag import TagCreate, TagRead, TagUpdate
from app.domains.library.schemas.tag_category import (
    TagCategoryCreate,
    TagCategoryRead,
    TagCategoryUpdate,
)


async def list_tags_read(
    db: AsyncSession,
    library_id: int,
    *,
    q: str | None,
    category_id: int | None,
    uncategorized: bool,
) -> list[TagRead]:
    return await query_tags(
        db, library_id, q=q, category_id=category_id, uncategorized=uncategorized
    )


async def list_tag_categories_read(db: AsyncSession, library_id: int) -> list[TagCategoryRead]:
    return await query_tag_categories(db, library_id)


async def create_tag(db: AsyncSession, library_id: int, body: TagCreate) -> TagRead:
    name = normalize_tag_name(body.name)
    if not name:
        raise ValidationError("标签名不能为空")
    if body.category_id is not None:
        category = await db.get(TagCategory, body.category_id)
        if category is None or category.project_library_id != library_id:
            raise ValidationError("category_id 不存在")
    tag = Tag(name=name, category_id=body.category_id, project_library_id=library_id)
    db.add(tag)
    try:
        await db.commit()
    except IntegrityError as err:
        await db.rollback()
        raise ConflictError("标签名已存在") from err
    await db.refresh(tag)
    category_name = None
    if tag.category_id is not None:
        category = await db.get(TagCategory, tag.category_id)
        category_name = category.name if category else None
    return tag_read_from_row(tag, category_name, 0, 0)


async def update_tag(db: AsyncSession, library_id: int, tag_id: int, body: TagUpdate) -> TagRead:
    tag = await db.get(Tag, tag_id)
    if tag is None or tag.project_library_id != library_id:
        raise TagNotFound()
    payload = body.model_dump(exclude_unset=True)
    if not payload:
        raise ValidationError("无更新字段")
    if "name" in payload:
        name = normalize_tag_name(payload["name"])
        if not name:
            raise ValidationError("标签名不能为空")
        tag.name = name
    if "category_id" in payload:
        category_id = payload["category_id"]
        if category_id is not None:
            category = await db.get(TagCategory, category_id)
            if category is None or category.project_library_id != library_id:
                raise ValidationError("category_id 不存在")
        tag.category_id = category_id
    try:
        await db.commit()
    except IntegrityError as err:
        await db.rollback()
        raise ConflictError("标签名已存在") from err
    await db.refresh(tag)
    project_usage, folder_usage = await tag_usage_counts(db, tag_id)
    category_name = None
    if tag.category_id is not None:
        category = await db.get(TagCategory, tag.category_id)
        category_name = category.name if category else None
    return tag_read_from_row(tag, category_name, project_usage, folder_usage)


async def delete_tag(db: AsyncSession, library_id: int, tag_id: int) -> None:
    tag = await db.get(Tag, tag_id)
    if tag is None or tag.project_library_id != library_id:
        raise TagNotFound()
    await db.execute(delete(ProjectTag).where(ProjectTag.tag_id == tag_id))
    await db.execute(delete(FolderTag).where(FolderTag.tag_id == tag_id))
    await db.delete(tag)
    await db.commit()


async def create_tag_category(
    db: AsyncSession, library_id: int, body: TagCategoryCreate
) -> TagCategoryRead:
    name = normalize_category_name(body.name)
    if not name:
        raise ValidationError("分类名不能为空")
    max_order = await db.scalar(
        select(func.coalesce(func.max(TagCategory.sort_order), -1)).where(
            TagCategory.project_library_id == library_id
        )
    )
    next_order = int(max_order if max_order is not None else -1) + 1
    sort_order = body.sort_order if body.sort_order is not None else next_order
    category = TagCategory(name=name, sort_order=sort_order, project_library_id=library_id)
    db.add(category)
    try:
        await db.commit()
    except IntegrityError as err:
        await db.rollback()
        raise ConflictError("分类名已存在") from err
    await db.refresh(category)
    return TagCategoryRead.model_validate(category)


async def update_tag_category(
    db: AsyncSession, library_id: int, category_id: int, body: TagCategoryUpdate
) -> TagCategoryRead:
    category = await db.get(TagCategory, category_id)
    if category is None or category.project_library_id != library_id:
        raise TagCategoryNotFound()
    payload = body.model_dump(exclude_unset=True)
    if "name" in payload and payload["name"] is not None:
        name = normalize_category_name(payload["name"])
        if not name:
            raise ValidationError("分类名不能为空")
        category.name = name
    if "sort_order" in payload and payload["sort_order"] is not None:
        category.sort_order = payload["sort_order"]
    try:
        await db.commit()
    except IntegrityError as err:
        await db.rollback()
        raise ConflictError("分类名已存在") from err
    await db.refresh(category)
    return TagCategoryRead.model_validate(category)


async def delete_tag_category(db: AsyncSession, library_id: int, category_id: int) -> None:
    category = await db.get(TagCategory, category_id)
    if category is None or category.project_library_id != library_id:
        raise TagCategoryNotFound()
    await db.execute(
        update(Tag)
        .where(Tag.category_id == category_id, Tag.project_library_id == library_id)
        .values(category_id=None)
    )
    await db.delete(category)
    await db.commit()
