"""发现「主题探索」搜索 query 扩展（分类多 Topic、中文双语）。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.discovery.rules import (
    DISCOVERY_CATEGORY_TAG_LIMIT,
    UNCATEGORIZED_LABEL,
    TopicSearchMeta,
    bilingual_fallback_query,
    build_bilingual_query,
    build_multi_topic_or_query,
    build_topic_query,
    contains_cjk,
    normalize_topic_input,
)
from app.domains.library import (
    list_ranked_tag_names_by_category,
    list_uncategorized_ranked_tag_names,
)
from app.services.translation_ephemeral import translate_to_english_for_search


async def _resolve_category_expansion(
    db: AsyncSession,
    normalized: str,
) -> tuple[str, TopicSearchMeta] | None:
    if normalized.casefold() == UNCATEGORIZED_LABEL.casefold():
        ranked = await list_uncategorized_ranked_tag_names(db)
        tag_names = ranked[:DISCOVERY_CATEGORY_TAG_LIMIT]
        if not tag_names:
            return None
        query = build_multi_topic_or_query(tag_names)
        if not query:
            return None
        return query, TopicSearchMeta(
            mode="category",
            terms=tag_names,
            category_name=UNCATEGORIZED_LABEL,
        )

    category = await list_ranked_tag_names_by_category(db, normalized)
    if category is None:
        return None
    display_name, ranked = category
    tag_names = ranked[:DISCOVERY_CATEGORY_TAG_LIMIT]
    if not tag_names:
        return None

    query = build_multi_topic_or_query(tag_names)
    if not query:
        return None
    return query, TopicSearchMeta(
        mode="category",
        terms=tag_names,
        category_name=display_name,
    )


async def resolve_topic_search(db: AsyncSession, raw: str) -> tuple[str, TopicSearchMeta]:
    normalized = normalize_topic_input(raw)
    if not normalized:
        return build_topic_query("unknown"), TopicSearchMeta(mode="plain", terms=[])

    category_result = await _resolve_category_expansion(db, normalized)
    if category_result is not None:
        return category_result

    if contains_cjk(normalized):
        try:
            translated = await translate_to_english_for_search(db, normalized)
            return build_bilingual_query(normalized, translated)
        except Exception:
            return bilingual_fallback_query(normalized)

    return build_topic_query(normalized), TopicSearchMeta(
        mode="plain",
        terms=[normalized],
    )
