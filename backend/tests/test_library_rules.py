"""项目库领域纯函数规则。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from app.domains.library.rules import (
    blank_to_none,
    build_folder_tree,
    consecutive_sort_orders,
    is_complete_reorder,
    is_valid_project_state,
    next_sort_order_from_max,
    normalize_category_name,
    normalize_tag_name,
    walk_parent_chain,
    would_create_folder_cycle,
)
from app.domains.library.schemas.project import ProjectRead, TagBrief


@dataclass
class _Folder:
    id: int
    parent_id: int | None
    name: str
    sort_order: int


@dataclass
class _Project:
    id: int
    folder_id: int | None
    updated_at: datetime
    name: str = "demo"


def _read(project: _Project, folder_name: str | None, tags: list[TagBrief]) -> ProjectRead:
    now = project.updated_at
    return ProjectRead(
        id=project.id,
        project_library_id=1,
        folder_id=project.folder_id,
        folder_name=folder_name,
        github_url="https://github.com/a/b",
        name=project.name,
        full_name="a/b",
        tags=tags,
        state_changed_at=None,
        created_at=now,
        updated_at=now,
    )


def test_normalize_tag_name_collapses_whitespace() -> None:
    assert normalize_tag_name("  hello   world  ") == "hello world"
    assert normalize_category_name("  AI  Tools ") == "AI Tools"


def test_project_state_and_blank_helpers() -> None:
    assert is_valid_project_state("未体验")
    assert not is_valid_project_state("unknown")
    assert blank_to_none("  ") is None
    assert blank_to_none(" note ") == "note"


def test_build_folder_tree_sorts_siblings_and_projects() -> None:
    older = datetime(2024, 1, 1, tzinfo=UTC)
    newer = datetime(2024, 2, 1, tzinfo=UTC)
    folders = [
        _Folder(2, None, "B", 1),
        _Folder(1, None, "A", 0),
        _Folder(3, 1, "A-child", 0),
    ]
    projects = [
        _Project(10, 1, older, "old"),
        _Project(11, 1, newer, "new"),
        _Project(12, None, newer, "orphan"),
    ]
    tree = build_folder_tree(folders, projects, None, {}, {}, _read)
    assert [node.name for node in tree] == ["A", "B"]
    assert [p.name for p in tree[0].projects] == ["new", "old"]
    assert tree[0].children[0].name == "A-child"


def test_would_create_folder_cycle() -> None:
    assert would_create_folder_cycle(1, [3, 2, 1])
    assert not would_create_folder_cycle(1, [3, 2, None])
    assert not would_create_folder_cycle(9, [3, 2, 1])


def test_walk_parent_chain_stops_at_root_and_cycles() -> None:
    parent_of = {3: 2, 2: 1, 1: None}
    assert walk_parent_chain(3, parent_of) == [3, 2, 1, None]
    assert walk_parent_chain(None, parent_of) == [None]
    looped = {1: 2, 2: 1}
    assert walk_parent_chain(1, looped) == [1, 2, 1, None]


def test_reorder_and_sort_helpers() -> None:
    assert is_complete_reorder({1, 2, 3}, [3, 1, 2])
    assert not is_complete_reorder({1, 2, 3}, [1, 2])
    assert not is_complete_reorder({1, 2}, [1, 1])
    assert next_sort_order_from_max(None) == 0
    assert next_sort_order_from_max(4) == 5
    assert consecutive_sort_orders([9, 4, 7]) == {9: 0, 4: 1, 7: 2}
