from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ChatToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class ChatCompletionResult:
    content: str | None
    tool_calls: list[ChatToolCall] = field(default_factory=list)
    raw_message: dict[str, Any] | None = None


class LlmProvider(Protocol):
    """LLM Provider 抽象（OpenAI 兼容 chat/completions）。"""

    async def complete(
        self,
        *,
        system: str,
        user: str,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        json_mode: bool = True,
        user_images: list[tuple[bytes, str]] | None = None,
    ) -> str:
        """返回 assistant 文本内容。"""

    def complete_stream(
        self,
        *,
        system: str,
        user: str,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        json_mode: bool = True,
        user_images: list[tuple[bytes, str]] | None = None,
    ) -> AsyncIterator[str]:
        """流式返回 assistant 文本增量。"""
        ...

    async def chat(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = "auto",
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> ChatCompletionResult:
        """多轮 messages + 可选 tools（function calling）。"""
        ...


class LlmError(Exception):
    """LLM 调用失败（网络、鉴权、Provider 错误等）。"""
