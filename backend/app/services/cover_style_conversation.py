"""Cover Style Agent — 会话 CRUD、消息落库与事件加载。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content_factory_cover_style_conversation import (
    ContentFactoryCoverStyleConversation,
)
from app.models.content_factory_cover_style_conversation_message import (
    ContentFactoryCoverStyleConversationMessage,
)
from app.models.content_factory_cover_style_revision import ContentFactoryCoverStyleRevision

_MAX_HISTORY_MESSAGES = 20
_UI_HISTORY_LIMIT = 50


async def get_or_create_conversation(
    db: AsyncSession,
    *,
    style_id: str,
    library_id: int,
    conversation_id: str | None = None,
) -> tuple[str, ContentFactoryCoverStyleConversation]:
    """One conversation per style_id. Incoming conversation_id is ignored if it mismatches."""
    stmt = select(ContentFactoryCoverStyleConversation).where(
        ContentFactoryCoverStyleConversation.style_id == style_id
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is not None:
        row.updated_at = datetime.now(UTC)
        if library_id and row.project_library_id != library_id:
            row.project_library_id = library_id
        await db.flush()
        return row.conversation_id, row

    new_id = conversation_id if conversation_id and conversation_id.startswith("conv-") else (
        f"conv-{uuid4().hex[:16]}"
    )
    # Ensure we don't collide with an orphan conversation_id on another style.
    existing_id = (
        await db.execute(
            select(ContentFactoryCoverStyleConversation).where(
                ContentFactoryCoverStyleConversation.conversation_id == new_id
            )
        )
    ).scalar_one_or_none()
    if existing_id is not None:
        new_id = f"conv-{uuid4().hex[:16]}"

    row = ContentFactoryCoverStyleConversation(
        conversation_id=new_id,
        style_id=style_id,
        project_library_id=library_id,
    )
    db.add(row)
    await db.flush()
    return new_id, row


async def append_message(
    db: AsyncSession,
    *,
    conversation_id: str,
    role: str,
    content: str,
) -> ContentFactoryCoverStyleConversationMessage:
    text = (content or "").strip()
    if not text:
        text = "（空）"
    if role not in ("user", "assistant"):
        raise ValueError(f"无效 role：{role}")
    row = ContentFactoryCoverStyleConversationMessage(
        conversation_id=conversation_id,
        role=role,
        content=text,
    )
    db.add(row)
    await db.flush()
    return row


async def load_recent_messages(
    db: AsyncSession,
    *,
    conversation_id: str,
    limit: int = _MAX_HISTORY_MESSAGES,
) -> list[ContentFactoryCoverStyleConversationMessage]:
    stmt = (
        select(ContentFactoryCoverStyleConversationMessage)
        .where(ContentFactoryCoverStyleConversationMessage.conversation_id == conversation_id)
        .order_by(ContentFactoryCoverStyleConversationMessage.id.desc())
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    rows.reverse()
    return rows


async def count_messages(db: AsyncSession, *, conversation_id: str) -> int:
    stmt = select(func.count()).select_from(ContentFactoryCoverStyleConversationMessage).where(
        ContentFactoryCoverStyleConversationMessage.conversation_id == conversation_id
    )
    return int((await db.execute(stmt)).scalar_one() or 0)


async def delete_messages_before_id(
    db: AsyncSession,
    *,
    conversation_id: str,
    before_id: int,
) -> int:
    """Delete messages with id < before_id for this conversation. Returns deleted count."""
    stmt = delete(ContentFactoryCoverStyleConversationMessage).where(
        ContentFactoryCoverStyleConversationMessage.conversation_id == conversation_id,
        ContentFactoryCoverStyleConversationMessage.id < before_id,
    )
    result = await db.execute(stmt)
    await db.flush()
    return int(result.rowcount or 0)


async def load_messages_for_ui(
    db: AsyncSession,
    *,
    conversation_id: str,
    limit: int = _UI_HISTORY_LIMIT,
) -> list[ContentFactoryCoverStyleConversationMessage]:
    return await load_recent_messages(db, conversation_id=conversation_id, limit=limit)


async def load_recent_events(
    db: AsyncSession,
    *,
    style_id: str,
    since_aggregate_version: int = 0,
    limit: int = 10,
) -> list[ContentFactoryCoverStyleRevision]:
    stmt = (
        select(ContentFactoryCoverStyleRevision)
        .where(
            ContentFactoryCoverStyleRevision.style_id == style_id,
            ContentFactoryCoverStyleRevision.aggregate_version > since_aggregate_version,
        )
        .order_by(ContentFactoryCoverStyleRevision.aggregate_version.desc())
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    rows.reverse()
    return rows
