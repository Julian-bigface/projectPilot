from __future__ import annotations

from pydantic import BaseModel, Field


class TrendingSnapshotEntry(BaseModel):
    full_name: str
    rank: int = Field(..., ge=1)
    stars: int = Field(default=0, ge=0)
    forks: int = Field(default=0, ge=0)
