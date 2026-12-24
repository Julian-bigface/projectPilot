from __future__ import annotations

from fastapi import APIRouter, Depends, status
from app.core.database import AsyncSession, get_db
from app.domains.library.api.deps import get_project_library
from app.domains.library.api.errors import http_error
from app.domains.library.exceptions import LibraryError
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.queries.tag_queries import list_tag_categories as query_tag_categories
from app.domains.library.schemas.tag_category import (
    TagCategoryCreate,
    TagCategoryRead,
    TagCategoryUpdate,
)
from app.domains.library.services import tag_service

router = APIRouter()


@router.get("", response_model=list[TagCategoryRead])
async def list_tag_categories(
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> list[TagCategoryRead]:
    return await query_tag_categories(db, library.id)


@router.post("", response_model=TagCategoryRead, status_code=status.HTTP_201_CREATED)
async def create_tag_category(
    body: TagCategoryCreate,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> TagCategoryRead:
    try:
        return await tag_service.create_tag_category(db, library.id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc


@router.patch("/{category_id}", response_model=TagCategoryRead)
async def update_tag_category(
    category_id: int,
    body: TagCategoryUpdate,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> TagCategoryRead:
    try:
        return await tag_service.update_tag_category(db, library.id, category_id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tag_category(
    category_id: int,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> None:
    try:
        await tag_service.delete_tag_category(db, library.id, category_id)
    except LibraryError as exc:
        raise http_error(exc) from exc
