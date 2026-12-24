"""发现领域异常。HTTP 映射见 api/errors.py。"""

from __future__ import annotations


class DiscoveryError(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class ValidationError(DiscoveryError):
    pass


class DependencyError(DiscoveryError):
    pass


class UpstreamError(DiscoveryError):
    pass
