from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from app.core.database import AsyncSession, get_db
from app.domains.library.api.deps import get_project_library
from app.domains.library.api.errors import http_error
from app.domains.library.exceptions import LibraryError
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.queries.tag_queries import list_tags as query_tags
from app.domains.library.schemas.tag import TagCreate, TagRead, TagUpdate
from app.domains.library.schemas.tag_ai import (
    TagCategoryApplyRequest,
    TagCategoryApplyResponse,
    TagCategorySuggestRequest,
    TagCategorySuggestResponse,
)
from app.domains.library.services import tag_service
from app.domains.library.services.tag_ai import (
    _prepare_suggest_context,
    apply_tag_category_suggestions,
    iter_suggest_tag_categories_from_context,
    suggest_tag_categories,
)
from app.services.llm.provider import LlmError

router = APIRouter()


@router.get("", response_model=list[TagRead])
async def list_tags(
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
    q: str | None = Query(None, description="按名称包含过滤"),
    category_id: int | None = Query(None, description="筛选所属分类 id"),
    uncategorized: bool = Query(False, description="仅未分类（忽略 category_id）"),
) -> list[TagRead]:
    return await query_tags(
        db, library.id, q=q, category_id=category_id, uncategorized=uncategorized
    )


@router.post("", response_model=TagRead, status_code=status.HTTP_201_CREATED)
async def create_tag(
    body: TagCreate,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> TagRead:
    try:
        return await tag_service.create_tag(db, library.id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc


@router.post("/suggest-categories", response_model=TagCategorySuggestResponse)
async def post_suggest_tag_categories(
    body: TagCategorySuggestRequest,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> TagCategorySuggestResponse:
    try:
        return await suggest_tag_categories(
            db,
            library_id=library.id,
            tag_ids=body.tag_ids,
            include_new_categories=body.include_new_categories,
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err
    except LlmError as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=str(err),
        ) from err


@router.post("/suggest-categories/stream")
async def post_suggest_tag_categories_stream(
    body: TagCategorySuggestRequest,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> StreamingResponse:
    """NDJSON 流式返回：每完成一批 LLM 请求即推送 proposals。"""
    try:
        ctx = await _prepare_suggest_context(
            db,
            library_id=library.id,
            tag_ids=body.tag_ids,
            include_new_categories=body.include_new_categories,
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err
    except LlmError as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=str(err),
        ) from err

    async def generate():
        try:
            async for event in iter_suggest_tag_categories_from_context(ctx):
                yield (event.model_dump_json() + "\n").encode("utf-8")
        except Exception as err:
            payload = json.dumps({"event": "error", "detail": str(err)}, ensure_ascii=False)
            yield (payload + "\n").encode("utf-8")

    return StreamingResponse(
        generate(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/apply-category-suggestions", response_model=TagCategoryApplyResponse)
async def post_apply_tag_category_suggestions(
    body: TagCategoryApplyRequest,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> TagCategoryApplyResponse:
    return await apply_tag_category_suggestions(db, library_id=library.id, items=body.items)


@router.patch("/{tag_id}", response_model=TagRead)
async def patch_tag(
    tag_id: int,
    body: TagUpdate,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> TagRead:
    try:
        return await tag_service.update_tag(db, library.id, tag_id, body)
    except LibraryError as exc:
        raise http_error(exc) from exc


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tag(
    tag_id: int,
    db: AsyncSession = Depends(get_db),
    library: ProjectLibrary = Depends(get_project_library),
) -> None:
    try:
        await tag_service.delete_tag(db, library.id, tag_id)
    except LibraryError as exc:
        raise http_error(exc) from exc
