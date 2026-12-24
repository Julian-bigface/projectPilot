"""翻译服务与 API 单元测试（Mock Provider，不依赖 Google 网络）。"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.services.translation.markdown_translate import (
    block_needs_translation,
    join_markdown_display_blocks,
    list_markdown_display_blocks,
    split_markdown_segments,
    translate_markdown,
    translate_markdown_block,
    translate_plain_text,
)
from app.services.translation.provider import TranslationError


class _MockProvider:
    def __init__(self, prefix: str = "[T]") -> None:
        self.prefix = prefix
        self.calls: list[tuple[str, str, str]] = []

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        self.calls.append((text, source_lang, target_lang))
        if not text.strip():
            return text
        return f"{self.prefix}{text}"


class _BatchMockProvider(_MockProvider):
    def __init__(self, prefix: str = "[T]") -> None:
        super().__init__(prefix=prefix)
        self.many_calls: list[list[str]] = []

    def translate_many(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]:
        self.many_calls.append(list(texts))
        return [self.translate(text, source_lang, target_lang) for text in texts]


def test_split_markdown_segments_empty() -> None:
    assert split_markdown_segments("") == []


def test_split_markdown_segments_preserves_code_block() -> None:
    md = "Hello\n\n```python\nprint('x')\n```\n\nWorld"
    segments = split_markdown_segments(md)
    assert len(segments) == 3
    assert segments[0] == ("Hello\n\n", False)
    assert segments[1][1] is True
    assert "print('x')" in segments[1][0]
    assert segments[2] == ("\n\nWorld", False)


def test_translate_markdown_skips_code() -> None:
    provider = _MockProvider()
    md = "Title\n\n```js\nconst x = 1\n```\n\nFooter"
    out = translate_markdown(provider, md, "auto", "zh-CN")
    assert "[T]Title" in out
    assert "Footer" in out
    assert "```js" in out
    assert "[T]const x = 1" not in out


def test_translate_markdown_preserves_html_tags() -> None:
    provider = _MockProvider()
    md = (
        '<p align="right">English | 中文</p>\n'
        '<h1 align="center">OpsKat</h1>\n'
        '<p align="center">Manage servers with AI.</p>'
    )
    out = translate_markdown(provider, md, "auto", "zh-CN")
    assert '<p align="right">' in out
    assert '<h1 align="center">' in out
    assert '<p align="center">' in out
    assert "对齐" not in out
    assert "\uE000" not in out
    assert "[T]" in out
    for call_text, _, _ in provider.calls:
        assert "<p" not in call_text
        assert "<h1" not in call_text


def test_translate_markdown_preserves_inline_code() -> None:
    provider = _MockProvider()
    md = "Use `align=center` in config.\n\nNormal text."
    out = translate_markdown(provider, md, "auto", "zh-CN")
    assert "`align=center`" in out
    assert "[T]" in out


def test_translate_markdown_unwraps_html_fence() -> None:
    provider = _MockProvider()
    md = (
        "Intro paragraph.\n\n"
        "```html\n"
        '<a href="https://example.com"><img src="./screenshot.png" alt="Screenshot" /></a>\n'
        "```\n\n"
        "Footer text."
    )
    out = translate_markdown(provider, md, "auto", "zh-CN")
    assert "```" not in out
    assert '<a href="https://example.com">' in out
    assert 'src="./screenshot.png"' in out
    assert "[T]Intro paragraph." in out
    assert "[T]Footer text." in out
    for call_text, _, _ in provider.calls:
        assert "```" not in call_text


def test_translate_markdown_keeps_python_fence() -> None:
    provider = _MockProvider()
    md = "```python\nprint('x')\n```"
    out = translate_markdown(provider, md, "auto", "zh-CN")
    assert "```python" in out
    assert "print('x')" in out
    assert not provider.calls


def test_list_markdown_display_blocks_splits_paragraphs() -> None:
    md = "First para.\n\nSecond para.\n\n```python\nx = 1\n```\n\nThird."
    blocks = list_markdown_display_blocks(md)
    assert blocks == ["First para.", "Second para.", "```python\nx = 1\n```", "Third."]


def test_block_needs_translation_skips_code_fence() -> None:
    assert not block_needs_translation("```js\nconst a = 1\n```")
    assert block_needs_translation("Hello world")


def test_translate_markdown_block_code_unchanged() -> None:
    provider = _MockProvider()
    block = "```python\nprint(1)\n```"
    assert translate_markdown_block(provider, block, "auto", "zh-CN") == block
    assert not provider.calls


def test_join_markdown_display_blocks() -> None:
    assert join_markdown_display_blocks(["a", "b"]) == "a\n\nb"


def test_translate_preserves_markdown_links_with_inline_code() -> None:
    provider = _MockProvider()
    block = (
        "- [`/grill-me`](./skills/productivity/grill-me/SKILL.md) - for non-code uses\n"
        "- [`/grill-with-docs`](./skills/engineering/grill-with-docs/SKILL.md) - same"
    )
    out = translate_markdown_block(provider, block, "auto", "zh-CN")
    assert "[`/grill-me`](./skills/productivity/grill-me/SKILL.md)" in out
    assert "[`/grill-with-docs`](./skills/engineering/grill-with-docs/SKILL.md)" in out
    for call_text, _, _ in provider.calls:
        assert call_text.strip() not in {"- [", "- ["}
        assert not call_text.strip().startswith("](./")
        assert "[`/grill-me`]" not in call_text


def test_iter_translatable_runs_keeps_markdown_link_intact() -> None:
    from app.services.translation.markdown_translate import _iter_translatable_runs

    line = "- [`/grill-me`](./skills/x/SKILL.md) - for non-code uses"
    pieces = list(_iter_translatable_runs(line))
    preserved = [p for p, keep in pieces if not keep]
    assert any("[`/grill-me`](./skills/x/SKILL.md)" in p for p in preserved)
    assert not any(p.strip() == "- [" for p, t in pieces if t)


def test_should_skip_mt_fragment_list_marker() -> None:
    from app.services.translation.markdown_translate import _should_skip_mt_fragment

    assert _should_skip_mt_fragment("- ")
    assert _should_skip_mt_fragment(" - ")
    assert not _should_skip_mt_fragment(" - for non-code uses")


def test_translate_plain_text_empty_raises() -> None:
    provider = _MockProvider()
    with pytest.raises(TranslationError):
        translate_plain_text(provider, "   ", "auto", "zh-CN")


def test_translate_plain_text_ok() -> None:
    provider = _MockProvider()
    assert translate_plain_text(provider, "Hello", "auto", "zh-CN") == "[T]Hello"


def test_translate_preserves_heading_marker_space() -> None:
    provider = _MockProvider()
    out = translate_markdown_block(provider, "# Fire-Flyer File System (3FS)", "auto", "zh-CN")
    assert out.startswith("# ")
    assert "[T]Fire-Flyer File System (3FS)" in out
    for call_text, _, _ in provider.calls:
        assert not call_text.lstrip().startswith("#")


def test_translate_preserves_nested_badge_links() -> None:
    provider = _MockProvider()
    block = (
        "[![License](https://img.shields.io/badge/LICENSE-MIT-blue.svg)](LICENSE)\n"
        "[![Paper](https://img.shields.io/badge/Paper-PDF-b31b1b.svg)](docs/3fs_paper.pdf)"
    )
    out = translate_markdown_block(provider, block, "auto", "zh-CN")
    license_badge = "[![License](https://img.shields.io/badge/LICENSE-MIT-blue.svg)](LICENSE)"
    paper_badge = "[![Paper](https://img.shields.io/badge/Paper-PDF-b31b1b.svg)](docs/3fs_paper.pdf)"
    assert license_badge in out
    assert paper_badge in out
    for call_text, _, _ in provider.calls:
        assert "LICENSE" not in call_text
        assert "3fs_paper.pdf" not in call_text
        assert "](" not in call_text


def test_translate_preserves_gfm_alert_and_blockquote() -> None:
    provider = _MockProvider()
    block = (
        "> [!NOTE]\n"
        "> Compared with `main`, this branch adds support."
    )
    out = translate_markdown_block(provider, block, "auto", "zh-CN")
    assert out.startswith("> [!NOTE]\n> ")
    assert "`main`" in out
    for call_text, _, _ in provider.calls:
        assert "[!NOTE]" not in call_text
        assert not call_text.lstrip().startswith(">")


def test_translate_preserves_nested_list_markers() -> None:
    provider = _MockProvider()
    block = (
        "- Performance and Usability\n"
        "  - **Disaggregated Architecture**: Combines throughput."
    )
    out = translate_markdown_block(provider, block, "auto", "zh-CN")
    assert out.startswith("- ")
    assert "\n  - " in out
    for call_text, _, _ in provider.calls:
        assert not call_text.startswith("-")
        assert not call_text.startswith("  -")


def test_translate_markdown_block_batches_translatable_runs() -> None:
    provider = _BatchMockProvider()
    block = "Use `align=center` and see [docs](https://example.com) for details."
    out = translate_markdown_block(provider, block, "auto", "zh-CN")
    assert "`align=center`" in out
    assert "[docs](https://example.com)" in out
    assert "[T]" in out
    assert len(provider.many_calls) == 1
    assert len(provider.many_calls[0]) >= 2
    assert provider.calls == [(text, "auto", "zh-CN") for text in provider.many_calls[0]]


def test_translate_markdown_batches_runs_across_blocks() -> None:
    from app.services.translation.markdown_translate import translate_markdown_blocks

    provider = _BatchMockProvider(prefix="R:")
    blocks = [
        "First paragraph.",
        "See [docs](https://example.com) and `code` now.",
        "```python\nx = 1\n```",
        "Last paragraph.",
    ]
    out = translate_markdown_blocks(provider, blocks, "auto", "zh-CN")
    assert out[0] == "R:First paragraph."
    assert "[docs](https://example.com)" in out[1]
    assert "`code`" in out[1]
    assert out[2] == "```python\nx = 1\n```"
    assert out[3] == "R:Last paragraph."
    assert len(provider.many_calls) == 1
    assert "```python" not in "".join(provider.many_calls[0])


async def _create_project(client: AsyncClient) -> int:
    res = await client.post(
        "/projects",
        json={
            "github_url": "https://github.com/o/r",
            "name": "r",
            "full_name": "o/r",
            "description": "English description",
        },
    )
    assert res.status_code == 201
    return res.json()["id"]


@pytest.mark.asyncio
async def test_settings_translation_get_put(client: AsyncClient) -> None:
    res = await client.get("/settings/translation")
    assert res.status_code == 200
    data = res.json()
    assert data["provider"] == "google"
    assert data["target_lang"] == "zh-CN"
    assert data["has_volcengine_keys"] is False
    assert data["quota"]["quota_chars"] == 2_000_000

    res = await client.put("/settings/translation", json={"target_lang": "en"})
    assert res.status_code == 200
    assert res.json()["target_lang"] == "en"


@pytest.mark.asyncio
async def test_patch_description_translated(client: AsyncClient) -> None:
    project_id = await _create_project(client)
    res = await client.patch(
        f"/projects/{project_id}",
        json={"description_translated": "中文简介"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["description_translated"] == "中文简介"


@pytest.mark.asyncio
async def test_post_translate_description(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    project_id = await _create_project(client)

    mock = _MockProvider(prefix="ZH:")

    async def _fake_resolve(_db):
        return mock

    monkeypatch.setattr(
        "app.domains.library.services.project_translate.resolve_runtime_translation",
        _fake_resolve,
    )

    res = await client.post(
        f"/projects/{project_id}/translate",
        json={"fields": ["description"]},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["description"] == "ZH:English description"
    assert body["translation_target_lang"] == "zh-CN"


@pytest.mark.asyncio
async def test_post_translate_readme(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    project_id = await _create_project(client)

    async def _fake_ensure_readme(_db, _project):
        return "# Title\n\nBody text"

    mock = _MockProvider(prefix="R:")

    monkeypatch.setattr(
        "app.domains.library.services.project_translate.ensure_default_readme_content",
        _fake_ensure_readme,
    )

    async def _fake_resolve(_db):
        return mock

    monkeypatch.setattr(
        "app.domains.library.services.project_translate.resolve_runtime_translation",
        _fake_resolve,
    )

    res = await client.post(
        f"/projects/{project_id}/translate",
        json={"fields": ["readme"]},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["readme_translated"] is not None
    assert "# R:Title" in body["readme_translated"]
    assert "Body text" in body["readme_translated"]


@pytest.mark.asyncio
async def test_post_translate_text_ephemeral(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock = _MockProvider(prefix="ZH:")

    async def _fake_resolve(_db):
        return mock

    monkeypatch.setattr(
        "app.services.translation_ephemeral.resolve_runtime_translation",
        _fake_resolve,
    )

    res = await client.post(
        "/translation/translate-text",
        json={"content": "Hello world"},
    )
    assert res.status_code == 200
    assert res.json()["translated"] == "ZH:Hello world"


@pytest.mark.asyncio
async def test_translate_text_uses_local_cache(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock = _MockProvider(prefix="ZH:")

    async def _fake_resolve(_db):
        return mock

    monkeypatch.setattr(
        "app.services.translation_ephemeral.resolve_runtime_translation",
        _fake_resolve,
    )

    for _ in range(2):
        res = await client.post("/translation/translate-text", json={"content": "Hello cache"})
        assert res.status_code == 200
        assert res.json()["translated"] == "ZH:Hello cache"
    assert len(mock.calls) == 1


class _FlakyProvider(_MockProvider):
    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        if "bad" in text:
            raise TranslationError("rate limited")
        return super().translate(text, source_lang, target_lang)


@pytest.mark.asyncio
async def test_translate_texts_batch_partial_failure_and_cache(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock = _FlakyProvider(prefix="ZH:")

    async def _fake_resolve(_db):
        return mock

    monkeypatch.setattr(
        "app.services.translation_ephemeral.resolve_runtime_translation",
        _fake_resolve,
    )

    res = await client.post(
        "/translation/translate-texts",
        json={"contents": ["Hello", "bad one", "Hello", "World"]},
    )
    assert res.status_code == 200
    items = res.json()["items"]
    assert [i["translated"] for i in items] == ["ZH:Hello", None, "ZH:Hello", "ZH:World"]
    assert [i["source"] for i in items] == ["Hello", "bad one", "Hello", "World"]
    calls_after_first = len(mock.calls)
    assert calls_after_first == 2

    res2 = await client.post("/translation/translate-texts", json={"contents": ["World", "Hello"]})
    assert [i["translated"] for i in res2.json()["items"]] == ["ZH:World", "ZH:Hello"]
    assert len(mock.calls) == calls_after_first


@pytest.mark.asyncio
async def test_readme_blocks_cached_partial_hit(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock = _MockProvider(prefix="R:")

    async def _fake_resolve(_db):
        return mock

    monkeypatch.setattr(
        "app.services.translation_ephemeral.resolve_runtime_translation",
        _fake_resolve,
    )

    res = await client.post("/translation/translate-readme-block", json={"content": "First para."})
    assert res.status_code == 200

    md = "First para.\n\nSecond para.\n\n```python\nx = 1\n```"
    res = await client.post("/translation/readme-blocks/cached", json={"content": md})
    assert res.status_code == 200
    data = res.json()
    assert data["blocks"] == ["First para.", "Second para.", "```python\nx = 1\n```"]
    assert data["translated"] == ["R:First para.", None, "```python\nx = 1\n```"]


@pytest.mark.asyncio
async def test_settings_translation_auto_translate_toggle(client: AsyncClient) -> None:
    res = await client.get("/settings/translation")
    assert res.json()["auto_translate_descriptions"] is True

    res = await client.put("/settings/translation", json={"auto_translate_descriptions": False})
    assert res.status_code == 200
    body = res.json()
    assert body["auto_translate_descriptions"] is False
    assert body["target_lang"] == "zh-CN"


@pytest.mark.asyncio
async def test_post_translate_text_empty_rejected(client: AsyncClient) -> None:
    res = await client.post("/translation/translate-text", json={"content": "   "})
    assert res.status_code == 422


async def test_post_readme_blocks_ephemeral(client: AsyncClient) -> None:
    res = await client.post(
        "/translation/readme-blocks",
        json={"content": "# Title\n\nHello **world**"},
    )
    assert res.status_code == 200
    blocks = res.json()["blocks"]
    assert isinstance(blocks, list)
    assert len(blocks) >= 1


@pytest.mark.asyncio
async def test_post_translate_readme_block_ephemeral(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_block(_db, content: str) -> str:
        return f"translated:{content[:20]}"

    monkeypatch.setattr(
        "app.api.translation.translate_readme_block_ephemeral",
        fake_block,
    )
    res = await client.post(
        "/translation/translate-readme-block",
        json={"content": "Hello readme"},
    )
    assert res.status_code == 200
    assert res.json()["translated"].startswith("translated:")


@pytest.mark.asyncio
async def test_translate_readme_blocks_batch_uses_cache_and_one_provider(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock = _BatchMockProvider(prefix="R:")
    resolve_count = 0

    async def _fake_resolve(_db):
        nonlocal resolve_count
        resolve_count += 1
        return mock

    monkeypatch.setattr(
        "app.services.translation_ephemeral.resolve_runtime_translation",
        _fake_resolve,
    )

    first = await client.post(
        "/translation/translate-readme-blocks",
        json={"contents": ["First para.", "Second para."]},
    )
    assert first.status_code == 200
    assert first.json()["translated"] == ["R:First para.", "R:Second para."]
    assert resolve_count == 1
    assert len(mock.many_calls) == 1

    second = await client.post(
        "/translation/translate-readme-blocks",
        json={"contents": ["First para.", "Third para."]},
    )
    assert second.status_code == 200
    assert second.json()["translated"] == ["R:First para.", "R:Third para."]
    assert resolve_count == 2
    assert mock.many_calls[-1] == ["Third para."]
