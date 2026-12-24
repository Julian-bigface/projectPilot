"""封面风格 AI 调整版本历史测试。"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.cover_style_revision import (
    CoverStyleRevisionSnapshot,
    create_revision_after_ai_refine,
    get_revision,
    list_revisions,
    snapshot_template_equal,
)
from app.services.cover_style_presets import ColorTokens, FontTokens
from app.services.cover_style_store import create_style
from app.services.readme_cover_storage import (
    cover_absolute_path,
    save_style_example_png,
    style_revision_example_relative_path,
)
from tests.conftest import make_test_cover_png
from tests.test_content_factory import _create_library_and_project


def _revision_payload(*, instruction: str = "调亮配色", prompt_prefix: str = "1242x1660") -> dict:
    return {
        "instruction": instruction,
        "prompt_prefix": prompt_prefix,
        "prompt_template": "Cover for {project_name}",
        "negative_prompt": "bad text",
        "color_tokens": {},
        "font_tokens": {},
        "style_report": "测试报告",
    }


@pytest.mark.asyncio
async def test_create_list_get_revision_via_api(
    client: AsyncClient, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(
        "app.services.readme_cover_storage.settings.content_factory_assets_dir",
        str(tmp_path),
    )

    lib_id, _ = await _create_library_and_project(client)
    base = f"/project-libraries/{lib_id}/content-factory"

    create_res = await client.post(
        f"{base}/cover-styles",
        json={
            "label": "版本测试风格",
            "prompt_prefix": "1242x1660 vertical",
            "prompt_template": "{project_name}",
            "negative_prompt": "blur",
        },
    )
    assert create_res.status_code == 201
    style_id = create_res.json()["id"]

    example_path = save_style_example_png(
        make_test_cover_png(), style_id=style_id, force=True
    )
    assert cover_absolute_path(example_path).is_file()

    post_res = await client.post(
        f"{base}/cover-styles/{style_id}/revisions",
        json=_revision_payload(instruction="第一次 AI 调整"),
    )
    assert post_res.status_code == 201
    created = post_res.json()
    revision_id = created["id"]
    assert created["revision_index"] == 1
    assert created["source"] == "ai_refine"
    assert created["instruction"] == "第一次 AI 调整"
    assert created["example_image_url"]

    user_save_res = await client.post(
        f"{base}/cover-styles/{style_id}/revisions",
        json={**_revision_payload(instruction="保存修改"), "source": "user_save"},
    )
    assert user_save_res.status_code == 201
    assert user_save_res.json()["source"] == "user_save"
    assert user_save_res.json()["revision_index"] == 2

    list_res = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert len(items) == 2
    assert items[0]["source"] == "user_save"
    assert items[0]["revision_index"] == 2
    by_id = {item["id"]: item for item in items}
    assert revision_id in by_id
    assert by_id[revision_id]["example_image_url"]

    get_res = await client.get(
        f"{base}/cover-styles/{style_id}/revisions/{revision_id}"
    )
    assert get_res.status_code == 200
    detail = get_res.json()
    assert detail["prompt_prefix"] == "1242x1660"
    assert detail["style_report"] == "测试报告"

    example_res = await client.get(
        f"{base}/cover-styles/{style_id}/revisions/{revision_id}/example"
    )
    assert example_res.status_code == 200
    assert example_res.headers["content-type"].startswith("image/")

    rev_relative = style_revision_example_relative_path(
        style_id=style_id, revision_id=revision_id
    )
    assert cover_absolute_path(rev_relative).is_file()


@pytest.mark.asyncio
async def test_delete_revision_via_api(
    client: AsyncClient, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(
        "app.services.readme_cover_storage.settings.content_factory_assets_dir",
        str(tmp_path),
    )

    lib_id, _ = await _create_library_and_project(client)
    base = f"/project-libraries/{lib_id}/content-factory"

    create_res = await client.post(
        f"{base}/cover-styles",
        json={
            "label": "删除版本测试",
            "prompt_prefix": "1242x1660 vertical",
            "prompt_template": "{project_name}",
            "negative_prompt": "blur",
        },
    )
    assert create_res.status_code == 201
    style_id = create_res.json()["id"]

    save_style_example_png(make_test_cover_png(), style_id=style_id, force=True)

    post_res = await client.post(
        f"{base}/cover-styles/{style_id}/revisions",
        json=_revision_payload(),
    )
    assert post_res.status_code == 201
    revision_id = post_res.json()["id"]
    rev_relative = style_revision_example_relative_path(
        style_id=style_id, revision_id=revision_id
    )
    assert cover_absolute_path(rev_relative).is_file()

    del_res = await client.delete(
        f"{base}/cover-styles/{style_id}/revisions/{revision_id}"
    )
    assert del_res.status_code == 204

    list_res = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    assert list_res.status_code == 200
    assert list_res.json()["items"] == []
    assert not cover_absolute_path(rev_relative).is_file()


@pytest.mark.asyncio
async def test_revision_prunes_oldest_over_limit(db_session: AsyncSession, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.readme_cover_storage.settings.content_factory_assets_dir",
        str(tmp_path),
    )

    library_id = 1
    style_id = "manual-rev-prune-ab12cd"
    await create_style(
        db_session,
        library_id=library_id,
        style_id=style_id,
        label="裁剪测试",
        source="manual",
        prompt_prefix="prefix",
        prompt_template="template",
        negative_prompt="bad",
    )
    save_style_example_png(make_test_cover_png(), style_id=style_id, force=True)
    await db_session.commit()

    snapshot = CoverStyleRevisionSnapshot(
        design_analysis=None,
        prompt_prefix="p",
        prompt_template="t",
        negative_prompt="n",
        color_tokens=ColorTokens(),
        font_tokens=FontTokens(),
        style_report=None,
    )

    for i in range(21):
        await create_revision_after_ai_refine(
            db_session,
            library_id=library_id,
            style_id=style_id,
            instruction=f"rev-{i}",
            snapshot=snapshot,
        )
        await db_session.commit()

    rows = await list_revisions(db_session, style_id=style_id)
    assert len(rows) == 20
    indices = sorted(row.revision_index for row in rows)
    assert indices == list(range(2, 22))

    oldest = await get_revision(db_session, style_id=style_id, revision_id=1)
    assert oldest is None


def test_snapshot_template_equal_ignores_style_report() -> None:
    base = dict(
        design_analysis=None,
        prompt_prefix="a",
        prompt_template="b",
        negative_prompt="c",
        color_tokens=ColorTokens(),
        font_tokens=FontTokens(),
    )
    left = CoverStyleRevisionSnapshot(**base, style_report="old")
    right = CoverStyleRevisionSnapshot(**base, style_report="new")
    assert snapshot_template_equal(left, right)

    changed = CoverStyleRevisionSnapshot(**{**base, "prompt_template": "x"}, style_report="old")
    assert not snapshot_template_equal(left, changed)


@pytest.mark.asyncio
async def test_preview_record_revision_false_skips_rail(
    client: AsyncClient, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(
        "app.services.readme_cover_storage.settings.content_factory_assets_dir",
        str(tmp_path),
    )

    async def _fake_generate(db, **kwargs):
        style_id = kwargs["style_id"]
        library_id = kwargs["library_id"]
        return save_style_example_png(
            make_test_cover_png(),
            library_id=library_id,
            style_id=style_id,
            force=True,
        )

    monkeypatch.setattr(
        "app.api.content_factory.generate_style_example_image",
        _fake_generate,
    )

    lib_id, _ = await _create_library_and_project(client)
    base = f"/project-libraries/{lib_id}/content-factory"
    create_res = await client.post(
        f"{base}/cover-styles",
        json={
            "label": "无轨预览",
            "prompt_prefix": "1242x1660",
            "prompt_template": "{project_name}",
            "negative_prompt": "blur",
        },
    )
    assert create_res.status_code == 201
    style_id = create_res.json()["id"]

    preview_res = await client.post(
        f"{base}/cover-styles/{style_id}/preview",
        json={"force": True, "record_revision": False},
    )
    assert preview_res.status_code == 200

    list_res = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    assert list_res.status_code == 200
    assert list_res.json()["items"] == []


@pytest.mark.asyncio
async def test_preview_without_rail_node_creates_first_generation(
    client: AsyncClient, tmp_path, monkeypatch
) -> None:
    """无历史节点时，首次 preview 写入第一次生成大点；同模板再 preview 刷新不另起。"""
    monkeypatch.setattr(
        "app.services.readme_cover_storage.settings.content_factory_assets_dir",
        str(tmp_path),
    )

    async def _fake_generate(db, **kwargs):
        style_id = kwargs["style_id"]
        library_id = kwargs["library_id"]
        from app.services.cover_style_store import get_style_row, update_style

        relative = save_style_example_png(
            make_test_cover_png(),
            library_id=library_id,
            style_id=style_id,
            force=True,
        )
        row = await get_style_row(db, library_id=library_id, style_id=style_id)
        if row is not None:
            await update_style(db, row, example_image_path=relative)
        return relative

    monkeypatch.setattr(
        "app.api.content_factory.generate_style_example_image",
        _fake_generate,
    )

    lib_id, _ = await _create_library_and_project(client)
    base = f"/project-libraries/{lib_id}/content-factory"
    create_res = await client.post(
        f"{base}/cover-styles",
        json={
            "label": "第一次生成",
            "prompt_prefix": "1242x1660",
            "prompt_template": "Cover for {project_name}",
            "negative_prompt": "blur",
        },
    )
    assert create_res.status_code == 201
    style_id = create_res.json()["id"]

    first = await client.post(
        f"{base}/cover-styles/{style_id}/preview",
        json={"force": True},
    )
    assert first.status_code == 200
    list_res = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    items = list_res.json()["items"]
    assert len(items) == 1
    assert items[0]["source"] == "preview"
    first_id = items[0]["id"]

    same = await client.post(
        f"{base}/cover-styles/{style_id}/preview",
        json={"force": True},
    )
    assert same.status_code == 200
    mid = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    assert len(mid.json()["items"]) == 1
    assert mid.json()["items"][0]["id"] == first_id

    changed = await client.post(
        f"{base}/cover-styles/{style_id}/preview",
        json={
            "force": True,
            "prompt_template": "CHANGED {project_name}",
        },
    )
    assert changed.status_code == 200
    after = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    assert len(after.json()["items"]) == 2
    assert after.json()["items"][0]["source"] == "preview"
    assert after.json()["items"][1]["id"] == first_id


@pytest.mark.asyncio
async def test_preview_same_template_refreshes_latest_generation(
    client: AsyncClient, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(
        "app.services.readme_cover_storage.settings.content_factory_assets_dir",
        str(tmp_path),
    )

    async def _fake_generate(db, **kwargs):
        style_id = kwargs["style_id"]
        library_id = kwargs["library_id"]
        from app.services.cover_style_store import get_style_row, update_style

        relative = save_style_example_png(
            make_test_cover_png(),
            library_id=library_id,
            style_id=style_id,
            force=True,
        )
        row = await get_style_row(db, library_id=library_id, style_id=style_id)
        if row is not None:
            await update_style(db, row, example_image_path=relative)
        return relative

    monkeypatch.setattr(
        "app.api.content_factory.generate_style_example_image",
        _fake_generate,
    )

    lib_id, _ = await _create_library_and_project(client)
    base = f"/project-libraries/{lib_id}/content-factory"
    create_res = await client.post(
        f"{base}/cover-styles",
        json={
            "label": "同模板重生",
            "prompt_prefix": "1242x1660",
            "prompt_template": "Cover for {project_name}",
            "negative_prompt": "blur",
        },
    )
    assert create_res.status_code == 201
    style_id = create_res.json()["id"]

    first = await client.post(
        f"{base}/cover-styles/{style_id}/preview",
        json={"force": True},
    )
    assert first.status_code == 200
    mid = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    assert len(mid.json()["items"]) == 1
    assert mid.json()["items"][0]["source"] == "preview"
    gen_id = mid.json()["items"][0]["id"]

    # 中间插入保存小点（模板已改），不应挡住「相对上次生成」的比较。
    user_save = await client.post(
        f"{base}/cover-styles/{style_id}/revisions",
        json={
            **_revision_payload(instruction="保存修改"),
            "source": "user_save",
            "prompt_prefix": "1242x1660",
            "prompt_template": "Cover for {project_name} UPDATED",
            "negative_prompt": "blur",
        },
    )
    assert user_save.status_code == 201

    # 同「上次生成」模板 → 刷新生成大点，不另起
    same = await client.post(
        f"{base}/cover-styles/{style_id}/preview",
        json={
            "force": True,
            "prompt_prefix": "1242x1660",
            "prompt_template": "Cover for {project_name}",
            "negative_prompt": "blur",
        },
    )
    assert same.status_code == 200
    after_same = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    assert len(after_same.json()["items"]) == 2
    previews = [i for i in after_same.json()["items"] if i["source"] == "preview"]
    assert len(previews) == 1
    assert previews[0]["id"] == gen_id

    # 相对上次生成模板已变 → 新增大点（即使最新轨点是 user_save）
    changed = await client.post(
        f"{base}/cover-styles/{style_id}/preview",
        json={
            "force": True,
            "prompt_prefix": "1242x1660",
            "prompt_template": "Cover for {project_name} UPDATED",
            "negative_prompt": "blur",
        },
    )
    assert changed.status_code == 200
    final = await client.get(f"{base}/cover-styles/{style_id}/revisions")
    items = final.json()["items"]
    previews = [i for i in items if i["source"] == "preview"]
    assert len(previews) == 2
    assert items[0]["source"] == "preview"
    assert items[0]["id"] != gen_id


@pytest.mark.asyncio
async def test_concurrent_create_revision_unique_indexes(
    db_session: AsyncSession, tmp_path, monkeypatch
) -> None:
    """Concurrent writers must get distinct revision_index under UNIQUE."""
    import asyncio

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.domains.library.models.library import ProjectLibrary

    monkeypatch.setattr(
        "app.services.readme_cover_storage.settings.content_factory_assets_dir",
        str(tmp_path),
    )

    lib = ProjectLibrary(name="concurrent-rev-lib")
    db_session.add(lib)
    await db_session.flush()
    library_id = lib.id
    style_id = "concurrent-rev-style"

    await create_style(
        db_session,
        library_id=library_id,
        style_id=style_id,
        label="并发测试",
        source="manual",
        prompt_prefix="prefix",
        prompt_template="template",
        negative_prompt="bad",
    )
    save_style_example_png(make_test_cover_png(), style_id=style_id, force=True)
    await db_session.commit()

    snapshot = CoverStyleRevisionSnapshot(
        design_analysis=None,
        prompt_prefix="p",
        prompt_template="t",
        negative_prompt="n",
        color_tokens=ColorTokens(),
        font_tokens=FontTokens(),
        style_report=None,
    )

    engine = db_session.bind
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _write_one(tag: str) -> int:
        async with session_factory() as db:
            row = await create_revision_after_ai_refine(
                db,
                library_id=library_id,
                style_id=style_id,
                instruction=f"concurrent-{tag}",
                snapshot=snapshot,
            )
            await db.commit()
            return row.revision_index

    indexes = await asyncio.gather(_write_one("a"), _write_one("b"))
    assert len(set(indexes)) == 2
    assert sorted(indexes) == [1, 2]

    rows = await list_revisions(db_session, style_id=style_id)
    assert len(rows) == 2
    assert sorted(r.revision_index for r in rows) == [1, 2]
