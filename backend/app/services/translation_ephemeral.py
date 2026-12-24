"""无项目绑定的翻译（发现频道简介 / README 段落 / 主题搜索词），结果写入 translation_cache。"""

from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.settings_translation import (
    get_translation_provider_name,
    get_translation_target_lang,
)
from app.services.translation import get_translation_provider
from app.services.translation.markdown_translate import (
    block_needs_translation,
    list_markdown_display_blocks,
    translate_markdown_block,
    translate_plain_text,
)
from app.services.translation.provider import TranslationError
from app.services.translation_cache import lookup_many, lookup_one, store_many

# 免费 Google 通道容易限流，批量翻译时同时在途的请求数
BATCH_TRANSLATE_CONCURRENCY = 3


async def _translate_text_cached(
    db: AsyncSession,
    content: str,
    target_lang: str,
    *,
    failure_message: str,
) -> str:
    provider_name = await get_translation_provider_name(db)
    cached = await lookup_one(db, "text", content, target_lang, provider_name)
    if cached is not None:
        return cached
    provider = get_translation_provider(provider_name)
    try:
        translated = await asyncio.to_thread(
            translate_plain_text,
            provider,
            content,
            "auto",
            target_lang,
        )
    except TranslationError:
        raise
    except Exception as err:
        raise TranslationError(failure_message) from err
    await store_many(db, "text", {content: translated}, target_lang, provider_name)
    return translated


async def translate_plain_text_ephemeral(db: AsyncSession, content: str) -> str:
    target_lang = await get_translation_target_lang(db)
    return await _translate_text_cached(
        db, content, target_lang, failure_message="翻译失败，请稍后重试。"
    )


async def translate_to_english_for_search(db: AsyncSession, content: str) -> str:
    """发现主题搜索：固定译为英文，不走用户翻译目标语言设置。"""
    return await _translate_text_cached(
        db, content, "en", failure_message="翻译失败，请稍后重试。"
    )


async def translate_texts_batch(db: AsyncSession, contents: list[str]) -> list[str | None]:
    """批量翻译纯文本：先查缓存，未命中的限并发翻译；单条失败返回 None。"""
    provider_name = await get_translation_provider_name(db)
    target_lang = await get_translation_target_lang(db)
    sources = [c.strip() for c in contents]
    unique = list(dict.fromkeys(s for s in sources if s))
    hits = await lookup_many(db, "text", unique, target_lang, provider_name)
    misses = [s for s in unique if s not in hits]

    fresh: dict[str, str] = {}
    if misses:
        provider = get_translation_provider(provider_name)
        semaphore = asyncio.Semaphore(BATCH_TRANSLATE_CONCURRENCY)

        async def _one(source: str) -> None:
            async with semaphore:
                try:
                    fresh[source] = await asyncio.to_thread(
                        translate_plain_text, provider, source, "auto", target_lang
                    )
                except Exception:
                    pass

        await asyncio.gather(*(_one(s) for s in misses))
        await store_many(db, "text", fresh, target_lang, provider_name)

    resolved = {**hits, **fresh}
    return [resolved.get(s) if s else None for s in sources]


async def lookup_cached_descriptions(
    db: AsyncSession, descriptions: list[str | None]
) -> dict[str, str]:
    """只查缓存：原文 -> 当前目标语言译文。"""
    sources = [d.strip() for d in descriptions if d and d.strip()]
    if not sources:
        return {}
    provider_name = await get_translation_provider_name(db)
    target_lang = await get_translation_target_lang(db)
    return await lookup_many(db, "text", sources, target_lang, provider_name)


def list_readme_blocks_ephemeral(content: str) -> list[str]:
    return list_markdown_display_blocks(content)


async def list_readme_blocks_with_cache(
    db: AsyncSession, content: str
) -> tuple[list[str], list[str | None]]:
    """切分 README 段落并附带缓存译文；无需翻译的段落（代码块）直接返回原文。"""
    blocks = list_markdown_display_blocks(content)
    provider_name = await get_translation_provider_name(db)
    target_lang = await get_translation_target_lang(db)
    needs = [b for b in blocks if block_needs_translation(b)]
    hits = await lookup_many(db, "md_block", needs, target_lang, provider_name)
    translated: list[str | None] = []
    for block in blocks:
        if not block_needs_translation(block):
            translated.append(block)
        else:
            translated.append(hits.get(block))
    return blocks, translated


async def translate_readme_block_ephemeral(db: AsyncSession, content: str) -> str:
    provider_name = await get_translation_provider_name(db)
    target_lang = await get_translation_target_lang(db)
    cached = await lookup_one(db, "md_block", content, target_lang, provider_name)
    if cached is not None:
        return cached
    provider = get_translation_provider(provider_name)
    try:
        translated = await asyncio.to_thread(
            translate_markdown_block,
            provider,
            content,
            "auto",
            target_lang,
        )
    except TranslationError:
        raise
    except Exception as err:
        raise TranslationError("段落翻译失败，请稍后重试。") from err
    await store_many(db, "md_block", {content: translated}, target_lang, provider_name)
    return translated
