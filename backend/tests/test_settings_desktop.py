"""桌面偏好设置 API 测试。"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_desktop_settings_defaults(client: AsyncClient) -> None:
    res = await client.get("/settings/desktop")
    assert res.status_code == 200
    data = res.json()
    assert data["autostart_enabled"] is False
    assert data["daily_trending_enabled"] is True
    assert data["daily_trending_time"] == "09:00"
    assert data["daily_trending_last_shown_on"] is None


@pytest.mark.asyncio
async def test_desktop_settings_update_roundtrip(client: AsyncClient) -> None:
    res = await client.put(
        "/settings/desktop",
        json={
            "autostart_enabled": True,
            "daily_trending_enabled": False,
            "daily_trending_time": "18:30",
            "daily_trending_last_shown_on": "2026-12-25",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["autostart_enabled"] is True
    assert data["daily_trending_enabled"] is False
    assert data["daily_trending_time"] == "18:30"
    assert data["daily_trending_last_shown_on"] == "2026-12-25"

    again = await client.get("/settings/desktop")
    assert again.status_code == 200
    assert again.json()["daily_trending_time"] == "18:30"


@pytest.mark.asyncio
async def test_desktop_settings_rejects_invalid_time(client: AsyncClient) -> None:
    res = await client.put("/settings/desktop", json={"daily_trending_time": "25:00"})
    assert res.status_code == 400
    assert "HH:MM" in res.json()["detail"]


@pytest.mark.asyncio
async def test_desktop_settings_rejects_invalid_date(client: AsyncClient) -> None:
    res = await client.put(
        "/settings/desktop",
        json={"daily_trending_last_shown_on": "12/25/2026"},
    )
    assert res.status_code == 400
    assert "YYYY-MM-DD" in res.json()["detail"]
