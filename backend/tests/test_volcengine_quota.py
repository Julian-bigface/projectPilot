"""火山引擎签名、额度回退与设置接口。"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient

from app.services.translation.provider import TranslationError
from app.services.translation.routing_provider import RoutingTranslationProvider
from app.services.translation.volcengine_sign import sign_headers
from app.services.translation_usage import (
    VOLCENGINE_MONTHLY_FREE_CHARS,
    fallback_threshold_chars,
    quota_snapshot,
)


class _PrefixProvider:
    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        self.calls: list[str] = []

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        self.calls.append(text)
        return f"{self.prefix}{text}"


class _FailingProvider:
    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        raise TranslationError("volc down")


def test_quota_snapshot_fallback_threshold() -> None:
    below = quota_snapshot(fallback_threshold_chars() - 1)
    at = quota_snapshot(fallback_threshold_chars())
    assert below["fallback_active"] is False
    assert at["fallback_active"] is True
    assert at["quota_chars"] == VOLCENGINE_MONTHLY_FREE_CHARS


def test_routing_uses_volcengine_below_threshold() -> None:
    volc = _PrefixProvider("V:")
    google = _PrefixProvider("G:")
    provider = RoutingTranslationProvider(
        volcengine=volc,  # type: ignore[arg-type]
        used_chars=0,
        google=google,
    )
    assert provider.translate("Hello", "en", "zh-CN") == "V:Hello"
    assert provider.last_provider_name == "volcengine"
    assert provider.consume_pending_volcengine_chars() == 5
    assert google.calls == []


def test_routing_falls_back_near_quota() -> None:
    volc = _PrefixProvider("V:")
    google = _PrefixProvider("G:")
    provider = RoutingTranslationProvider(
        volcengine=volc,  # type: ignore[arg-type]
        used_chars=fallback_threshold_chars(),
        google=google,
    )
    assert provider.translate("Hello", "en", "zh-CN") == "G:Hello"
    assert provider.last_provider_name == "google"
    assert volc.calls == []
    assert provider.consume_pending_volcengine_chars() == 0


def test_routing_falls_back_when_chunk_would_cross_threshold() -> None:
    volc = _PrefixProvider("V:")
    google = _PrefixProvider("G:")
    provider = RoutingTranslationProvider(
        volcengine=volc,  # type: ignore[arg-type]
        used_chars=fallback_threshold_chars() - 3,
        google=google,
    )
    assert provider.translate("Hello", "en", "zh-CN") == "G:Hello"
    assert volc.calls == []


def test_routing_translate_many_uses_volcengine_batch() -> None:
    class _BatchVolc(_PrefixProvider):
        def __init__(self) -> None:
            super().__init__("V:")
            self.many_calls: list[list[str]] = []

        def translate_many(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]:
            self.many_calls.append(list(texts))
            return [self.translate(text, source_lang, target_lang) for text in texts]

    volc = _BatchVolc()
    google = _PrefixProvider("G:")
    provider = RoutingTranslationProvider(
        volcengine=volc,  # type: ignore[arg-type]
        used_chars=0,
        google=google,
    )
    assert provider.translate_many(["Hello", "World"], "en", "zh-CN") == ["V:Hello", "V:World"]
    assert volc.many_calls == [["Hello", "World"]]
    assert google.calls == []
    assert provider.consume_pending_volcengine_chars() == 10


def test_routing_falls_back_when_volcengine_fails() -> None:
    google = _PrefixProvider("G:")
    provider = RoutingTranslationProvider(
        volcengine=_FailingProvider(),  # type: ignore[arg-type]
        used_chars=0,
        google=google,
    )
    assert provider.translate("Hello", "en", "zh-CN") == "G:Hello"
    assert provider.consume_pending_volcengine_chars() == 0


def test_volcengine_translate_many_packs_text_list_and_reuses_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from app.services.translation.volcengine_provider import VolcengineTranslationProvider

    posts: list[list[str]] = []

    class _FakeResponse:
        status_code = 200

        def __init__(self, texts: list[str]) -> None:
            self._texts = texts

        def json(self) -> dict[str, object]:
            return {"TranslationList": [{"Translation": f"ZH:{text}"} for text in self._texts]}

    class _FakeClient:
        created = 0

        def __init__(self, *args: object, **kwargs: object) -> None:
            type(self).created += 1

        def post(self, url: str, content: bytes, headers: dict[str, str]) -> _FakeResponse:
            payload = json.loads(content.decode("utf-8"))
            texts = list(payload["TextList"])
            posts.append(texts)
            return _FakeResponse(texts)

        def close(self) -> None:
            return None

    monkeypatch.setattr(
        "app.services.translation.volcengine_provider.httpx.Client",
        _FakeClient,
    )
    VolcengineTranslationProvider.reset_shared_client()
    provider = VolcengineTranslationProvider("AKLTTEST", "secret")
    texts = [f"Sentence {i} for batch." for i in range(18)]
    translated = provider.translate_many(texts, "en", "zh-CN")
    assert translated == [f"ZH:{text}" for text in texts]
    assert [len(batch) for batch in posts] == [16, 2]
    assert provider.translate("Hello again", "en", "zh-CN") == "ZH:Hello again"
    assert _FakeClient.created == 1
    VolcengineTranslationProvider.reset_shared_client()


def test_volcengine_sign_includes_required_headers() -> None:
    headers = sign_headers(
        method="POST",
        host="translate.volcengineapi.com",
        path="/",
        query="Action=TranslateText&Version=2020-06-01",
        body=b'{"TargetLanguage":"zh","TextList":["Hello"]}',
        access_key_id="AKLTTEST",
        secret_access_key="secret",
        region="cn-north-1",
        service="translate",
        now=datetime(2026, 3, 29, 18, 9, 37, tzinfo=UTC),
    )
    assert headers["X-Date"] == "20260329T180937Z"
    assert headers["Authorization"].startswith("HMAC-SHA256 Credential=AKLTTEST/")
    assert "SignedHeaders=content-type;host;x-content-sha256;x-date" in headers["Authorization"]


@pytest.mark.asyncio
async def test_settings_save_volcengine_keys_without_leaking_secret(client: AsyncClient) -> None:
    res = await client.put(
        "/settings/translation",
        json={
            "volcengine_access_key_id": "AKLTTESTKEY1234",
            "volcengine_secret_access_key": "super-secret-value",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["has_volcengine_keys"] is True
    assert data["volcengine_access_key_preview"] == "1234"
    assert data["provider"] == "volcengine"
    assert "super-secret-value" not in res.text
    assert data["quota"]["quota_chars"] == 2_000_000
    assert data["quota"]["fallback_threshold_ratio"] == 0.9

    cleared = await client.put("/settings/translation", json={"clear_volcengine_keys": True})
    assert cleared.status_code == 200
    assert cleared.json()["has_volcengine_keys"] is False
    assert cleared.json()["provider"] == "google"


@pytest.mark.asyncio
async def test_translate_counts_volcengine_usage(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await client.put(
        "/settings/translation",
        json={
            "volcengine_access_key_id": "AKLTTESTKEY1234",
            "volcengine_secret_access_key": "super-secret-value",
        },
    )

    def _fake_translate(self, text: str, source_lang: str, target_lang: str) -> str:
        return f"ZH:{text}"

    def _fake_translate_many(
        self, texts: list[str], source_lang: str, target_lang: str
    ) -> list[str]:
        return [_fake_translate(self, text, source_lang, target_lang) for text in texts]

    monkeypatch.setattr(
        "app.services.translation.volcengine_provider.VolcengineTranslationProvider.translate",
        _fake_translate,
    )
    monkeypatch.setattr(
        "app.services.translation.volcengine_provider.VolcengineTranslationProvider.translate_many",
        _fake_translate_many,
    )

    res = await client.post("/translation/translate-text", json={"content": "Hello"})
    assert res.status_code == 200
    assert res.json()["translated"] == "ZH:Hello"

    settings = await client.get("/settings/translation")
    assert settings.json()["quota"]["used_chars"] == 5

    cached = await client.post("/translation/translate-text", json={"content": "Hello"})
    assert cached.status_code == 200
    settings_again = await client.get("/settings/translation")
    assert settings_again.json()["quota"]["used_chars"] == 5
