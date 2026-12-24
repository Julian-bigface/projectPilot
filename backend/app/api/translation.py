from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.domains.library import (
    ReadmeBlocksRead,
    ReadmeBlockTranslateRead,
    ReadmeBlockTranslateRequest,
)
from app.schemas.translation import (
    BatchTextTranslateItem,
    BatchTextTranslateRead,
    BatchTextTranslateRequest,
    CachedReadmeBlocksRead,
    PlainTextTranslateRead,
    PlainTextTranslateRequest,
    ReadmeBlocksTranslateRead,
    ReadmeBlocksTranslateRequest,
)
from app.services.translation.provider import TranslationError
from app.services.translation_ephemeral import (
    list_readme_blocks_ephemeral,
    list_readme_blocks_with_cache,
    translate_plain_text_ephemeral,
    translate_readme_block_ephemeral,
    translate_readme_blocks_ephemeral,
    translate_texts_batch,
)

router = APIRouter()


@router.post("/translate-text", response_model=PlainTextTranslateRead)
async def post_translate_text(
    body: PlainTextTranslateRequest,
    db: AsyncSession = Depends(get_db),
) -> PlainTextTranslateRead:
    try:
        translated = await translate_plain_text_ephemeral(db, body.content)
    except TranslationError as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=str(err),
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail="翻译失败，请稍后重试。",
        ) from err
    return PlainTextTranslateRead(translated=translated)


@router.post("/translate-texts", response_model=BatchTextTranslateRead)
async def post_translate_texts(
    body: BatchTextTranslateRequest,
    db: AsyncSession = Depends(get_db),
) -> BatchTextTranslateRead:
    """批量翻译纯文本（先查本地缓存）；单条失败返回 null，不影响其余条目。"""
    translated = await translate_texts_batch(db, body.contents)
    return BatchTextTranslateRead(
        items=[
            BatchTextTranslateItem(source=source, translated=result)
            for source, result in zip(body.contents, translated, strict=True)
        ]
    )


@router.post("/readme-blocks", response_model=ReadmeBlocksRead)
async def post_readme_blocks_ephemeral(body: PlainTextTranslateRequest) -> ReadmeBlocksRead:
    return ReadmeBlocksRead(blocks=list_readme_blocks_ephemeral(body.content))


@router.post("/readme-blocks/cached", response_model=CachedReadmeBlocksRead)
async def post_readme_blocks_cached(
    body: PlainTextTranslateRequest,
    db: AsyncSession = Depends(get_db),
) -> CachedReadmeBlocksRead:
    """切分 README 段落并附带本地已缓存的译文（不发起翻译）。"""
    blocks, translated = await list_readme_blocks_with_cache(db, body.content)
    return CachedReadmeBlocksRead(blocks=blocks, translated=translated)


@router.post("/translate-readme-block", response_model=ReadmeBlockTranslateRead)
async def post_translate_readme_block_ephemeral(
    body: ReadmeBlockTranslateRequest,
    db: AsyncSession = Depends(get_db),
) -> ReadmeBlockTranslateRead:
    try:
        translated = await translate_readme_block_ephemeral(db, body.content)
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


@router.post("/translate-readme-blocks", response_model=ReadmeBlocksTranslateRead)
async def post_translate_readme_blocks_ephemeral(
    body: ReadmeBlocksTranslateRequest,
    db: AsyncSession = Depends(get_db),
) -> ReadmeBlocksTranslateRead:
    try:
        translated = await translate_readme_blocks_ephemeral(db, body.contents)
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
