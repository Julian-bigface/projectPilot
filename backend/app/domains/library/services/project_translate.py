"""项目简介 / README 机器翻译业务入口。"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.library.models.project import Project
from app.domains.library.services.project_content import ensure_default_readme_content
from app.services.settings_translation import get_translation_target_lang
from app.services.translation.markdown_translate import (
    join_markdown_display_blocks,
    list_markdown_display_blocks,
    translate_markdown,
    translate_markdown_block,
    translate_markdown_blocks,
    translate_plain_text,
)
from app.services.translation.provider import TranslationError, TranslationProvider
from app.services.translation_runtime import persist_runtime_usage, resolve_runtime_translation


async def _translate_in_thread(
    provider: TranslationProvider,
    fn,
    *args,
    **kwargs,
) -> str:
    return await asyncio.to_thread(fn, provider, *args, **kwargs)


async def translate_project_description(
    db: AsyncSession,
    project: Project,
) -> None:
    target_lang = await get_translation_target_lang(db)
    provider = await resolve_runtime_translation(db)
    try:
        translated = await _translate_in_thread(
            provider,
            translate_plain_text,
            project.description or "",
            "auto",
            target_lang,
        )
    except TranslationError:
        raise
    except Exception as err:
        raise TranslationError("简介翻译失败，请稍后重试。") from err
    finally:
        await persist_runtime_usage(db, provider)
    project.description = translated
    project.translation_target_lang = target_lang
    project.updated_at = datetime.now(UTC)


async def translate_project_readme(
    db: AsyncSession,
    project: Project,
) -> None:
    target_lang = await get_translation_target_lang(db)
    provider = await resolve_runtime_translation(db)
    readme_content = await ensure_default_readme_content(db, project)
    try:
        translated = await _translate_in_thread(
            provider,
            translate_markdown,
            readme_content,
            "auto",
            target_lang,
        )
    except TranslationError:
        raise
    except Exception as err:
        raise TranslationError("README 翻译失败，请稍后重试。") from err
    finally:
        await persist_runtime_usage(db, provider)
    project.readme_translated = translated
    project.translation_target_lang = target_lang
    project.updated_at = datetime.now(UTC)


async def list_project_readme_blocks(
    db: AsyncSession,
    project: Project,
) -> list[str]:
    readme_content = await ensure_default_readme_content(db, project)
    return list_markdown_display_blocks(readme_content)


async def translate_project_readme_block(
    db: AsyncSession,
    content: str,
) -> str:
    target_lang = await get_translation_target_lang(db)
    provider = await resolve_runtime_translation(db)
    try:
        return await _translate_in_thread(
            provider,
            translate_markdown_block,
            content,
            "auto",
            target_lang,
        )
    except TranslationError:
        raise
    except Exception as err:
        raise TranslationError("段落翻译失败，请稍后重试。") from err
    finally:
        await persist_runtime_usage(db, provider)


async def translate_project_readme_blocks(
    db: AsyncSession,
    contents: list[str],
) -> list[str]:
    target_lang = await get_translation_target_lang(db)
    provider = await resolve_runtime_translation(db)
    try:
        return await asyncio.to_thread(
            translate_markdown_blocks,
            provider,
            contents,
            "auto",
            target_lang,
        )
    except TranslationError:
        raise
    except Exception as err:
        raise TranslationError("段落翻译失败，请稍后重试。") from err
    finally:
        await persist_runtime_usage(db, provider)


def assemble_readme_translation(blocks: list[str]) -> str:
    return join_markdown_display_blocks(blocks)
