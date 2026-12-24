from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from app.core.database import AsyncSession, get_db
from app.domains.library.api.deps import get_project_library
from app.domains.library.api.errors import http_error
from app.domains.library.exceptions import LibraryError
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.queries.project_queries import list_projects, project_to_read, projects_to_read
from app.domains.library.schemas.project import ProjectCreate, ProjectRead
from app.domains.library.services import project_service

router = APIRouter()


@router.get("", response_model=list[ProjectRead])
async def list_library_projects(
    response: Response,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
    missing_tags: bool = Query(False, description="仅无任何标签关联的项目"),
    deleted_only: bool = Query(False, description="仅回收站内已软删除的项目"),
    full_name: str | None = Query(None, description="精确匹配 owner/repo"),
    _start: int = Query(0, ge=0, alias="_start"),
    _end: int | None = Query(None, alias="_end"),
) -> list[ProjectRead]:
    rows, total = await list_projects(
        db,
        library_id=library.id,
        state=None,
        missing_tags=missing_tags,
        deleted_only=deleted_only,
        full_name=full_name,
        start=_start,
        end=_end,
    )
    response.headers["X-Total-Count"] = str(total)
    return await projects_to_read(db, rows)


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_library_project(
    body: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> ProjectRead:
    try:
        project = await project_service.create_project(db, library.id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_to_read(db, project)
