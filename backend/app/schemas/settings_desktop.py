from __future__ import annotations

from pydantic import BaseModel, Field


class DesktopSettingsRead(BaseModel):
    autostart_enabled: bool = Field(False, description="是否开机自启（镜像操作系统状态）")
    daily_trending_enabled: bool = Field(True, description="是否启用每日趋势弹窗")
    daily_trending_time: str = Field("09:00", description="每日趋势弹窗本地时间 HH:MM")
    daily_trending_last_shown_on: str | None = Field(
        None, description="上次自动弹出的本地日期 YYYY-MM-DD"
    )


class DesktopSettingsUpdate(BaseModel):
    autostart_enabled: bool | None = None
    daily_trending_enabled: bool | None = None
    daily_trending_time: str | None = Field(None, max_length=5)
    daily_trending_last_shown_on: str | None = Field(None, max_length=10)
    clear_daily_trending_last_shown_on: bool | None = None
