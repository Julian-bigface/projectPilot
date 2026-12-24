"""领域异常到 HTTP 的统一映射。"""

from __future__ import annotations

from fastapi import HTTPException, status

from app.domains.library.exceptions import (
    ConflictError,
    DependencyError,
    LibraryError,
    NotFoundError,
    ValidationError,
)


def http_error(exc: LibraryError) -> HTTPException:
    if isinstance(exc, NotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, ConflictError):
        code = status.HTTP_409_CONFLICT
    elif isinstance(exc, DependencyError):
        code = status.HTTP_424_FAILED_DEPENDENCY
    elif isinstance(exc, ValidationError):
        code = status.HTTP_400_BAD_REQUEST
    else:
        code = status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=code, detail=exc.detail)
