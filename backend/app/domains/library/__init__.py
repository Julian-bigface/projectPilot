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
    ReadmeBlockTranslateRead,
    ReadmeBlockTranslateRequest,
    ReadmeBlocksRead,
)

__all__ = [
    "ConflictError",
    "DependencyError",
    "Folder",
    "FolderNotFound",
    "FolderTag",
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
    "Tag",
    "TagCategory",
    "TagCategoryNotFound",
    "TagNotFound",
    "ValidationError",
    "_GITHUB_FAILED_DETAIL",
    "_map_release_item",
    "get_project_library",
]


def __getattr__(name: str) -> Any:
    if name == "get_project_library":
        from app.domains.library.api.deps import get_project_library

        return get_project_library
    if name in {"_GITHUB_FAILED_DETAIL", "_map_release_item"}:
        from app.domains.library.services import project_content

        return getattr(project_content, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
