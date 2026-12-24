from __future__ import annotations

from fastapi import APIRouter, Depends, status
from app.api import content_factory as content_factory_module
from app.core.database import AsyncSession, get_db
from app.domains.library.api import bundle, folders, library_projects, tags, tag_categories, tree
from app.domains.library.api.deps import get_project_library
from app.domains.library.api.errors import http_error
from app.domains.library.exceptions import LibraryError
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.queries.library_queries import (
    list_project_libraries as query_project_libraries,
    project_libraries_to_read,
    project_library_to_read,
)
from app.domains.library.schemas.project_library import (
    ProjectLibraryCreate,
    ProjectLibraryRead,
    ProjectLibraryUpdate,
)
from app.domains.library.services import library_service

router = APIRouter()

scoped_router = APIRouter(prefix="/{library_id}")
scoped_router.include_router(tree.router, prefix="/library", tags=["library"])
scoped_router.include_router(folders.router, prefix="/folders", tags=["folders"])
scoped_router.include_router(bundle.router, tags=["folder-bundle"])
scoped_router.include_router(tags.router, prefix="/tags", tags=["tags"])
scoped_router.include_router(tag_categories.router, prefix="/tag-categories", tags=["tag-categories"])
scoped_router.include_router(library_projects.router, prefix="/projects", tags=["projects"])
scoped_router.include_router(
    content_factory_module.router, prefix="/content-factory", tags=["content-factory"]
)
router.include_router(scoped_router)


@router.get("", response_model=list[ProjectLibraryRead])
async def list_project_libraries(db: AsyncSession = Depends(get_db)) -> list[ProjectLibraryRead]:
    rows = await query_project_libraries(db)
    return await project_libraries_to_read(db, rows)


@router.post("", response_model=ProjectLibraryRead, status_code=status.HTTP_201_CREATED)
async def create_project_library(
    body: ProjectLibraryCreate,
    db: AsyncSession = Depends(get_db),
) -> ProjectLibraryRead:
    try:
        row = await library_service.create_library(db, body)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_library_to_read(db, row)


@router.get("/{library_id}", response_model=ProjectLibraryRead)
async def get_project_library_detail(
    library: ProjectLibrary = Depends(get_project_library),
    db: AsyncSession = Depends(get_db),
) -> ProjectLibraryRead:
    return await project_library_to_read(db, library)


@router.patch("/{library_id}", response_model=ProjectLibraryRead)
async def patch_project_library(
    body: ProjectLibraryUpdate,
    library: ProjectLibrary = Depends(get_project_library),
    db: AsyncSession = Depends(get_db),
) -> ProjectLibraryRead:
    try:
        row = await library_service.update_library(db, library, body)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_library_to_read(db, row)


@router.delete("/{library_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_library(
    library: ProjectLibrary = Depends(get_project_library),
    db: AsyncSession = Depends(get_db),
) -> None:
    await library_service.delete_library_cascade(db, library)
