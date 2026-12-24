from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.database import AsyncSession, get_db
from app.domains.library.api.deps import get_project_library
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.schemas.library import LibraryTreeResponse
from app.domains.library.services import library_service

router = APIRouter()


@router.get("/tree", response_model=LibraryTreeResponse)
async def get_library_tree(
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> LibraryTreeResponse:
    return await library_service.get_tree_read(db, library.id)
