"""无项目绑定的翻译（发现频道简介 / README 段落 / 主题搜索词），结果写入 translation_cache。"""

from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.settings_translation import get_translation_target_lang
from app.services.translation.markdown_translate import (
    block_needs_translation,
    list_markdown_display_blocks,
    md_block_cache_source,
    translate_markdown_blocks,
    translate_plain_text,
)
from app.services.translation.provider import TranslationError
from app.services.translation_cache import lookup_many, lookup_one, store_many
from app.services.translation_runtime import (
    cache_store_provider_name,
    persist_runtime_usage,
    resolve_runtime_translation,
)

# 免费 Google 通道容易限流，批量翻译时同时在途的请求数
BATCH_TRANSLATE_CONCURRENCY = 3


async def _translate_text_cached(
    db: AsyncSession,
    content: str,
    target_lang: str,
    *,
    failure_message: str,
) -> str:
    cached = await lookup_one(db, "text", content, target_lang)
    if cached is not None:
        return cached
    provider = await resolve_runtime_translation(db)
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
    finally:
        await persist_runtime_usage(db, provider)
    await store_many(
        db, "text", {content: translated}, target_lang, cache_store_provider_name(provider)
    )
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
    target_lang = await get_translation_target_lang(db)
    sources = [c.strip() for c in contents]
    unique = list(dict.fromkeys(s for s in sources if s))
    hits = await lookup_many(db, "text", unique, target_lang)
    misses = [s for s in unique if s not in hits]

    fresh: dict[str, str] = {}
    used_provider = "google"
    if misses:
        provider = await resolve_runtime_translation(db)
        semaphore = asyncio.Semaphore(BATCH_TRANSLATE_CONCURRENCY)

        async def _one(source: str) -> None:
            async with semaphore:
                try:
                    fresh[source] = await asyncio.to_thread(
                        translate_plain_text, provider, source, "auto", target_lang
                    )
                except Exception:
                    pass

        try:
            await asyncio.gather(*(_one(s) for s in misses))
        finally:
            await persist_runtime_usage(db, provider)
        used_provider = cache_store_provider_name(provider)
        await store_many(db, "text", fresh, target_lang, used_provider)

    resolved = {**hits, **fresh}
    return [resolved.get(s) if s else None for s in sources]


async def lookup_cached_descriptions(
    db: AsyncSession, descriptions: list[str | None]
) -> dict[str, str]:
    """只查缓存：原文 -> 当前目标语言译文。"""
    sources = [d.strip() for d in descriptions if d and d.strip()]
    if not sources:
        return {}
    target_lang = await get_translation_target_lang(db)
    return await lookup_many(db, "text", sources, target_lang)


async def _lookup_md_blocks(
    db: AsyncSession, blocks: list[str], target_lang: str
) -> dict[str, str]:
    versioned = [md_block_cache_source(block) for block in blocks]
    hits = await lookup_many(db, "md_block", versioned, target_lang)
    return {
        block: hits[md_block_cache_source(block)]
        for block in blocks
        if md_block_cache_source(block) in hits
    }


def list_readme_blocks_ephemeral(content: str) -> list[str]:
    return list_markdown_display_blocks(content)


async def list_readme_blocks_with_cache(
    db: AsyncSession, content: str
) -> tuple[list[str], list[str | None]]:
    """切分 README 段落并附带缓存译文；无需翻译的段落（代码块）直接返回原文。"""
    blocks = list_markdown_display_blocks(content)
    target_lang = await get_translation_target_lang(db)
    needs = [b for b in blocks if block_needs_translation(b)]
    hits = await _lookup_md_blocks(db, needs, target_lang)
    translated: list[str | None] = []
    for block in blocks:
        if not block_needs_translation(block):
            translated.append(block)
        else:
            translated.append(hits.get(block))
    return blocks, translated


async def translate_readme_block_ephemeral(db: AsyncSession, content: str) -> str:
    translated = await translate_readme_blocks_ephemeral(db, [content])
    return translated[0]


async def translate_readme_blocks_ephemeral(db: AsyncSession, contents: list[str]) -> list[str]:
    """批量翻译 README 段落：命中缓存的直接返回，未命中的跨段合并后一次送入 Provider。"""
    target_lang = await get_translation_target_lang(db)
    results: list[str | None] = [None] * len(contents)
    pending_indexes: list[int] = []
    pending_blocks: list[str] = []
    lookup_sources = [content for content in contents if block_needs_translation(content)]
    hits = await _lookup_md_blocks(db, lookup_sources, target_lang)

    for index, content in enumerate(contents):
        if not block_needs_translation(content):
            results[index] = content
            continue
        cached = hits.get(content)
        if cached is not None:
            results[index] = cached
            continue
        pending_indexes.append(index)
        pending_blocks.append(content)

    if pending_blocks:
        provider = await resolve_runtime_translation(db)
        try:
            fresh = await asyncio.to_thread(
                translate_markdown_blocks,
                provider,
                pending_blocks,
                "auto",
                target_lang,
            )
        except TranslationError:
            raise
        except Exception as err:
            raise TranslationError("段落翻译失败，请稍后重试。") from err
        finally:
            await persist_runtime_usage(db, provider)
        await store_many(
            db,
            "md_block",
            {
                md_block_cache_source(source): translated
                for source, translated in zip(pending_blocks, fresh, strict=True)
            },
            target_lang,
            cache_store_provider_name(provider),
        )
        for index, translated in zip(pending_indexes, fresh, strict=True):
            results[index] = translated

    return [item if item is not None else contents[i] for i, item in enumerate(results)]
