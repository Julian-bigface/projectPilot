"""内容工厂 — recommend_image 场景：OpenAI 兼容 images/generations。"""

from __future__ import annotations

import base64
import binascii
import json
import logging
from typing import Any
from urllib.parse import urlparse

import httpx

from app.services.cover_size_presets import size_for_preset
from app.services.llm.provider import LlmError

# RootFlowAI 生图可能 30–150s；见 https://rootflowai.com/docs/guide/image-generation
_DEFAULT_TIMEOUT = httpx.Timeout(900.0, connect=30.0)
_DOWNLOAD_HEADERS = {"User-Agent": "ProjectPilot/1.0 (cover-style example image)"}
_logger = logging.getLogger(__name__)

_IMAGE_TEST_PROMPT = (
    "Minimal 3:4 vertical promo poster test, dark background, "
    "single word TEST in clear sans-serif, no watermark."
)


class ImageProviderError(LlmError):
    """生图 Provider 错误。"""


def _images_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}/images/generations"


def _is_gpt_image_model(model: str) -> bool:
    return "gpt-image" in model.lower()


def _format_httpx_error(err: BaseException) -> str:
    """httpx 部分错误（如空 ProxyError/ConnectError）str() 为空，需补类型名。"""
    msg = str(err).strip()
    name = type(err).__name__
    if msg:
        return f"{name}: {msg}"
    cause = err.__cause__ or err.__context__
    if cause is not None:
        cause_msg = str(cause).strip()
        if cause_msg:
            return f"{name}: {type(cause).__name__}: {cause_msg}"
        return f"{name}: {type(cause).__name__}"
    if err.args:
        joined = "; ".join(str(a).strip() for a in err.args if str(a).strip())
        if joined:
            return f"{name}: {joined}"
    return name


def _url_host(url: str) -> str:
    try:
        return urlparse(url).netloc or "?"
    except Exception:
        return "?"


def _build_request_body(
    *,
    model: str,
    prompt: str,
    size: str,
    response_format: str | None = "b64_json",
) -> dict[str, Any]:
    """按 RootFlowAI 图像 API 构造请求体（size 比例/像素）。

    优先请求 b64_json，避免二次下载 CDN（部分网络下代理/SSL 会失败）。
    """
    body: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "n": 1,
        "size": size,
    }
    if response_format:
        body["response_format"] = response_format
    if _is_gpt_image_model(model):
        body["quality"] = "high"
    return body


async def _download_image_url(client: httpx.AsyncClient, url: str) -> bytes:
    host = _url_host(url)

    async def _get(c: httpx.AsyncClient) -> httpx.Response:
        return await c.get(url, headers=_DOWNLOAD_HEADERS)

    try:
        resp = await _get(client)
    except httpx.HTTPError as err:
        # 系统代理常导致 CDN SSL/连接失败（str(err) 可能为空）；直连重试一次。
        _logger.warning(
            "download image url via default client failed host=%s err=%s; retry trust_env=False",
            host,
            _format_httpx_error(err),
        )
        try:
            async with httpx.AsyncClient(
                timeout=_DEFAULT_TIMEOUT,
                follow_redirects=True,
                trust_env=False,
            ) as direct:
                resp = await _get(direct)
        except httpx.HTTPError as err2:
            raise ImageProviderError(
                f"下载生图 URL 失败（{host}）：{_format_httpx_error(err2)}"
            ) from err2

    if resp.status_code >= 400:
        raise ImageProviderError(
            f"下载生图 URL 失败（{host}，HTTP {resp.status_code}）。"
        )
    content = resp.content
    if not content:
        raise ImageProviderError(f"生图 URL 返回空内容（{host}）。")
    return content


def _extract_image_bytes(data: dict[str, Any], raw_item: dict[str, Any]) -> tuple[str | None, str | None]:
    """返回 (b64_json, url) 二选一。"""
    b64 = raw_item.get("b64_json")
    if isinstance(b64, str) and b64.strip():
        return b64.strip(), None
    url = raw_item.get("url")
    if isinstance(url, str) and url.strip():
        return None, url.strip()
    return None, None


async def generate_image_bytes(
    *,
    base_url: str,
    api_key: str,
    model: str,
    prompt: str,
    size_preset_id: str | None = None,
    negative_prompt: str | None = None,
) -> bytes:
    if not api_key.strip():
        raise ImageProviderError("未配置生图 API Key，请在设置 → AI → 推荐配图中配置。")

    size = size_for_preset(size_preset_id)
    full_prompt = prompt.strip()
    if negative_prompt and negative_prompt.strip():
        full_prompt = f"{full_prompt}\n\nAvoid: {negative_prompt.strip()}"

    body = _build_request_body(model=model, prompt=full_prompt, size=size)

    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    url = _images_url(base_url)

    try:
        async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT, follow_redirects=True) as client:
            resp = await client.post(url, json=body, headers=headers)
            # 部分中转站不支持 response_format=b64_json，回退默认（通常返回 url）。
            if (
                resp.status_code >= 400
                and "response_format" in body
                and resp.status_code != 401
            ):
                body_retry = {k: v for k, v in body.items() if k != "response_format"}
                resp = await client.post(url, json=body_retry, headers=headers)

            if resp.status_code == 401:
                raise ImageProviderError("生图鉴权失败，请检查 API Key。")
            if resp.status_code >= 400:
                detail = resp.text[:800] if resp.text else resp.reason_phrase
                raise ImageProviderError(
                    f"生图请求失败（HTTP {resp.status_code}）：{detail}"
                )

            try:
                data = resp.json()
            except json.JSONDecodeError as err:
                raise ImageProviderError("生图响应不是有效 JSON。") from err

            items = data.get("data")
            if not isinstance(items, list) or not items:
                raise ImageProviderError("生图响应缺少 data。")
            first = items[0]
            if not isinstance(first, dict):
                raise ImageProviderError("生图响应 data[0] 无效。")

            b64, image_url = _extract_image_bytes(data, first)
            if b64:
                try:
                    return base64.b64decode(b64)
                except (ValueError, binascii.Error) as err:
                    raise ImageProviderError("生图返回的 base64 无效。") from err
            if image_url:
                return await _download_image_url(client, image_url)

            raise ImageProviderError(
                "生图响应缺少 url 或 b64_json；请确认模型名与令牌分组（GPT绘图计次 / Gemini绘图计次）匹配。"
            )
    except ImageProviderError:
        raise
    except httpx.HTTPError as err:
        raise ImageProviderError(f"生图网络错误：{_format_httpx_error(err)}") from err


async def probe_image_connection(
    *,
    base_url: str,
    api_key: str,
    model: str,
) -> None:
    """最小生图探测；成功则返回，失败抛 ImageProviderError。"""
    await generate_image_bytes(
        base_url=base_url,
        api_key=api_key,
        model=model,
        prompt=_IMAGE_TEST_PROMPT,
        size_preset_id="xiaohongshu-34",
    )
