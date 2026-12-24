from __future__ import annotations

from fastapi import APIRouter, Depends
from app.core.database import AsyncSession, get_db
from app.domains.library.api.deps import get_project_library
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.queries.library_queries import get_library_tree as load_library_tree
from app.domains.library.schemas.library import LibraryTreeResponse

router = APIRouter()


@router.get("/tree", response_model=LibraryTreeResponse)
async def get_library_tree(
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> LibraryTreeResponse:
    return await load_library_tree(db, library.id)
