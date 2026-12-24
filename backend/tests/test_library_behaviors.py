"""项目库领域关键行为：防环、重排、级联与两条创建路径。"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _library(client: AsyncClient, name: str) -> int:
    res = await client.post("/project-libraries", json={"name": name})
    assert res.status_code == 201
    return int(res.json()["id"])


async def _folder(client: AsyncClient, lib_id: int, name: str, parent_id: int | None = None) -> dict:
    res = await client.post(
        f"/project-libraries/{lib_id}/folders",
        json={"name": name, "parent_id": parent_id},
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.mark.asyncio
async def test_cannot_move_folder_under_descendant(client: AsyncClient) -> None:
    lib_id = await _library(client, "CycleLib")
    parent = await _folder(client, lib_id, "parent")
    child = await _folder(client, lib_id, "child", parent["id"])
    res = await client.patch(
        f"/project-libraries/{lib_id}/folders/{parent['id']}",
        json={"parent_id": child["id"]},
    )
    assert res.status_code == 400
    assert res.json()["detail"] == "不能将文件夹移动到其子文件夹下"


@pytest.mark.asyncio
async def test_move_folder_renumbers_old_siblings(client: AsyncClient) -> None:
    lib_id = await _library(client, "ReorderLib")
    first = await _folder(client, lib_id, "first")
    second = await _folder(client, lib_id, "second")
    third = await _folder(client, lib_id, "third")
    moved = await client.patch(
        f"/project-libraries/{lib_id}/folders/{second['id']}",
        json={"parent_id": first["id"]},
    )
    assert moved.status_code == 200
    flat = (await client.get(f"/project-libraries/{lib_id}/folders")).json()
    roots = [row for row in flat if row["parent_id"] is None]
    roots.sort(key=lambda row: row["sort_order"])
    assert [row["name"] for row in roots] == ["first", "third"]
    assert [row["sort_order"] for row in roots] == [0, 1]
    assert third["id"] in {row["id"] for row in roots}


@pytest.mark.asyncio
async def test_delete_folder_subtree_soft_deletes_projects(client: AsyncClient) -> None:
    lib_id = await _library(client, "DeleteTreeLib")
    root = await _folder(client, lib_id, "root")
    child = await _folder(client, lib_id, "child", root["id"])
    created = await client.post(
        f"/project-libraries/{lib_id}/projects",
        json={
            "github_url": "https://github.com/a/subtree",
            "name": "subtree",
            "full_name": "a/subtree",
            "folder_id": child["id"],
        },
    )
    assert created.status_code == 201
    project_id = created.json()["id"]
    deleted = await client.delete(f"/project-libraries/{lib_id}/folders/{root['id']}")
    assert deleted.status_code == 204
    gone = await client.get(f"/projects/{project_id}")
    assert gone.status_code == 404
    trash = await client.get(f"/project-libraries/{lib_id}/projects", params={"deleted_only": True})
    assert trash.status_code == 200
    assert any(row["id"] == project_id for row in trash.json())


@pytest.mark.asyncio
async def test_create_project_paths_match(client: AsyncClient) -> None:
    lib_id = await _library(client, "CreatePathLib")
    folder = await _folder(client, lib_id, "inbox")
    scoped = await client.post(
        f"/project-libraries/{lib_id}/projects",
        json={
            "github_url": "https://github.com/a/scoped",
            "name": "scoped",
            "full_name": "a/scoped",
            "folder_id": folder["id"],
            "state": "正在体验",
        },
    )
    legacy = await client.post(
        "/projects",
        json={
            "github_url": "https://github.com/a/legacy",
            "name": "legacy",
            "full_name": "a/legacy",
            "state": "正在体验",
        },
    )
    assert scoped.status_code == 201
    assert legacy.status_code == 201
    assert scoped.json()["state"] == legacy.json()["state"] == "正在体验"
    assert scoped.json()["folder_id"] == folder["id"]
    assert legacy.json()["project_library_id"] is not None


@pytest.mark.asyncio
async def test_delete_library_with_nested_folders(client: AsyncClient) -> None:
    lib_id = await _library(client, "NestedDeleteLib")
    root = await _folder(client, lib_id, "root")
    await _folder(client, lib_id, "child", root["id"])
    res = await client.delete(f"/project-libraries/{lib_id}")
    assert res.status_code == 204, res.text
    missing = await client.get(f"/project-libraries/{lib_id}")
    assert missing.status_code == 404
