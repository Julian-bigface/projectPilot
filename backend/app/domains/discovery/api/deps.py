from __future__ import annotations

from fastapi import Depends, HTTPException, status

from app.core.config import settings
from app.core.database import AsyncSession, get_db
from app.services.settings_github import effective_github_token, get_github_token_row

_GITHUB_TOKEN_DETAIL = "需要配置 GitHub Token 才能使用此发现频道。请在设置中配置 Token。"


async def require_github_token(db: AsyncSession = Depends(get_db)) -> str:
    token = effective_github_token(await get_github_token_row(db), settings.github_token)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=_GITHUB_TOKEN_DETAIL,
        )
    return token


async def optional_github_token(db: AsyncSession = Depends(get_db)) -> str | None:
    token = effective_github_token(await get_github_token_row(db), settings.github_token)
    return token or None
