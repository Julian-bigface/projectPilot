"""Cover Style Agent — Tool Use + 事件溯源主流程。"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content_factory_cover_style import ContentFactoryCoverStyle
from app.models.content_factory_cover_style_conversation import (
    ContentFactoryCoverStyleConversation,
)
from app.models.content_factory_cover_style_revision import ContentFactoryCoverStyleRevision
from app.services.cover_style_conversation import (
    _MAX_HISTORY_MESSAGES,
    append_message,
    count_messages,
    delete_messages_before_id,
    get_or_create_conversation,
    load_recent_events,
    load_recent_messages,
)
from app.services.cover_style_event_recorder import record_event
from app.services.cover_style_invariants import (
    CoverStyleInvariantError,
    TOOL_APPLIERS,
    restore_style_row,
    snapshot_style_row,
)
from app.services.cover_style_presets import is_builtin_style_id
from app.services.cover_style_store import get_style_row
from app.services.cover_style_tools import COVER_STYLE_TOOLS
from app.services.llm import get_llm_provider
from app.services.llm.json_extract import parse_tool_arguments
from app.services.llm.provider import ChatToolCall, LlmError
from app.services.settings_ai import resolve_ai_runtime_config

_MAX_AGENT_TURNS = 12
_SUMMARY_EVENT_THRESHOLD = 6
_MESSAGE_SUMMARY_THRESHOLD = _MAX_HISTORY_MESSAGES
_SUMMARY_FAILURE_FORCE_ADVANCE = 3

logger = logging.getLogger(__name__)


class CoverStyleAgentError(Exception):
    """Agent 执行失败。"""


def _summarize_diff(before: dict, after: dict) -> dict[str, list[Any]]:
    diff: dict[str, list[Any]] = {}
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            diff[key] = [before.get(key), after.get(key)]
    return diff


def _build_agent_messages(
    *,
    style_snapshot: dict,
    recent_events: list[ContentFactoryCoverStyleRevision],
    conversation_summary: str | None,
    history_messages: list[Any],
    user_message: str,
) -> list[dict[str, Any]]:
    events_text = "\n".join(
        f"- [{e.created_at:%Y-%m-%d %H:%M}] {e.event_type or e.source}: {e.reason or e.instruction or ''}"
        for e in recent_events
    ) or "（暂无历史事件）"

    summary_text = (
        f"\n\n## 早期对话摘要\n{conversation_summary}"
        if conversation_summary
        else ""
    )

    system_content = f"""你是 CoverStyle 项目的视觉风格编辑 Agent。

## 你的能力
你可以调用工具修改当前 Style：
- update_color_tokens：修改颜色（background/accent/text_safe）
- update_font_tokens：修改字体
- update_prompt_template / update_prompt_prefix：修改模板与前缀
- update_negative_prompt：修改负向词
- update_design_analysis：修改十维拆解（勿直接改主色）
- set_style_label：修改标签名
- update_style_report：整段替换极简风格说明（1–3 句；风格定位变时同步重写）

## 字段分工（必读）
- **style_report（风格说明）**：给用户快速扫一眼的极简摘要（建议 ≤120 字，最多 480 字）。只写「是什么风格、适合什么项目」。
- **design_analysis**：十维视觉解构（布局节奏、留白、信息密度、组件语法等结构化描述）。
- **prompt_template**：主视觉构图与中段/底部分区规则、自适应构图逻辑。
- **prompt_prefix**：画幅、气质、全局构图约束（英文为主）。
- **negative_prompt**：需要避免的视觉问题。
- 禁止把【中段自适应规则】【上下节奏】【卡片化细则】等长段技术说明写入 style_report；应写入上述对应字段。
- **style_report 何时更新**：用户改风格且**风格定位/气质/适用场景**随之变化时（如调暖色、改布局节奏、换 Bento/杂志风），用 `update_style_report` **整段重写** 1–3 句摘要，与 design_analysis / prompt 保持一致；勿在旧摘要后追加段落。仅改 prompt 内部措辞、用户感知上的「风格定位」不变时，可不更新 style_report。

## 术语理解（必读）
- 用户说的 **胶囊 / 标签 / highlight_tags** 通常指 **成图上的标签 chip 组件**，不是 Project Pilot 编辑界面本身。
- **截图 / 主视觉 / 右侧图** 通常指 **封面构图里的项目截图区域** 或参考图用法，应写入 `prompt_template`、`design_analysis`、`prompt_prefix` 等字段。
- 用户描述构图偏好（等宽胶囊、文字叠在截图上、少留白给截图等）时，**应调用工具**更新 prompt 与视觉解构，勿当作「改 App UI」而拒绝。

## 重要约束
1. 每次调用工具都必须填 reason
2. 业务不变量由工具层校验
3. 改主色用 update_color_tokens，会自动同步 design_analysis
4. 尽量在较少轮次内完成；同一意图不要重复调用相同工具
5. update_design_analysis：design_analysis 至少 1 个非空字段（partial patch）。正确示例：
   {{"design_analysis": {{"layout_system": {{"structure": "上中下三区"}}}}, "reason": "调整布局"}}
   错误：{{"design_analysis": {{}}}} 或只有空字符串
6. update_prompt_template / update_prompt_prefix 必须在现有内容基础上修改，勿整体删空
7. 有实质变更时必须调用 tool，不要只在回复文字中描述变更
8. 细则用 update_design_analysis / update_prompt_* / update_negative_prompt；风格定位有变时用 update_style_report **重写**极简摘要（勿追加、勿复制 prompt 长段）
9. 回复用户时使用 Markdown（## 小标题、- 列表、**粗体**），简洁中文，勿堆砌无格式符号
10. **未调用任何工具** 就结束回合时，须说明未写入变更及原因；**禁止**空回复或假装已完成
11. 若上文已有对话历史，用户用「A/B」「刚才那个」等指代时，必须结合历史理解，勿装作不知道

## 当前 Style 状态
```json
{json.dumps(style_snapshot, ensure_ascii=False, indent=2)}
```

## 最近事件（最多 10 条）
{events_text}{summary_text}

请基于以上状态、对话历史和历史事件，响应用户的修改请求。"""

    built: list[dict[str, Any]] = [{"role": "system", "content": system_content}]
    for item in history_messages:
        role = getattr(item, "role", None) or (item.get("role") if isinstance(item, dict) else None)
        content = getattr(item, "content", None) or (
            item.get("content") if isinstance(item, dict) else None
        )
        if role in ("user", "assistant") and content:
            built.append({"role": role, "content": str(content)})
    built.append({"role": "user", "content": user_message})
    return built


async def _maybe_update_summary(
    db: AsyncSession,
    conversation: ContentFactoryCoverStyleConversation,
    recent_events: list[ContentFactoryCoverStyleRevision],
) -> None:
    """Compress older chat messages (and optionally events) into conversation.summary."""
    message_count = await count_messages(db, conversation_id=conversation.conversation_id)
    last_version = conversation.summary_through_version or 0
    unsummarized = [e for e in recent_events if (e.aggregate_version or 0) > last_version]
    need_message_summary = message_count > _MESSAGE_SUMMARY_THRESHOLD
    need_event_summary = len(unsummarized) >= _SUMMARY_EVENT_THRESHOLD or (
        len(unsummarized) > 0 and not conversation.summary
    )
    if not need_message_summary and not need_event_summary:
        return

    provider_name, base_url, model, api_key = await resolve_ai_runtime_config(
        db, scenario_id="recommend_cover_style"
    )
    if not api_key:
        logger.warning(
            "cover_style_agent summary skipped: no API key conversation_id=%s",
            conversation.conversation_id,
        )
        return

    parts: list[str] = []
    keep_from_id: int | None = None
    if need_message_summary:
        all_recent = await load_recent_messages(
            db,
            conversation_id=conversation.conversation_id,
            limit=message_count,
        )
        if len(all_recent) > _MAX_HISTORY_MESSAGES:
            to_summarize = all_recent[: -_MAX_HISTORY_MESSAGES]
            keep_from_id = all_recent[-_MAX_HISTORY_MESSAGES].id
            chat_text = "\n".join(f"{m.role}: {m.content}" for m in to_summarize)
            parts.append(f"对话摘录：\n{chat_text}")

    if need_event_summary and unsummarized:
        events_text = "\n".join(
            f"[{e.created_at:%H:%M}] {e.event_type}: {e.reason or ''}" for e in unsummarized
        )
        if events_text.strip():
            parts.append(f"修改事件：\n{events_text}")

    if not parts:
        return

    materials = "\n\n".join(parts)
    summary_prompt = (
        "请把以下 CoverStyle 会话材料压缩成 200 字以内的中文摘要。\n"
        "保留用户关键偏好、已选方案（如 A/B）与重要决定。\n\n"
        f"{materials}\n\n"
        "输出仅含摘要正文。"
    )

    llm = get_llm_provider(provider_name, base_url=base_url, api_key=api_key, model=model)
    try:
        new_summary = await llm.complete(
            system="你是对话摘要助手",
            user=summary_prompt,
            temperature=0.2,
            max_tokens=512,
            json_mode=False,
        )
    except LlmError as err:
        conversation.summary_failure_streak = (conversation.summary_failure_streak or 0) + 1
        logger.warning(
            "cover_style_agent summary failed: conversation_id=%s streak=%s error=%s",
            conversation.conversation_id,
            conversation.summary_failure_streak,
            err,
        )
        if conversation.summary_failure_streak < _SUMMARY_FAILURE_FORCE_ADVANCE:
            await db.flush()
            return
        logger.warning(
            "cover_style_agent summary force advance: conversation_id=%s after %s failures",
            conversation.conversation_id,
            conversation.summary_failure_streak,
        )
        if not conversation.summary:
            conversation.summary = "（摘要生成连续失败，已跳过压缩窗口）"
        conversation.summary_updated_at = datetime.now(UTC)
        if unsummarized:
            conversation.summary_through_version = max(
                e.aggregate_version or 0 for e in unsummarized
            )
        if keep_from_id is not None:
            await delete_messages_before_id(
                db,
                conversation_id=conversation.conversation_id,
                before_id=keep_from_id,
            )
        conversation.summary_failure_streak = 0
        await db.flush()
        return

    conversation.summary = (
        f"{conversation.summary}\n\n{new_summary}".strip()
        if conversation.summary
        else new_summary.strip()
    )
    conversation.summary_updated_at = datetime.now(UTC)
    conversation.summary_failure_streak = 0
    if unsummarized:
        conversation.summary_through_version = max(e.aggregate_version or 0 for e in unsummarized)
    if keep_from_id is not None:
        await delete_messages_before_id(
            db,
            conversation_id=conversation.conversation_id,
            before_id=keep_from_id,
        )
    await db.flush()


async def _persist_chat_turn(
    db: AsyncSession,
    *,
    conversation: ContentFactoryCoverStyleConversation,
    user_message: str,
    assistant_message: str,
    recent_events: list[ContentFactoryCoverStyleRevision],
) -> None:
    await append_message(
        db,
        conversation_id=conversation.conversation_id,
        role="user",
        content=user_message,
    )
    await append_message(
        db,
        conversation_id=conversation.conversation_id,
        role="assistant",
        content=assistant_message,
    )
    await _maybe_update_summary(db, conversation, recent_events)


def _tool_call_preview(tool_call: ChatToolCall) -> dict[str, Any]:
    preview: dict[str, Any] = {"tool": tool_call.name}
    try:
        args = parse_tool_arguments(tool_call.arguments)
        reason = str(args.get("reason", "")).strip()
        if reason:
            preview["reason"] = reason
    except ValueError:
        pass
    return preview


_DESIGN_ANALYSIS_TOP_KEYS = frozenset(
    {
        "design_category",
        "design_system",
        "overall_mood",
        "information_density",
        "whitespace_usage",
        "unique_memory_point",
        "visual_components",
        "typography_strategy",
        "layout_system",
        "color_strategy",
    }
)


def _normalize_design_analysis_tool_args(args: dict[str, Any]) -> dict[str, Any]:
    """容忍 LLM 把 patch 拍扁到顶层，或把 design_analysis 编成 JSON 字符串。"""
    raw = args.get("design_analysis")
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = parse_tool_arguments(raw)
            args = {**args, "design_analysis": parsed}
            raw = parsed
        except ValueError:
            pass
    if isinstance(raw, dict):
        return args
    # 扁平：{layout_system:..., reason 已 pop} → 包进 design_analysis
    nested = {k: v for k, v in args.items() if k in _DESIGN_ANALYSIS_TOP_KEYS}
    if nested:
        return {"design_analysis": nested}
    return args


async def _execute_cover_style_tool(
    *,
    row: ContentFactoryCoverStyle,
    tool_call: ChatToolCall,
) -> dict[str, Any]:
    name = tool_call.name
    try:
        args = parse_tool_arguments(tool_call.arguments)
    except ValueError as err:
        snippet = str(tool_call.arguments or "")[:160].replace("\n", "\\n")
        logger.warning(
            "cover_style_agent bad tool args: tool=%s err=%s args_head=%r",
            name,
            err,
            snippet,
        )
        return {"ok": False, "error": str(err), "tool": name}

    reason = str(args.pop("reason", "")).strip()
    if not reason:
        return {"ok": False, "error": "缺少 reason", "tool": name}

    if name == "update_design_analysis":
        args = _normalize_design_analysis_tool_args(args)

    applier = TOOL_APPLIERS.get(name)
    if applier is None:
        return {"ok": False, "error": f"未知工具: {name}", "tool": name}

    before_snapshot = snapshot_style_row(row)
    try:
        applier(row, args)
    except CoverStyleInvariantError as err:
        return {"ok": False, "error": str(err), "tool": name, "reason": reason}

    after_snapshot = snapshot_style_row(row)
    if before_snapshot == after_snapshot:
        return {
            "ok": True,
            "tool": name,
            "skipped": True,
            "reason": reason,
        }

    return {
        "ok": True,
        "tool": name,
        "reason": reason,
        "diff_summary": _summarize_diff(before_snapshot, after_snapshot),
        "before_snapshot": before_snapshot,
        "after_snapshot": after_snapshot,
    }


def _tool_result_for_stream(result: dict[str, Any]) -> dict[str, Any]:
    """流式事件不携带完整 snapshot，避免 NDJSON 体积膨胀。"""
    return {
        key: value
        for key, value in result.items()
        if key not in ("before_snapshot", "after_snapshot")
    }


def _finalize_agent_reply(*, reply: str, tools_applied: list[dict[str, Any]]) -> str:
    text = reply.strip()
    if text:
        return text
    if tools_applied:
        return "已应用修改，请查看右侧风格字段中的待确认变更。"
    return (
        "本次未修改任何风格字段。"
        "请展开推理过程查看是否调用了工具；若 LLM 未返回说明，可重试或换一种描述。"
        "构图类需求（如标签等宽、文字叠在截图上）通常应写入 prompt_template / design_analysis。"
    )


async def iter_cover_style_agent_stream(
    db: AsyncSession,
    *,
    style_id: str,
    library_id: int,
    user_message: str,
    conversation_id: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    message = user_message.strip()
    if not message:
        raise CoverStyleAgentError("请描述希望如何修改风格。")

    if is_builtin_style_id(style_id):
        raise CoverStyleAgentError("内置风格不支持 Agent 调整，请先 Fork 并保存为自定义风格。")

    row = await get_style_row(db, style_id=style_id)
    if row is None:
        raise CoverStyleAgentError(f"未知封面风格：{style_id}")

    initial_snapshot = snapshot_style_row(row)

    yield {"type": "status", "content": "加载风格与会话…"}

    try:
        conv_id, conversation = await get_or_create_conversation(
            db,
            style_id=style_id,
            library_id=library_id,
            conversation_id=conversation_id,
        )
    except ValueError as err:
        raise CoverStyleAgentError(str(err)) from err

    recent_events = await load_recent_events(
        db,
        style_id=style_id,
        since_aggregate_version=conversation.summary_through_version or 0,
        limit=10,
    )
    history_messages = await load_recent_messages(
        db,
        conversation_id=conv_id,
        limit=_MAX_HISTORY_MESSAGES,
    )

    messages: list[dict[str, Any]] = _build_agent_messages(
        style_snapshot=snapshot_style_row(row),
        recent_events=recent_events,
        conversation_summary=conversation.summary,
        history_messages=history_messages,
        user_message=message,
    )

    provider_name, base_url, model, api_key = await resolve_ai_runtime_config(
        db, scenario_id="recommend_cover_style"
    )
    if not api_key:
        failure = "调用失败：未配置文本 LLM API Key：请在设置 → AI → 封面风格生成中配置。"
        await _persist_chat_turn(
            db,
            conversation=conversation,
            user_message=message,
            assistant_message=failure,
            recent_events=recent_events,
        )
        raise CoverStyleAgentError(
            "未配置文本 LLM API Key：请在设置 → AI → 封面风格生成中配置。"
        )

    llm = get_llm_provider(provider_name, base_url=base_url, api_key=api_key, model=model)
    tools_applied: list[dict[str, Any]] = []
    final_reply = ""
    correlation_id = uuid4().hex

    try:
        for turn in range(_MAX_AGENT_TURNS):
            yield {
                "type": "turn_start",
                "turn": turn + 1,
                "max_turns": _MAX_AGENT_TURNS,
            }
            try:
                response = await llm.chat(
                    messages=messages,
                    tools=COVER_STYLE_TOOLS,
                    tool_choice="auto",
                    temperature=0.35,
                    max_tokens=4096,
                )
            except LlmError as err:
                restore_style_row(row, initial_snapshot)
                failure = f"调用失败：{err}"
                await _persist_chat_turn(
                    db,
                    conversation=conversation,
                    user_message=message,
                    assistant_message=failure,
                    recent_events=recent_events,
                )
                raise CoverStyleAgentError(f"LLM 调用失败：{err}") from err

            if response.content:
                yield {"type": "assistant_delta", "content": response.content}

            if response.tool_calls:
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": response.content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.name, "arguments": tc.arguments},
                        }
                        for tc in response.tool_calls
                    ],
                }
                messages.append(assistant_msg)

                for tool_call in response.tool_calls:
                    yield {"type": "tool_call", **_tool_call_preview(tool_call)}
                    result = await _execute_cover_style_tool(row=row, tool_call=tool_call)
                    if result.get("ok") and not result.get("skipped"):
                        tools_applied.append(result)
                    if not result.get("ok"):
                        logger.warning(
                            "cover_style_agent tool failed: conversation_id=%s tool=%s reason=%s error=%s",
                            conv_id,
                            result.get("tool"),
                            str(result.get("reason", ""))[:500],
                            str(result.get("error", ""))[:500],
                        )
                    stream_result = _tool_result_for_stream(result)
                    yield {"type": "tool_result", **stream_result}
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": json.dumps(stream_result, ensure_ascii=False),
                        }
                    )
            else:
                final_reply = _finalize_agent_reply(
                    reply=(response.content or ""),
                    tools_applied=tools_applied,
                )
                yield {"type": "reply", "content": final_reply}
                break
        else:
            if not final_reply.strip():
                final_reply = (
                    "已达到最大调整轮次，请查看右侧待确认修改。"
                    if tools_applied
                    else "已达到最大调整轮次，请重新描述需求或检查 AI 配置。"
                )
            yield {"type": "reply", "content": final_reply}
    except CoverStyleAgentError:
        raise
    except Exception as err:
        restore_style_row(row, initial_snapshot)
        failure = f"调用失败：{err}"
        try:
            await _persist_chat_turn(
                db,
                conversation=conversation,
                user_message=message,
                assistant_message=failure,
                recent_events=recent_events,
            )
        except Exception:
            logger.exception(
                "cover_style_agent failed to persist chat on error conversation_id=%s",
                conv_id,
            )
        raise CoverStyleAgentError(failure) from err

    proposed_snapshot = snapshot_style_row(row)
    restore_style_row(row, initial_snapshot)
    await db.flush()

    events_added: list[int] = []
    for applied in tools_applied:
        before = applied.get("before_snapshot")
        after = applied.get("after_snapshot")
        if not isinstance(before, dict) or not isinstance(after, dict):
            continue
        event_row = await record_event(
            db,
            style_id=style_id,
            library_id=library_id,
            tool_name=str(applied.get("tool", "")),
            reason=str(applied.get("reason", "")),
            instruction=message,
            before_snapshot=before,
            after_snapshot=after,
            correlation_id=correlation_id,
            conversation_id=conv_id,
            example_source_path=None,
        )
        events_added.append(event_row.id)

    await _persist_chat_turn(
        db,
        conversation=conversation,
        user_message=message,
        assistant_message=final_reply,
        recent_events=recent_events,
    )

    yield {
        "type": "done",
        "reply": final_reply,
        "tools_applied": [_tool_result_for_stream(item) for item in tools_applied],
        "conversation_id": conv_id,
        "current_state_diff": _summarize_diff(initial_snapshot, proposed_snapshot),
        "proposed_style": proposed_snapshot,
        "events_added": events_added,
    }


async def refine_cover_style_via_agent(
    db: AsyncSession,
    *,
    style_id: str,
    library_id: int,
    user_message: str,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] | None = None
    async for event in iter_cover_style_agent_stream(
        db,
        style_id=style_id,
        library_id=library_id,
        user_message=user_message,
        conversation_id=conversation_id,
    ):
        if event.get("type") == "done":
            result = event
    if result is None:
        raise CoverStyleAgentError("Agent 未返回结果。")

    return {
        "reply": result["reply"],
        "tools_applied": result["tools_applied"],
        "conversation_id": result["conversation_id"],
        "current_state_diff": result["current_state_diff"],
        "proposed_style": result["proposed_style"],
        "events_added": result.get("events_added", []),
    }
