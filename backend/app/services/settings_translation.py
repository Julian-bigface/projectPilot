"""翻译相关应用设置（目标语言、Provider、火山引擎密钥）。"""

from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.app_settings import AppSetting
from app.services.translation import (
    DEFAULT_PROVIDER,
    DEFAULT_TARGET_LANG,
    SUPPORTED_TARGET_LANGS,
)
from app.services.translation_usage import (
    VOLCENGINE_PROVIDER,
    fallback_threshold_chars,
    get_month_usage,
)

PROVIDER_SETTING_KEY = "translation_provider"
TARGET_LANG_SETTING_KEY = "translation_target_lang"
AUTO_TRANSLATE_DESCRIPTIONS_KEY = "translation_auto_descriptions"
VOLCENGINE_ACCESS_KEY_ID_KEY = "translation_volcengine_access_key_id"
VOLCENGINE_SECRET_ACCESS_KEY_KEY = "translation_volcengine_secret_access_key"


async def _get_setting(db: AsyncSession, key: str) -> str | None:
    row = await db.get(AppSetting, key)
    if row is None or row.value is None:
        return None
    return row.value.strip() or None


async def _set_setting(db: AsyncSession, key: str, value: str) -> None:
    row = await db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


async def _clear_setting(db: AsyncSession, key: str) -> None:
    await db.execute(delete(AppSetting).where(AppSetting.key == key))


def normalize_target_lang(value: str | None) -> str:
    if value and value.strip() in SUPPORTED_TARGET_LANGS:
        return value.strip()
    return DEFAULT_TARGET_LANG


def normalize_provider(value: str | None) -> str:
    if value and value.strip() in {DEFAULT_PROVIDER, VOLCENGINE_PROVIDER}:
        return value.strip()
    return DEFAULT_PROVIDER


def key_preview_last_n(raw: str | None, n: int = 4) -> str | None:
    if not raw or not raw.strip():
        return None
    s = raw.strip()
    if len(s) < n:
        return "*" * len(s)
    return s[-n:]


async def get_volcengine_credentials(db: AsyncSession) -> tuple[str, str] | None:
    access_key_id = await _get_setting(db, VOLCENGINE_ACCESS_KEY_ID_KEY)
    secret_access_key = await _get_setting(db, VOLCENGINE_SECRET_ACCESS_KEY_KEY)
    if access_key_id and secret_access_key:
        return access_key_id, secret_access_key
    return None


async def set_volcengine_credentials(
    db: AsyncSession,
    *,
    access_key_id: str | None = None,
    secret_access_key: str | None = None,
    clear: bool = False,
) -> None:
    if clear:
        await _clear_setting(db, VOLCENGINE_ACCESS_KEY_ID_KEY)
        await _clear_setting(db, VOLCENGINE_SECRET_ACCESS_KEY_KEY)
        return
    if access_key_id is not None:
        if access_key_id.strip():
            await _set_setting(db, VOLCENGINE_ACCESS_KEY_ID_KEY, access_key_id.strip())
        else:
            await _clear_setting(db, VOLCENGINE_ACCESS_KEY_ID_KEY)
    if secret_access_key is not None:
        if secret_access_key.strip():
            await _set_setting(db, VOLCENGINE_SECRET_ACCESS_KEY_KEY, secret_access_key.strip())
        else:
            await _clear_setting(db, VOLCENGINE_SECRET_ACCESS_KEY_KEY)


async def get_translation_provider_name(db: AsyncSession) -> str:
    credentials = await get_volcengine_credentials(db)
    if credentials is None:
        return DEFAULT_PROVIDER
    used = await get_month_usage(db)
    if used >= fallback_threshold_chars():
        return DEFAULT_PROVIDER
    return VOLCENGINE_PROVIDER


async def get_translation_target_lang(db: AsyncSession) -> str:
    return normalize_target_lang(await _get_setting(db, TARGET_LANG_SETTING_KEY))


async def set_translation_target_lang(db: AsyncSession, target_lang: str) -> None:
    normalized = normalize_target_lang(target_lang)
    await _set_setting(db, TARGET_LANG_SETTING_KEY, normalized)


async def get_auto_translate_descriptions(db: AsyncSession) -> bool:
    raw = await _get_setting(db, AUTO_TRANSLATE_DESCRIPTIONS_KEY)
    if raw is None:
        return True
    return raw.lower() not in {"0", "false", "off"}


async def set_auto_translate_descriptions(db: AsyncSession, enabled: bool) -> None:
    await _set_setting(db, AUTO_TRANSLATE_DESCRIPTIONS_KEY, "true" if enabled else "false")


async def resolve_translation_settings_for_read(
    db: AsyncSession,
) -> tuple[str, str]:
    provider = await get_translation_provider_name(db)
    target_lang = await get_translation_target_lang(db)
    return provider, target_lang
