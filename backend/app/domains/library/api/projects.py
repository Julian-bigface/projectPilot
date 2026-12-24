from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import Response as FastAPIResponse

from app.core.database import AsyncSession, get_db
from app.domains.library.api.errors import http_error
from app.domains.library.exceptions import LibraryError
from app.domains.library.schemas.project import (
    PROJECT_STATES,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
)
from app.domains.library.schemas.project_github import (
    GithubRepoPreviewRead,
    ProjectReadmeRead,
    ProjectReleasesRead,
)
from app.domains.library.schemas.project_translate import (
    ProjectTranslateRequest,
    ReadmeBlocksRead,
    ReadmeBlocksTranslateRead,
    ReadmeBlocksTranslateRequest,
    ReadmeBlockTranslateRead,
    ReadmeBlockTranslateRequest,
)
from app.domains.library.services import project_service
from app.domains.library.services.library_service import get_or_create_default_library
from app.domains.library.services.project_content import (
    fetch_project_readme,
    fetch_project_releases,
)
from app.domains.library.services.project_translate import (
    list_project_readme_blocks,
    translate_project_description,
    translate_project_readme,
    translate_project_readme_block,
    translate_project_readme_blocks,
)
from app.services.github_repo_preview import preview_github_repository
from app.services.readme_image_proxy import fetch_readme_image
from app.services.translation.provider import TranslationError

router = APIRouter()


@router.get("", response_model=list[ProjectRead])
async def list_projects(
    response: Response,
    db: AsyncSession = Depends(get_db),
    state: str | None = Query(None, description="筛选状态（未体验/正在体验/推荐归档/放弃归档）"),
    missing_tags: bool = Query(False, description="仅无任何标签关联的项目"),
    deleted_only: bool = Query(False, description="仅回收站内已软删除的项目"),
    _start: int = Query(0, ge=0, alias="_start"),
    _end: int | None = Query(None, alias="_end"),
) -> list[ProjectRead]:
    if state is not None and state not in PROJECT_STATES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"state 须为: {', '.join(PROJECT_STATES)}",
        )
    items, total = await project_service.list_projects_read(
        db,
        library_id=None,
        state=state,
        missing_tags=missing_tags,
        deleted_only=deleted_only,
        full_name=None,
        start=_start,
        end=_end,
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.get("/preview-github", response_model=GithubRepoPreviewRead)
async def preview_github_repo(
    github_url: str = Query(..., min_length=1, max_length=2048, description="GitHub 仓库 URL"),
    db: AsyncSession = Depends(get_db),
) -> GithubRepoPreviewRead:
    return await preview_github_repository(db, github_url.strip())


@router.get("/readme-image-proxy")
async def readme_image_proxy(url: str = Query(..., min_length=8)) -> FastAPIResponse:
    """为 README 封面截图代理外链图片，避免浏览器 canvas 跨域污染。"""
    try:
        body, content_type = await fetch_readme_image(url)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err
    except httpx.HTTPError as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="图片拉取失败",
        ) from err
    return FastAPIResponse(
        content=body,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(body: ProjectCreate, db: AsyncSession = Depends(get_db)) -> ProjectRead:
    library_id = await get_or_create_default_library(db)
    try:
        project = await project_service.create_project(db, library_id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_service.hydrate_project(db, project)


@router.post("/{project_id}/refresh-github", response_model=ProjectRead)
async def refresh_project_github(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    scope: str | None = Query(
        None,
        description="stats：仅更新 Stars/Forks/推送/许可证等统计行，不改动简介与标签",
    ),
) -> ProjectRead:
    try:
        project = await project_service.refresh_project_github(
            db, project_id, stats_only=scope == "stats"
        )
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_service.hydrate_project(db, project)


@router.post("/{project_id}/restore", response_model=ProjectRead)
async def restore_project(project_id: int, db: AsyncSession = Depends(get_db)) -> ProjectRead:
    try:
        project = await project_service.restore_project(db, project_id)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_service.hydrate_project(db, project)


@router.delete("/{project_id}/collect", status_code=status.HTTP_204_NO_CONTENT)
async def remove_project_collect(project_id: int, db: AsyncSession = Depends(get_db)) -> None:
    """发现中心取消收藏：直接移除项目记录，不进入回收站。"""
    try:
        await project_service.uncollect_project(db, project_id)
    except LibraryError as exc:
        raise http_error(exc) from exc


@router.delete("/{project_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_permanent(project_id: int, db: AsyncSession = Depends(get_db)) -> None:
    try:
        await project_service.purge_deleted_project(db, project_id)
    except LibraryError as exc:
        raise http_error(exc) from exc


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(project_id: int, db: AsyncSession = Depends(get_db)) -> ProjectRead:
    try:
        project = await project_service.get_active_project(db, project_id)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_service.hydrate_project(db, project)


@router.get("/{project_id}/readme", response_model=ProjectReadmeRead)
async def get_project_readme(
    project_id: int,
    path: str | None = None,
    fresh: bool = False,
    db: AsyncSession = Depends(get_db),
) -> ProjectReadmeRead:
    try:
        project = await project_service.get_active_project(db, project_id)
        return await fetch_project_readme(db, project, path=path, fresh=fresh)
    except LibraryError as exc:
        raise http_error(exc) from exc


@router.get("/{project_id}/releases", response_model=ProjectReleasesRead)
async def get_project_releases(
    project_id: int,
    fresh: bool = False,
    db: AsyncSession = Depends(get_db),
) -> ProjectReleasesRead:
    try:
        project = await project_service.get_active_project(db, project_id)
        return await fetch_project_releases(db, project, fresh=fresh)
    except LibraryError as exc:
        raise http_error(exc) from exc


@router.get("/{project_id}/readme/blocks", response_model=ReadmeBlocksRead)
async def get_project_readme_blocks(
    project_id: int, db: AsyncSession = Depends(get_db)
) -> ReadmeBlocksRead:
    try:
        project = await project_service.get_active_project(db, project_id)
        blocks = await list_project_readme_blocks(db, project)
    except LibraryError as exc:
        raise http_error(exc) from exc
    except HTTPException:
        raise
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail="无法获取 README 分段，请稍后重试。",
        ) from err
    return ReadmeBlocksRead(blocks=blocks)


@router.post("/{project_id}/translate/readme-block", response_model=ReadmeBlockTranslateRead)
async def translate_project_readme_block_endpoint(
    project_id: int,
    body: ReadmeBlockTranslateRequest,
    db: AsyncSession = Depends(get_db),
) -> ReadmeBlockTranslateRead:
    try:
        await project_service.get_active_project(db, project_id)
        translated = await translate_project_readme_block(db, body.content)
    except LibraryError as exc:
        raise http_error(exc) from exc
    except TranslationError as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=str(err),
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail="段落翻译失败，请稍后重试。",
        ) from err
    return ReadmeBlockTranslateRead(translated=translated)


@router.post("/{project_id}/translate/readme-blocks", response_model=ReadmeBlocksTranslateRead)
async def translate_project_readme_blocks_endpoint(
    project_id: int,
    body: ReadmeBlocksTranslateRequest,
    db: AsyncSession = Depends(get_db),
) -> ReadmeBlocksTranslateRead:
    try:
        await project_service.get_active_project(db, project_id)
        translated = await translate_project_readme_blocks(db, body.contents)
    except LibraryError as exc:
        raise http_error(exc) from exc
    except TranslationError as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=str(err),
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail="段落翻译失败，请稍后重试。",
        ) from err
    return ReadmeBlocksTranslateRead(translated=translated)


@router.post("/{project_id}/translate", response_model=ProjectRead)
async def translate_project(
    project_id: int,
    body: ProjectTranslateRequest,
    db: AsyncSession = Depends(get_db),
) -> ProjectRead:
    try:
        project = await project_service.get_active_project(db, project_id)
        if "description" in body.fields:
            await translate_project_description(db, project)
        if "readme" in body.fields:
            await translate_project_readme(db, project)
    except LibraryError as exc:
        raise http_error(exc) from exc
    except TranslationError as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=str(err),
        ) from err
    except HTTPException:
        raise
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail="翻译失败，请稍后重试。",
        ) from err
    await db.commit()
    await db.refresh(project)
    return await project_service.hydrate_project(db, project)


@router.patch("/{project_id}", response_model=ProjectRead)
async def patch_project(
    project_id: int,
    body: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
) -> ProjectRead:
    try:
        project = await project_service.update_project(db, project_id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_service.hydrate_project(db, project)


@router.delete("/{project_id}", response_model=ProjectRead)
async def delete_project(project_id: int, db: AsyncSession = Depends(get_db)) -> ProjectRead:
    try:
        project = await project_service.soft_delete_project(db, project_id)
    except LibraryError as exc:
        raise http_error(exc) from exc
    return await project_service.hydrate_project(db, project)
