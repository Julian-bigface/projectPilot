"""项目库领域对外门面。其他模块只从这里导入，不直接依赖内部子模块。

注意：导入 ``app.domains.library.models`` 会先执行本文件，因此这里不能在模块
顶层引入 api/deps（会经 ``get_db`` 回到 ``app.models`` 形成循环导入）。
"""

from __future__ import annotations

from typing import Any

from app.domains.library.exceptions import (
    ConflictError,
    DependencyError,
    FolderNotFound,
    LibraryError,
    LibraryNotFound,
    NotFoundError,
    ProjectNotFound,
    TagCategoryNotFound,
    TagNotFound,
    ValidationError,
)
from app.domains.library.models import (
    Folder,
    FolderTag,
    Project,
    ProjectLibrary,
    ProjectTag,
    Tag,
    TagCategory,
)
from app.domains.library.schemas.project_github import (
    GithubRepoPreviewRead,
    ProjectReadmeRead,
    ProjectReleaseRead,
    ProjectReleasesRead,
)
from app.domains.library.schemas.project_translate import (
    ReadmeBlocksRead,
    ReadmeBlocksTranslateRead,
    ReadmeBlocksTranslateRequest,
    ReadmeBlockTranslateRead,
    ReadmeBlockTranslateRequest,
)

__all__ = [
    "ConflictError",
    "DependencyError",
    "Folder",
    "FolderNotFound",
    "FolderTag",
    "GITHUB_FAILED_DETAIL",
    "GithubRepoPreviewRead",
    "LibraryError",
    "LibraryNotFound",
    "NotFoundError",
    "Project",
    "ProjectLibrary",
    "ProjectNotFound",
    "ProjectReadmeRead",
    "ProjectReleaseRead",
    "ProjectReleasesRead",
    "ProjectTag",
    "ReadmeBlockTranslateRead",
    "ReadmeBlockTranslateRequest",
    "ReadmeBlocksRead",
    "ReadmeBlocksTranslateRead",
    "ReadmeBlocksTranslateRequest",
    "Tag",
    "TagCategory",
    "TagCategoryNotFound",
    "TagNotFound",
    "ValidationError",
    "get_project_library",
    "list_ranked_tag_names_by_category",
    "list_uncategorized_ranked_tag_names",
    "map_release_item",
]


def __getattr__(name: str) -> Any:
    if name == "get_project_library":
        from app.domains.library.api.deps import get_project_library

        return get_project_library
    if name in {"GITHUB_FAILED_DETAIL", "map_release_item"}:
        from app.domains.library.services import project_content

        return getattr(project_content, name)
    if name in {"list_ranked_tag_names_by_category", "list_uncategorized_ranked_tag_names"}:
        from app.domains.library.queries import tag_queries

        return getattr(tag_queries, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
