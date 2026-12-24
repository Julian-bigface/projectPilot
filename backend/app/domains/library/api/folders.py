from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.core.database import AsyncSession, get_db
from app.domains.library.api.deps import get_project_library
from app.domains.library.api.errors import http_error
from app.domains.library.exceptions import LibraryError
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.schemas.folder import FolderCreate, FolderRead, FolderReorder, FolderUpdate
from app.domains.library.services import folder_service

router = APIRouter()


@router.post("/reorder", response_model=list[FolderRead])
async def reorder_folders(
    body: FolderReorder,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> list[FolderRead]:
    try:
        rows = await folder_service.reorder_folders(db, library.id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await folder_service.hydrate_folders(db, rows)


@router.get("", response_model=list[FolderRead])
async def list_folders_flat(
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> list[FolderRead]:
    return await folder_service.list_folders_read(db, library.id)


@router.post("", response_model=FolderRead, status_code=status.HTTP_201_CREATED)
async def create_folder(
    body: FolderCreate,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> FolderRead:
    try:
        folder = await folder_service.create_folder(db, library.id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await folder_service.hydrate_folder(db, folder)


@router.patch("/{folder_id}", response_model=FolderRead)
async def patch_folder(
    folder_id: int,
    body: FolderUpdate,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> FolderRead:
    try:
        folder = await folder_service.update_folder(db, library.id, folder_id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await folder_service.hydrate_folder(db, folder)


@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_folder(
    folder_id: int,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> None:
    try:
        await folder_service.delete_folder_subtree(db, library.id, folder_id)
    except LibraryError as exc:
        raise http_error(exc) from exc
