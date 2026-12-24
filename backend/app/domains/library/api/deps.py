from __future__ import annotations

from fastapi import Depends
from app.core.database import AsyncSession, get_db
from app.domains.library.api.errors import http_error
from app.domains.library.exceptions import LibraryNotFound
from app.domains.library.models.library import ProjectLibrary


async def get_project_library(
    library_id: int,
    db: AsyncSession = Depends(get_db),
) -> ProjectLibrary:
    row = await db.get(ProjectLibrary, library_id)
    if row is None:
        raise http_error(LibraryNotFound())
    return row
