"""内容工厂 — 封面风格 AI 调整版本历史。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content_factory_cover_style_revision import ContentFactoryCoverStyleRevision
from app.services.cover_style_design_analysis import CoverStyleDesignAnalysis
from app.services.cover_style_presets import ColorTokens, FontTokens
from app.services.cover_style_registry import resolve_style
from app.services.readme_cover_storage import (
    clone_style_example_for_revision,
    cover_absolute_path,
)

_MAX_REVISIONS_PER_STYLE = 20
_INSTRUCTION_MAX_LEN = 500
_REVISION_INDEX_RETRIES = 3


class CoverStyleRevisionError(Exception):
    """版本历史操作失败。"""


@dataclass(frozen=True)
class CoverStyleRevisionSnapshot:
    design_analysis: CoverStyleDesignAnalysis | None
    prompt_prefix: str
    prompt_template: str
    negative_prompt: str
    color_tokens: ColorTokens
    font_tokens: FontTokens
    style_report: str | None

    def to_json(self) -> dict:
        return {
            "design_analysis": (
                self.design_analysis.model_dump() if self.design_analysis else None
            ),
            "prompt_prefix": self.prompt_prefix,
            "prompt_template": self.prompt_template,
            "negative_prompt": self.negative_prompt,
            "color_tokens": self.color_tokens.model_dump(),
            "font_tokens": self.font_tokens.model_dump(),
            "style_report": self.style_report,
        }

    @classmethod
    def from_json(cls, data: dict) -> CoverStyleRevisionSnapshot:
        da_raw = data.get("design_analysis")
        design_analysis = None
        if isinstance(da_raw, dict):
            try:
                design_analysis = CoverStyleDesignAnalysis.model_validate(da_raw)
            except Exception:
                design_analysis = None
        ct_raw = data.get("color_tokens") or {}
        ft_raw = data.get("font_tokens") or {}
        try:
            color_tokens = ColorTokens.model_validate(ct_raw)
        except Exception:
            color_tokens = ColorTokens()
        try:
            font_tokens = FontTokens.model_validate(ft_raw)
        except Exception:
            font_tokens = FontTokens()
        return cls(
            design_analysis=design_analysis,
            prompt_prefix=str(data.get("prompt_prefix") or ""),
            prompt_template=str(data.get("prompt_template") or ""),
            negative_prompt=str(data.get("negative_prompt") or ""),
            color_tokens=color_tokens,
            font_tokens=font_tokens,
            style_report=(
                str(data["style_report"]) if data.get("style_report") else None
            ),
        )


async def _next_revision_index(db: AsyncSession, *, style_id: str) -> int:
    stmt = select(func.max(ContentFactoryCoverStyleRevision.revision_index)).where(
        ContentFactoryCoverStyleRevision.style_id == style_id
    )
    current = (await db.execute(stmt)).scalar_one_or_none()
    return (current or 0) + 1


async def insert_revision_with_index_retry(
    db: AsyncSession,
    *,
    style_id: str,
    build_row: Callable[[int], ContentFactoryCoverStyleRevision],
) -> ContentFactoryCoverStyleRevision:
    """Allocate revision_index via MAX()+1 and flush, retrying on UNIQUE conflicts."""
    last_error: IntegrityError | None = None
    for _ in range(_REVISION_INDEX_RETRIES):
        revision_index = await _next_revision_index(db, style_id=style_id)
        row = build_row(revision_index)
        try:
            async with db.begin_nested():
                db.add(row)
                await db.flush()
            return row
        except IntegrityError as exc:
            last_error = exc
            if row in db:
                db.expunge(row)
            continue
    raise CoverStyleRevisionError(
        f"无法分配 revision_index（style_id={style_id}，已重试 {_REVISION_INDEX_RETRIES} 次）"
    ) from last_error


async def _prune_old_revisions(db: AsyncSession, *, style_id: str) -> None:
    stmt = (
        select(ContentFactoryCoverStyleRevision)
        .where(ContentFactoryCoverStyleRevision.style_id == style_id)
        .order_by(ContentFactoryCoverStyleRevision.revision_index.desc())
    )
    rows = list((await db.execute(stmt)).scalars().all())
    if len(rows) <= _MAX_REVISIONS_PER_STYLE:
        return

    overflow = len(rows) - _MAX_REVISIONS_PER_STYLE
    # Prefer deleting oldest ai_agent events so milestones/previews survive longer.
    oldest_first = list(reversed(rows))
    to_delete: list[ContentFactoryCoverStyleRevision] = []
    for row in oldest_first:
        if overflow <= 0:
            break
        if row.source == "ai_agent":
            to_delete.append(row)
            overflow -= 1
    if overflow > 0:
        remaining = [row for row in oldest_first if row not in to_delete]
        to_delete.extend(remaining[:overflow])

    for row in to_delete:
        if row.example_image_path:
            absolute = cover_absolute_path(row.example_image_path)
            if absolute.is_file():
                absolute.unlink(missing_ok=True)
        await db.delete(row)


def snapshot_template_equal(
    left: CoverStyleRevisionSnapshot,
    right: CoverStyleRevisionSnapshot,
) -> bool:
    """出图相关模板字段是否一致（用于决定是否另起 preview 节点）。"""
    left_da = left.design_analysis.model_dump() if left.design_analysis else None
    right_da = right.design_analysis.model_dump() if right.design_analysis else None
    return (
        left.prompt_prefix.strip() == right.prompt_prefix.strip()
        and left.prompt_template.strip() == right.prompt_template.strip()
        and left.negative_prompt.strip() == right.negative_prompt.strip()
        and left_da == right_da
        and left.color_tokens.model_dump() == right.color_tokens.model_dump()
        and left.font_tokens.model_dump() == right.font_tokens.model_dump()
    )


async def latest_rail_image_revision(
    db: AsyncSession,
    *,
    style_id: str,
) -> ContentFactoryCoverStyleRevision | None:
    """最新版本轨图片相关节点（user_save / preview），不含 ai_agent。"""
    for row in await list_revisions(db, style_id=style_id):
        if row.source in ("user_save", "preview"):
            return row
    return None


async def latest_preview_revision(
    db: AsyncSession,
    *,
    style_id: str,
) -> ContentFactoryCoverStyleRevision | None:
    """最近一次出图世代（source=preview）。同模板是否另起大点只相对它比较。"""
    for row in await list_revisions(db, style_id=style_id):
        if row.source == "preview":
            return row
    return None


async def refresh_revision_example_image(
    db: AsyncSession,
    *,
    library_id: int,
    style_id: str,
    revision: ContentFactoryCoverStyleRevision,
) -> ContentFactoryCoverStyleRevision:
    """用当前 style 示例图覆盖 revision 专属图（同模板重生图，不另起节点）。"""
    resolved = await resolve_style(db, library_id=library_id, style_id=style_id)
    if resolved is None:
        raise CoverStyleRevisionError(f"未知封面风格：{style_id}")
    example_path = clone_style_example_for_revision(
        style_id=style_id,
        source_stored_path=resolved.example_image_path,
        revision_id=revision.id,
        library_id=library_id,
    )
    revision.example_image_path = example_path
    await db.flush()
    return revision


async def create_revision_after_ai_refine(
    db: AsyncSession,
    *,
    library_id: int,
    style_id: str,
    instruction: str,
    snapshot: CoverStyleRevisionSnapshot,
    source: str = "ai_refine",
) -> ContentFactoryCoverStyleRevision:
    resolved = await resolve_style(db, library_id=library_id, style_id=style_id)
    if resolved is None:
        raise CoverStyleRevisionError(f"未知封面风格：{style_id}")

    instruction_text = (instruction or "").strip()[:_INSTRUCTION_MAX_LEN] or None
    snapshot_json = snapshot.to_json()

    def build_row(revision_index: int) -> ContentFactoryCoverStyleRevision:
        return ContentFactoryCoverStyleRevision(
            style_id=style_id,
            revision_index=revision_index,
            source=source,
            instruction=instruction_text,
            snapshot_json=snapshot_json,
            example_image_path=None,
        )

    row = await insert_revision_with_index_retry(
        db, style_id=style_id, build_row=build_row
    )

    example_path = clone_style_example_for_revision(
        style_id=style_id,
        source_stored_path=resolved.example_image_path,
        revision_id=row.id,
        library_id=library_id,
    )
    if example_path:
        row.example_image_path = example_path

    await _prune_old_revisions(db, style_id=style_id)
    await db.flush()
    return row


async def list_revisions(
    db: AsyncSession,
    *,
    style_id: str,
    limit: int = _MAX_REVISIONS_PER_STYLE,
) -> list[ContentFactoryCoverStyleRevision]:
    stmt = (
        select(ContentFactoryCoverStyleRevision)
        .where(ContentFactoryCoverStyleRevision.style_id == style_id)
        .order_by(ContentFactoryCoverStyleRevision.revision_index.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_revision(
    db: AsyncSession,
    *,
    style_id: str,
    revision_id: int,
) -> ContentFactoryCoverStyleRevision | None:
    stmt = select(ContentFactoryCoverStyleRevision).where(
        ContentFactoryCoverStyleRevision.style_id == style_id,
        ContentFactoryCoverStyleRevision.id == revision_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def delete_revision(
    db: AsyncSession,
    *,
    style_id: str,
    revision_id: int,
) -> bool:
    row = await get_revision(db, style_id=style_id, revision_id=revision_id)
    if row is None:
        return False
    if row.example_image_path:
        absolute = cover_absolute_path(row.example_image_path)
        if absolute.is_file():
            absolute.unlink(missing_ok=True)
    await db.delete(row)
    await db.flush()
    return True


def revision_snapshot_from_row(row: ContentFactoryCoverStyleRevision) -> CoverStyleRevisionSnapshot:
    raw = row.snapshot_json if isinstance(row.snapshot_json, dict) else {}
    return CoverStyleRevisionSnapshot.from_json(raw)


def revision_created_at_iso(row: ContentFactoryCoverStyleRevision) -> str:
    created = row.created_at
    if isinstance(created, datetime):
        return created.isoformat()
    return str(created)
