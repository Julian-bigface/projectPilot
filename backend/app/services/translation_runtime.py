"""按本地设置组装当前翻译通道，并回写火山引擎用量。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.settings_translation import get_volcengine_credentials
from app.services.translation.provider import TranslationProvider
from app.services.translation.routing_provider import RoutingTranslationProvider
from app.services.translation.volcengine_provider import VolcengineTranslationProvider
from app.services.translation_usage import add_month_usage, get_month_usage


async def resolve_runtime_translation(db: AsyncSession) -> RoutingTranslationProvider:
    credentials = await get_volcengine_credentials(db)
    volcengine = (
        VolcengineTranslationProvider(credentials[0], credentials[1]) if credentials else None
    )
    used = await get_month_usage(db) if credentials else 0
    return RoutingTranslationProvider(volcengine=volcengine, used_chars=used)


async def persist_runtime_usage(db: AsyncSession, provider: TranslationProvider) -> None:
    consume = getattr(provider, "consume_pending_volcengine_chars", None)
    if consume is None:
        return
    pending = int(consume() or 0)
    if pending > 0:
        await add_month_usage(db, pending)


def cache_store_provider_name(provider: TranslationProvider) -> str:
    name = getattr(provider, "last_provider_name", None)
    if isinstance(name, str) and name.strip():
        return name.strip()
    return "google"
