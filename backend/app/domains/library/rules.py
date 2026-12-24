"""项目库领域纯函数规则（无数据库、无 HTTP）。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from app.domains.library.schemas.library import FolderTreeNode
from app.domains.library.schemas.project import PROJECT_STATES, TagBrief


class FolderLike(Protocol):
    id: int
    parent_id: int | None
    name: str
    sort_order: int


class ProjectLike(Protocol):
    id: int
    folder_id: int | None
    updated_at: datetime


def normalize_tag_name(name: str) -> str:
    return " ".join(name.strip().split())


def normalize_category_name(name: str) -> str:
    return " ".join(name.strip().split())


def is_valid_project_state(state: str) -> bool:
    return state in PROJECT_STATES


def blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def build_folder_tree(
    all_folders: list[FolderLike],
    all_projects: list[ProjectLike],
    parent_id: int | None,
    project_tag_map: dict[int, list[TagBrief]],
    folder_tag_map: dict[int, list[TagBrief]],
    project_reader,
) -> list[FolderTreeNode]:
    """按 parent_id 组装文件夹树；项目按 updated_at 倒序。"""
    children_f = [f for f in all_folders if f.parent_id == parent_id]
    children_f.sort(key=lambda x: (x.sort_order, x.name))
    nodes: list[FolderTreeNode] = []
    for folder in children_f:
        projects = [p for p in all_projects if p.folder_id == folder.id]
        projects.sort(key=lambda p: p.updated_at, reverse=True)
        nodes.append(
            FolderTreeNode(
                id=folder.id,
                name=folder.name,
                tags=folder_tag_map.get(folder.id, []),
                children=build_folder_tree(
                    all_folders,
                    all_projects,
                    folder.id,
                    project_tag_map,
                    folder_tag_map,
                    project_reader,
                ),
                projects=[
                    project_reader(p, folder.name, project_tag_map.get(p.id, []))
                    for p in projects
                ],
            )
        )
    return nodes


def walk_parent_chain(
    start_id: int | None, parent_of: Mapping[int, int | None]
) -> list[int | None]:
    """从 start_id 沿 parent_of 走到根，末尾附带 None。"""
    chain: list[int | None] = []
    current = start_id
    seen: set[int] = set()
    while current is not None:
        chain.append(current)
        if current in seen or current not in parent_of:
            break
        seen.add(current)
        current = parent_of[current]
    chain.append(None)
    return chain


def would_create_folder_cycle(ancestor_id: int, parent_chain: list[int | None]) -> bool:
    """parent_chain 是从拟设父节点向上走到根的 id 序列。"""
    seen: set[int] = set()
    for node_id in parent_chain:
        if node_id is None:
            return False
        if node_id in seen:
            return False
        seen.add(node_id)
        if node_id == ancestor_id:
            return True
    return False


def is_complete_reorder(expected_ids: set[int], ordered_ids: Sequence[int]) -> bool:
    return expected_ids == set(ordered_ids) and len(ordered_ids) == len(expected_ids)


def next_sort_order_from_max(current_max: int | None) -> int:
    if current_max is None:
        return 0
    return int(current_max) + 1


def consecutive_sort_orders(ids_in_order: Sequence[int]) -> dict[int, int]:
    return {item_id: index for index, item_id in enumerate(ids_in_order)}
