"""内容工厂 — Agent 事件写入 revision 表。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content_factory_cover_style_revision import ContentFactoryCoverStyleRevision
from app.services.cover_style_revision import (
    _prune_old_revisions,
    insert_revision_with_index_retry,
)
from app.services.cover_style_tools import TOOL_TO_EVENT_TYPE
from app.services.readme_cover_storage import clone_style_example_for_revision


async def _next_aggregate_version(db: AsyncSession, *, style_id: str) -> int:
    stmt = select(func.max(ContentFactoryCoverStyleRevision.aggregate_version)).where(
        ContentFactoryCoverStyleRevision.style_id == style_id
    )
    current = (await db.execute(stmt)).scalar_one_or_none()
    return (current or 0) + 1


async def record_event(
    db: AsyncSession,
    *,
    style_id: str,
    library_id: int,
    tool_name: str,
    reason: str,
    instruction: str | None,
    before_snapshot: dict,
    after_snapshot: dict,
    correlation_id: str,
    conversation_id: str,
    example_source_path: str | None = None,
) -> ContentFactoryCoverStyleRevision:
    event_type = TOOL_TO_EVENT_TYPE.get(tool_name, tool_name)
    aggregate_version = await _next_aggregate_version(db, style_id=style_id)
    reason_text = reason[:500]
    instruction_text = (instruction or reason)[:500]

    def build_row(revision_index: int) -> ContentFactoryCoverStyleRevision:
        return ContentFactoryCoverStyleRevision(
            style_id=style_id,
            revision_index=revision_index,
            source="ai_agent",
            instruction=instruction_text,
            snapshot_json=before_snapshot,
            event_type=event_type,
            event_version=1,
            aggregate_version=aggregate_version,
            correlation_id=correlation_id,
            conversation_id=conversation_id,
            before_snapshot_json=before_snapshot,
            after_snapshot_json=after_snapshot,
            reason=reason_text,
            actor="ai-agent",
        )

    row = await insert_revision_with_index_retry(
        db, style_id=style_id, build_row=build_row
    )

    if example_source_path:
        example_path = clone_style_example_for_revision(
            style_id=style_id,
            source_stored_path=example_source_path,
            revision_id=row.id,
            library_id=library_id,
        )
        if example_path:
            row.example_image_path = example_path

    await _prune_old_revisions(db, style_id=style_id)
    await db.flush()
    return row
