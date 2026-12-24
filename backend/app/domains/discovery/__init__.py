"""发现领域对外门面。其他模块只从这里导入，不直接依赖内部子模块。

注意：导入本包时不要在模块顶层引入 api（会经 ``get_db`` 形成循环导入）。
"""

from __future__ import annotations

from app.domains.discovery.exceptions import (
    DependencyError,
    DiscoveryError,
    UpstreamError,
    ValidationError,
)
from app.domains.discovery.schemas.discovery import (
    DiscoveryEnrichEntry,
    DiscoveryEnrichRead,
    DiscoveryEnrichRequest,
    DiscoveryPageRead,
    DiscoveryRepoDeltaRead,
    DiscoveryRepoRead,
    DiscoverySource,
    DiscoveryTopicSearchMetaRead,
    TopicSearchMode,
    TrendingRange,
)
from app.domains.discovery.schemas.snapshot import TrendingSnapshotEntry

__all__ = [
    "DependencyError",
    "DiscoveryEnrichEntry",
    "DiscoveryEnrichRead",
    "DiscoveryEnrichRequest",
    "DiscoveryError",
    "DiscoveryPageRead",
    "DiscoveryRepoDeltaRead",
    "DiscoveryRepoRead",
    "DiscoverySource",
    "DiscoveryTopicSearchMetaRead",
    "TopicSearchMode",
    "TrendingRange",
    "TrendingSnapshotEntry",
    "UpstreamError",
    "ValidationError",
]
