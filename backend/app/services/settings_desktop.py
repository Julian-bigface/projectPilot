"""桌面偏好设置：开机自启镜像、每日趋势弹窗。"""

from __future__ import annotations

import re
from datetime import date

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.app_settings import AppSetting
from app.schemas.settings_desktop import DesktopSettingsRead

AUTOSTART_ENABLED_KEY = "desktop_autostart_enabled"
DAILY_TRENDING_ENABLED_KEY = "desktop_daily_trending_enabled"
DAILY_TRENDING_TIME_KEY = "desktop_daily_trending_time"
DAILY_TRENDING_LAST_SHOWN_ON_KEY = "desktop_daily_trending_last_shown_on"

DEFAULT_DAILY_TRENDING_TIME = "09:00"
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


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


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def normalize_daily_trending_time(value: str | None) -> str:
    if value and _TIME_RE.fullmatch(value.strip()):
        return value.strip()
    return DEFAULT_DAILY_TRENDING_TIME


def is_valid_daily_trending_time(value: str) -> bool:
    return bool(_TIME_RE.fullmatch(value.strip()))


def is_valid_local_date(value: str) -> bool:
    text = value.strip()
    if not _DATE_RE.fullmatch(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


async def get_desktop_settings(db: AsyncSession) -> DesktopSettingsRead:
    last_shown = await _get_setting(db, DAILY_TRENDING_LAST_SHOWN_ON_KEY)
    if last_shown and not is_valid_local_date(last_shown):
        last_shown = None
    return DesktopSettingsRead(
        autostart_enabled=_parse_bool(await _get_setting(db, AUTOSTART_ENABLED_KEY), False),
        daily_trending_enabled=_parse_bool(
            await _get_setting(db, DAILY_TRENDING_ENABLED_KEY), True
        ),
        daily_trending_time=normalize_daily_trending_time(
            await _get_setting(db, DAILY_TRENDING_TIME_KEY)
        ),
        daily_trending_last_shown_on=last_shown,
    )


async def set_autostart_enabled(db: AsyncSession, enabled: bool) -> None:
    await _set_setting(db, AUTOSTART_ENABLED_KEY, "true" if enabled else "false")


async def set_daily_trending_enabled(db: AsyncSession, enabled: bool) -> None:
    await _set_setting(db, DAILY_TRENDING_ENABLED_KEY, "true" if enabled else "false")


async def set_daily_trending_time(db: AsyncSession, value: str) -> None:
    await _set_setting(db, DAILY_TRENDING_TIME_KEY, value.strip())


async def set_daily_trending_last_shown_on(db: AsyncSession, value: str | None) -> None:
    if value is None or not value.strip():
        await _clear_setting(db, DAILY_TRENDING_LAST_SHOWN_ON_KEY)
        return
    await _set_setting(db, DAILY_TRENDING_LAST_SHOWN_ON_KEY, value.strip())
