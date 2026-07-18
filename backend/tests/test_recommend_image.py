"""recommend_image 生图服务测试。"""

from __future__ import annotations

import base64
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.services.recommend_image import ImageProviderError, generate_image_bytes, probe_image_connection
from tests.conftest import make_test_cover_png


@pytest.mark.asyncio
async def test_generate_image_bytes_parses_b64() -> None:
    png = make_test_cover_png()
    b64 = base64.b64encode(png).decode("ascii")
    mock_resp = AsyncMock()
    mock_resp.status_code = 200
    mock_resp.text = ""
    mock_resp.json = lambda: {"data": [{"b64_json": b64}]}

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_resp)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.recommend_image.httpx.AsyncClient", return_value=mock_client):
        result = await generate_image_bytes(
            base_url="https://api.example.com/v1",
            api_key="sk-test",
            model="gemini-3.1-flash-image-count",
            prompt="test poster",
            size_preset_id="xiaohongshu-34",
        )

    assert result.startswith(b"\x89PNG")
    call_kwargs = mock_client.post.call_args.kwargs
    body = call_kwargs["json"]
    assert body["size"] == "3:4"
    assert body["response_format"] == "b64_json"
    assert "aspect_ratio" not in body
    assert "quality" not in body


@pytest.mark.asyncio
async def test_generate_image_bytes_retries_without_response_format() -> None:
    png = make_test_cover_png()
    b64 = base64.b64encode(png).decode("ascii")

    bad_resp = AsyncMock()
    bad_resp.status_code = 400
    bad_resp.text = "unknown parameter response_format"
    bad_resp.reason_phrase = "Bad Request"

    ok_resp = AsyncMock()
    ok_resp.status_code = 200
    ok_resp.text = ""
    ok_resp.json = lambda: {"data": [{"b64_json": b64}]}

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(side_effect=[bad_resp, ok_resp])
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.recommend_image.httpx.AsyncClient", return_value=mock_client):
        result = await generate_image_bytes(
            base_url="https://api.example.com/v1",
            api_key="sk-test",
            model="gemini-3.1-flash-image-count",
            prompt="test poster",
        )

    assert result.startswith(b"\x89PNG")
    assert mock_client.post.await_count == 2
    second_body = mock_client.post.await_args_list[1].kwargs["json"]
    assert "response_format" not in second_body


@pytest.mark.asyncio
async def test_generate_image_bytes_downloads_url() -> None:
    png = make_test_cover_png()
    gen_resp = AsyncMock()
    gen_resp.status_code = 200
    gen_resp.text = ""
    gen_resp.json = lambda: {"data": [{"url": "https://cdn.example.com/out.png"}]}

    get_resp = AsyncMock()
    get_resp.status_code = 200
    get_resp.content = png

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=gen_resp)
    mock_client.get = AsyncMock(return_value=get_resp)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.recommend_image.httpx.AsyncClient", return_value=mock_client):
        result = await generate_image_bytes(
            base_url="https://api.rootflowai.com/v1",
            api_key="sk-test",
            model="gemini-3.1-flash-image-count",
            prompt="test poster",
        )

    assert result == png
    mock_client.get.assert_awaited_once()
    assert mock_client.get.await_args.args[0] == "https://cdn.example.com/out.png"


@pytest.mark.asyncio
async def test_generate_image_bytes_retries_download_without_proxy() -> None:
    png = make_test_cover_png()
    gen_resp = AsyncMock()
    gen_resp.status_code = 200
    gen_resp.text = ""
    gen_resp.json = lambda: {"data": [{"url": "https://cdn.example.com/out.png"}]}

    get_ok = AsyncMock()
    get_ok.status_code = 200
    get_ok.content = png

    default_client = AsyncMock()
    default_client.post = AsyncMock(return_value=gen_resp)
    default_client.get = AsyncMock(side_effect=httpx.ConnectError(""))
    default_client.__aenter__ = AsyncMock(return_value=default_client)
    default_client.__aexit__ = AsyncMock(return_value=None)

    direct_client = AsyncMock()
    direct_client.get = AsyncMock(return_value=get_ok)
    direct_client.__aenter__ = AsyncMock(return_value=direct_client)
    direct_client.__aexit__ = AsyncMock(return_value=None)

    clients = [default_client, direct_client]

    with patch(
        "app.services.recommend_image.httpx.AsyncClient",
        side_effect=clients,
    ):
        result = await generate_image_bytes(
            base_url="https://api.example.com/v1",
            api_key="sk-test",
            model="gemini-3.1-flash-image-count",
            prompt="test poster",
        )

    assert result == png
    direct_client.get.assert_awaited_once()


@pytest.mark.asyncio
async def test_download_url_empty_connect_error_message() -> None:
    gen_resp = AsyncMock()
    gen_resp.status_code = 200
    gen_resp.text = ""
    gen_resp.json = lambda: {"data": [{"url": "https://cdn.example.com/out.png"}]}

    default_client = AsyncMock()
    default_client.post = AsyncMock(return_value=gen_resp)
    default_client.get = AsyncMock(side_effect=httpx.ConnectError(""))
    default_client.__aenter__ = AsyncMock(return_value=default_client)
    default_client.__aexit__ = AsyncMock(return_value=None)

    direct_client = AsyncMock()
    direct_client.get = AsyncMock(side_effect=httpx.ProxyError(""))
    direct_client.__aenter__ = AsyncMock(return_value=direct_client)
    direct_client.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "app.services.recommend_image.httpx.AsyncClient",
        side_effect=[default_client, direct_client],
    ):
        with pytest.raises(ImageProviderError, match=r"cdn\.example\.com.*ProxyError") as ei:
            await generate_image_bytes(
                base_url="https://api.example.com/v1",
                api_key="sk-test",
                model="gemini-3.1-flash-image-count",
                prompt="test",
            )

    assert "下载生图 URL 失败" in str(ei.value)


@pytest.mark.asyncio
async def test_generate_image_bytes_gpt_model_includes_quality() -> None:
    png = make_test_cover_png()
    b64 = base64.b64encode(png).decode("ascii")
    mock_resp = AsyncMock()
    mock_resp.status_code = 200
    mock_resp.text = ""
    mock_resp.json = lambda: {"data": [{"b64_json": b64}]}

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_resp)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.recommend_image.httpx.AsyncClient", return_value=mock_client):
        await generate_image_bytes(
            base_url="https://api.rootflowai.com/v1",
            api_key="sk-test",
            model="gpt-image-2-count",
            prompt="test",
        )

    body = mock_client.post.call_args.kwargs["json"]
    assert body["quality"] == "high"
    assert body["response_format"] == "b64_json"


@pytest.mark.asyncio
async def test_generate_image_bytes_requires_key() -> None:
    with pytest.raises(ImageProviderError, match="API Key"):
        await generate_image_bytes(
            base_url="https://api.example.com/v1",
            api_key="",
            model="gemini-3.1-flash-image-count",
            prompt="test",
        )


@pytest.mark.asyncio
async def test_probe_image_connection_delegates() -> None:
    with patch(
        "app.services.recommend_image.generate_image_bytes",
        new_callable=AsyncMock,
    ) as mock_gen:
        await probe_image_connection(
            base_url="https://api.example.com/v1",
            api_key="sk-test",
            model="gemini-3.1-flash-image-count",
        )
        mock_gen.assert_awaited_once()
