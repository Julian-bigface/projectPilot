"""项目库领域异常。HTTP 映射见 api/errors.py。"""

from __future__ import annotations


class LibraryError(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(LibraryError):
    pass


class ValidationError(LibraryError):
    pass


class ConflictError(LibraryError):
    pass


class DependencyError(LibraryError):
    pass


class LibraryNotFound(NotFoundError):
    def __init__(self) -> None:
        super().__init__("项目库不存在")


class FolderNotFound(NotFoundError):
    def __init__(self) -> None:
        super().__init__("文件夹不存在")


class ProjectNotFound(NotFoundError):
    def __init__(self) -> None:
        super().__init__("项目不存在")


class TagNotFound(NotFoundError):
    def __init__(self) -> None:
        super().__init__("标签不存在")


class TagCategoryNotFound(NotFoundError):
    def __init__(self) -> None:
        super().__init__("分类不存在")
