"""Cover Style Agent 单元测试。"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.cover_style_agent import (
    CoverStyleAgentError,
    iter_cover_style_agent_stream,
    refine_cover_style_via_agent,
)
from app.services.cover_style_presets import ColorTokens
from app.services.cover_style_revision import list_revisions
from app.services.cover_style_store import create_style, get_style_row
from app.services.llm.provider import ChatCompletionResult, ChatToolCall


def _full_template() -> str:
    return (
        "主视觉 {project_name} {project_description} "
        "标题 {headline} 副 {cover_texts} 标签 {highlight_tags} "
        "语言 {project_language} 星 {project_stars}"
    )


def _mock_llm_for_color_change(*, background: str = "#FF7F50") -> AsyncMock:
    tool_args = json.dumps(
        {"background": background, "reason": "用户要求调暖"},
        ensure_ascii=False,
    )
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(
        side_effect=[
            ChatCompletionResult(
                content=None,
                tool_calls=[
                    ChatToolCall(
                        id="call_1",
                        name="update_color_tokens",
                        arguments=tool_args,
                    )
                ],
            ),
            ChatCompletionResult(content="已将主色调整为珊瑚橙。", tool_calls=[]),
        ]
    )
    return mock_llm


@pytest.mark.asyncio
async def test_agent_single_color_tool(db_session: AsyncSession) -> None:
    row = await create_style(
        db_session,
        library_id=1,
        style_id="agent-test-style-001",
        label="Agent 测试",
        source="manual",
        prompt_prefix="1242x1660 vertical cover",
        prompt_template=_full_template(),
        negative_prompt="blur",
        color_tokens=ColorTokens(background="#3366FF", accent="#FF0000", text_safe="#FFFFFF"),
    )
    await db_session.commit()

    mock_llm = _mock_llm_for_color_change()

    with (
        patch(
            "app.services.cover_style_agent.resolve_ai_runtime_config",
            new=AsyncMock(return_value=("openai_compatible", "https://api.example.com/v1", "gpt-4o", "sk")),
        ),
        patch("app.services.cover_style_agent.get_llm_provider", return_value=mock_llm),
    ):
        result = await refine_cover_style_via_agent(
            db_session,
            style_id=row.style_id,
            library_id=1,
            user_message="把色调调暖",
        )
        await db_session.commit()

    assert len(result["tools_applied"]) == 1
    assert result["conversation_id"].startswith("conv-")
    assert result["reply"]
    proposed = result["proposed_style"]
    assert proposed["color_tokens"]["background"] == "#FF7F50"
    assert proposed["design_analysis"]["color_strategy"]["main_color"] == "#FF7F50"

    ct = row.color_tokens or {}
    assert ct.get("background") == "#3366FF"
    da = row.design_analysis or {}
    assert da.get("color_strategy", {}).get("main_color") != "#FF7F50"

    fresh = await get_style_row(db_session, style_id=row.style_id)
    assert fresh is not None
    assert (fresh.color_tokens or {}).get("background") == "#3366FF"

    revisions = await list_revisions(db_session, style_id=row.style_id)
    assert len(revisions) == 1
    assert revisions[0].source == "ai_agent"
    assert revisions[0].conversation_id == result["conversation_id"]
    assert revisions[0].correlation_id
    assert isinstance(revisions[0].before_snapshot_json, dict)
    assert isinstance(revisions[0].after_snapshot_json, dict)
    assert revisions[0].after_snapshot_json["color_tokens"]["background"] == "#FF7F50"
    assert result["events_added"] == [revisions[0].id]


@pytest.mark.asyncio
async def test_agent_stream_does_not_persist_style_until_save(db_session: AsyncSession) -> None:
    row = await create_style(
        db_session,
        library_id=1,
        style_id="agent-test-style-stream",
        label="Agent 流式",
        source="manual",
        prompt_prefix="1242x1660 vertical cover",
        prompt_template=_full_template(),
        negative_prompt="blur",
        color_tokens=ColorTokens(background="#3366FF", accent="#FF0000", text_safe="#FFFFFF"),
    )
    await db_session.commit()

    mock_llm = _mock_llm_for_color_change()

    with (
        patch(
            "app.services.cover_style_agent.resolve_ai_runtime_config",
            new=AsyncMock(return_value=("openai_compatible", "https://api.example.com/v1", "gpt-4o", "sk")),
        ),
        patch("app.services.cover_style_agent.get_llm_provider", return_value=mock_llm),
    ):
        done_event: dict | None = None
        async for event in iter_cover_style_agent_stream(
            db_session,
            style_id=row.style_id,
            library_id=1,
            user_message="把色调调暖",
        ):
            if event.get("type") == "done":
                done_event = event
        await db_session.commit()

    assert done_event is not None
    assert done_event["proposed_style"]["color_tokens"]["background"] == "#FF7F50"

    fresh = await get_style_row(db_session, style_id=row.style_id)
    assert fresh is not None
    assert (fresh.color_tokens or {}).get("background") == "#3366FF"


@pytest.mark.asyncio
async def test_agent_skips_noop_tool(db_session: AsyncSession) -> None:
    row = await create_style(
        db_session,
        library_id=1,
        style_id="agent-test-style-003",
        label="Agent 测试 3",
        source="manual",
        prompt_prefix="1242x1660 vertical cover",
        prompt_template=_full_template(),
        negative_prompt="blur",
        color_tokens=ColorTokens(background="#3366FF", accent="#FF0000", text_safe="#FFFFFF"),
    )
    await db_session.commit()

    same_color = json.dumps({"background": "#FF7F50", "reason": "重复设置"}, ensure_ascii=False)
    change_color = json.dumps({"background": "#FF7F50", "reason": "调暖"}, ensure_ascii=False)
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(
        side_effect=[
            ChatCompletionResult(
                content=None,
                tool_calls=[
                    ChatToolCall(id="call_1", name="update_color_tokens", arguments=change_color),
                    ChatToolCall(id="call_2", name="update_color_tokens", arguments=same_color),
                ],
            ),
            ChatCompletionResult(content="已完成。", tool_calls=[]),
        ]
    )

    with (
        patch(
            "app.services.cover_style_agent.resolve_ai_runtime_config",
            new=AsyncMock(return_value=("openai_compatible", "https://api.example.com/v1", "gpt-4o", "sk")),
        ),
        patch("app.services.cover_style_agent.get_llm_provider", return_value=mock_llm),
    ):
        result = await refine_cover_style_via_agent(
            db_session,
            style_id=row.style_id,
            library_id=1,
            user_message="调暖",
        )
        await db_session.commit()

    assert len(result["tools_applied"]) == 1
    assert result["proposed_style"]["color_tokens"]["background"] == "#FF7F50"
    assert (row.color_tokens or {}).get("background") == "#3366FF"
    revisions = await list_revisions(db_session, style_id=row.style_id)
    assert len(revisions) == 1
    assert revisions[0].source == "ai_agent"
    assert result["events_added"] == [revisions[0].id]


@pytest.mark.asyncio
async def test_agent_rejects_invalid_hex(db_session: AsyncSession) -> None:
    row = await create_style(
        db_session,
        library_id=1,
        style_id="agent-test-style-002",
        label="Agent 测试 2",
        source="manual",
        prompt_prefix="1242x1660 vertical cover",
        prompt_template=_full_template(),
        negative_prompt="blur",
    )
    await db_session.commit()
    original_bg = (row.color_tokens or {}).get("background")

    bad_args = json.dumps({"background": "not-a-color", "reason": "测试"}, ensure_ascii=False)
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(
        side_effect=[
            ChatCompletionResult(
                content=None,
                tool_calls=[
                    ChatToolCall(id="call_1", name="update_color_tokens", arguments=bad_args)
                ],
            ),
            ChatCompletionResult(content="颜色格式无效，请提供 hex。", tool_calls=[]),
        ]
    )

    with (
        patch(
            "app.services.cover_style_agent.resolve_ai_runtime_config",
            new=AsyncMock(return_value=("openai_compatible", "https://api.example.com/v1", "gpt-4o", "sk")),
        ),
        patch("app.services.cover_style_agent.get_llm_provider", return_value=mock_llm),
    ):
        result = await refine_cover_style_via_agent(
            db_session,
            style_id=row.style_id,
            library_id=1,
            user_message="改颜色",
        )
        await db_session.commit()

    assert result["tools_applied"] == []
    assert (row.color_tokens or {}).get("background") == original_bg
    revisions = await list_revisions(db_session, style_id=row.style_id)
    assert revisions == []
    assert result.get("events_added") == []


@pytest.mark.asyncio
async def test_agent_no_tools_empty_reply_states_no_changes(db_session: AsyncSession) -> None:
    row = await create_style(
        db_session,
        library_id=1,
        style_id="agent-test-style-noop",
        label="Agent 空回复",
        source="manual",
        prompt_prefix="1242x1660 vertical cover",
        prompt_template=_full_template(),
        negative_prompt="blur",
    )
    await db_session.commit()

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(
        return_value=ChatCompletionResult(content="", tool_calls=[])
    )

    with (
        patch(
            "app.services.cover_style_agent.resolve_ai_runtime_config",
            new=AsyncMock(return_value=("openai_compatible", "https://api.example.com/v1", "gpt-4o", "sk")),
        ),
        patch("app.services.cover_style_agent.get_llm_provider", return_value=mock_llm),
    ):
        result = await refine_cover_style_via_agent(
            db_session,
            style_id=row.style_id,
            library_id=1,
            user_message="希望 highlight_tags 胶囊等宽，文字叠在截图主视觉区",
        )
        await db_session.commit()

    assert result["tools_applied"] == []
    assert "未修改任何风格字段" in result["reply"]
    assert result["reply"] != "已完成调整。"
    revisions = await list_revisions(db_session, style_id=row.style_id)
    assert revisions == []
    assert result.get("events_added") == []


@pytest.mark.asyncio
async def test_agent_rejects_builtin_style(db_session: AsyncSession) -> None:
    with pytest.raises(CoverStyleAgentError, match="内置风格"):
        await refine_cover_style_via_agent(
            db_session,
            style_id="minimal-tech",
            library_id=1,
            user_message="调暖",
        )


@pytest.mark.asyncio
async def test_agent_two_rounds_persist_and_inject_history(db_session: AsyncSession) -> None:
    from app.services.cover_style_conversation import count_messages

    row = await create_style(
        db_session,
        library_id=1,
        style_id="agent-test-style-memory",
        label="Agent 记忆",
        source="manual",
        prompt_prefix="1242x1660 vertical cover",
        prompt_template=_full_template(),
        negative_prompt="blur",
        color_tokens=ColorTokens(background="#3366FF", accent="#FF0000", text_safe="#FFFFFF"),
    )
    await db_session.commit()

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(
        side_effect=[
            ChatCompletionResult(
                content="可选方案 A：暖珊瑚；方案 B：冷蓝。你更倾向哪个？",
                tool_calls=[],
            ),
            ChatCompletionResult(
                content="好的，按方案 A 理解。",
                tool_calls=[],
            ),
        ]
    )

    with (
        patch(
            "app.services.cover_style_agent.resolve_ai_runtime_config",
            new=AsyncMock(
                return_value=("openai_compatible", "https://api.example.com/v1", "gpt-4o", "sk")
            ),
        ),
        patch("app.services.cover_style_agent.get_llm_provider", return_value=mock_llm),
    ):
        first = await refine_cover_style_via_agent(
            db_session,
            style_id=row.style_id,
            library_id=1,
            user_message="给我两个配色方案",
        )
        await db_session.commit()

        second = await refine_cover_style_via_agent(
            db_session,
            style_id=row.style_id,
            library_id=1,
            user_message="选 A",
        )
        await db_session.commit()

    assert first["conversation_id"] == second["conversation_id"]
    assert first["conversation_id"].startswith("conv-")

    assert mock_llm.chat.await_count == 2
    second_messages = mock_llm.chat.await_args_list[1].kwargs["messages"]
    history_blob = "\n".join(str(m.get("content") or "") for m in second_messages)
    assert "方案 A：暖珊瑚" in history_blob
    assert "选 A" in history_blob

    n = await count_messages(db_session, conversation_id=first["conversation_id"])
    assert n >= 4


@pytest.mark.asyncio
async def test_summary_failure_forces_advance_after_three_failures(
    db_session: AsyncSession,
) -> None:
    from app.models.content_factory_cover_style_revision import ContentFactoryCoverStyleRevision
    from app.services.cover_style_agent import _maybe_update_summary
    from app.services.cover_style_conversation import get_or_create_conversation
    from app.services.llm.provider import LlmError

    row = await create_style(
        db_session,
        library_id=1,
        style_id="agent-summary-force-001",
        label="摘要失败推进",
        source="manual",
        prompt_prefix="1242x1660 vertical cover",
        prompt_template=_full_template(),
        negative_prompt="blur",
        color_tokens=ColorTokens(background="#3366FF", accent="#FF0000", text_safe="#FFFFFF"),
    )
    conv_id, conversation = await get_or_create_conversation(
        db_session, style_id=row.style_id, library_id=1
    )
    event = ContentFactoryCoverStyleRevision(
        style_id=row.style_id,
        revision_index=1,
        source="ai_agent",
        instruction="调色",
        snapshot_json={"prompt_prefix": "p"},
        event_type="color_tokens_updated",
        aggregate_version=3,
        reason="用户要求调暖",
        conversation_id=conv_id,
    )
    db_session.add(event)
    await db_session.commit()
    await db_session.refresh(conversation)

    mock_llm = AsyncMock()
    mock_llm.complete = AsyncMock(side_effect=LlmError("summary down"))

    with (
        patch(
            "app.services.cover_style_agent.resolve_ai_runtime_config",
            new=AsyncMock(
                return_value=("openai_compatible", "https://api.example.com/v1", "gpt-4o", "sk")
            ),
        ),
        patch("app.services.cover_style_agent.get_llm_provider", return_value=mock_llm),
    ):
        await _maybe_update_summary(db_session, conversation, [event])
        await db_session.commit()
        await db_session.refresh(conversation)
        assert conversation.summary_failure_streak == 1
        assert conversation.summary_through_version == 0

        await _maybe_update_summary(db_session, conversation, [event])
        await db_session.commit()
        await db_session.refresh(conversation)
        assert conversation.summary_failure_streak == 2
        assert conversation.summary_through_version == 0

        await _maybe_update_summary(db_session, conversation, [event])
        await db_session.commit()
        await db_session.refresh(conversation)

    assert conversation.summary_through_version == 3
    assert conversation.summary_failure_streak == 0
    assert conversation.summary is not None

    mock_llm.complete = AsyncMock(return_value="压缩后的摘要")
    conversation.summary = None
    conversation.summary_through_version = 0
    conversation.summary_failure_streak = 2
    await db_session.commit()

    with (
        patch(
            "app.services.cover_style_agent.resolve_ai_runtime_config",
            new=AsyncMock(
                return_value=("openai_compatible", "https://api.example.com/v1", "gpt-4o", "sk")
            ),
        ),
        patch("app.services.cover_style_agent.get_llm_provider", return_value=mock_llm),
    ):
        await _maybe_update_summary(db_session, conversation, [event])
        await db_session.commit()
        await db_session.refresh(conversation)

    assert conversation.summary_failure_streak == 0
    assert conversation.summary_through_version == 3
    assert "压缩后的摘要" in (conversation.summary or "")
