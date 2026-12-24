"""领域异常到 HTTP 的统一映射。"""

from __future__ import annotations

from fastapi import HTTPException, status

from app.domains.discovery.exceptions import (
    DependencyError,
    DiscoveryError,
    UpstreamError,
    ValidationError,
)


def http_error(exc: DiscoveryError) -> HTTPException:
    if isinstance(exc, DependencyError):
        code = status.HTTP_424_FAILED_DEPENDENCY
    elif isinstance(exc, UpstreamError):
        code = status.HTTP_502_BAD_GATEWAY
    elif isinstance(exc, ValidationError):
        code = status.HTTP_400_BAD_REQUEST
    else:
        code = status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=code, detail=exc.detail)
