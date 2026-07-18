"""LLM chat + tool calling 单元测试。"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.services.llm.openai_compatible import OpenAiCompatibleProvider
from app.services.llm.provider import LlmError


@pytest.mark.asyncio
async def test_chat_parses_tool_calls() -> None:
    provider = OpenAiCompatibleProvider(
        base_url="https://api.example.com/v1",
        api_key="sk-test",
        model="gpt-4o",
    )
    response_payload = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_abc",
                            "type": "function",
                            "function": {
                                "name": "update_color_tokens",
                                "arguments": json.dumps(
                                    {"background": "#FF7F50", "reason": "调暖"}
                                ),
                            },
                        }
                    ],
                }
            }
        ]
    }
    mock_response = httpx.Response(200, json=response_payload)
    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.llm.openai_compatible.httpx.AsyncClient", return_value=mock_client):
        result = await provider.chat(
            messages=[{"role": "user", "content": "调暖一点"}],
            tools=[{"type": "function", "function": {"name": "update_color_tokens"}}],
        )

    assert result.content is None
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "update_color_tokens"
    assert "FF7F50" in result.tool_calls[0].arguments


@pytest.mark.asyncio
async def test_chat_returns_text_content() -> None:
    provider = OpenAiCompatibleProvider(
        base_url="https://api.example.com/v1",
        api_key="sk-test",
        model="gpt-4o",
    )
    response_payload = {
        "choices": [{"message": {"role": "assistant", "content": "已将主色调整完毕。"}}]
    }
    mock_response = httpx.Response(200, json=response_payload)
    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.llm.openai_compatible.httpx.AsyncClient", return_value=mock_client):
        result = await provider.chat(messages=[{"role": "user", "content": "hello"}])

    assert result.content == "已将主色调整完毕。"
    assert result.tool_calls == []


@pytest.mark.asyncio
async def test_chat_raises_on_http_error() -> None:
    provider = OpenAiCompatibleProvider(
        base_url="https://api.example.com/v1",
        api_key="sk-test",
        model="gpt-4o",
    )
    mock_response = httpx.Response(401, text="Unauthorized")
    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.llm.openai_compatible.httpx.AsyncClient", return_value=mock_client):
        with pytest.raises(LlmError, match="鉴权失败"):
            await provider.chat(messages=[{"role": "user", "content": "hi"}])
