"""火山引擎机器翻译 TranslateText。"""

from __future__ import annotations

import json
import threading

import httpx

from app.services.translation.provider import TranslationError
from app.services.translation.volcengine_sign import sign_headers

VOLCENGINE_HOST = "translate.volcengineapi.com"
VOLCENGINE_REGION = "cn-north-1"
VOLCENGINE_SERVICE = "translate"
VOLCENGINE_ACTION = "TranslateText"
VOLCENGINE_VERSION = "2020-06-01"
VOLCENGINE_MAX_CHARS = 5000
VOLCENGINE_MAX_ITEMS = 16

_LANG_MAP = {
    "zh-CN": "zh",
    "zh-TW": "zh-Hant",
    "en": "en",
    "ja": "ja",
    "ko": "ko",
}

_shared_client: httpx.Client | None = None
_shared_client_lock = threading.Lock()


def to_volcengine_lang(code: str) -> str | None:
    normalized = code.strip()
    if not normalized or normalized.lower() == "auto":
        return None
    return _LANG_MAP.get(normalized, normalized)


def _get_shared_client() -> httpx.Client:
    global _shared_client
    with _shared_client_lock:
        if _shared_client is None:
            _shared_client = httpx.Client(timeout=20.0)
        return _shared_client


class VolcengineTranslationProvider:
    """火山引擎官方文本翻译。"""

    def __init__(self, access_key_id: str, secret_access_key: str) -> None:
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key

    @classmethod
    def reset_shared_client(cls) -> None:
        """关闭进程内复用的 HTTP 连接，供测试隔离使用。"""
        global _shared_client
        with _shared_client_lock:
            if _shared_client is not None:
                _shared_client.close()
            _shared_client = None

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        return self.translate_many([text], source_lang, target_lang)[0]

    def translate_many(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]:
        if not texts:
            return []
        target = to_volcengine_lang(target_lang)
        if not target:
            raise TranslationError("目标语言无效。")
        source = to_volcengine_lang(source_lang)
        out: list[str] = []
        batch: list[str] = []
        batch_chars = 0

        def flush() -> None:
            nonlocal batch, batch_chars
            if not batch:
                return
            out.extend(self._request(batch, source, target))
            batch = []
            batch_chars = 0

        for text in texts:
            if not text.strip():
                flush()
                out.append(text)
                continue
            if len(text) > VOLCENGINE_MAX_CHARS:
                raise TranslationError("单次翻译文本超过火山引擎 5000 字符上限。")
            if batch and (
                len(batch) >= VOLCENGINE_MAX_ITEMS or batch_chars + len(text) > VOLCENGINE_MAX_CHARS
            ):
                flush()
            batch.append(text)
            batch_chars += len(text)
        flush()
        if len(out) != len(texts):
            raise TranslationError("火山引擎翻译返回数量不匹配。")
        return out

    def _request(self, texts: list[str], source: str | None, target: str) -> list[str]:
        payload: dict[str, object] = {
            "TargetLanguage": target,
            "TextList": texts,
        }
        if source:
            payload["SourceLanguage"] = source
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        query = f"Action={VOLCENGINE_ACTION}&Version={VOLCENGINE_VERSION}"
        headers = sign_headers(
            method="POST",
            host=VOLCENGINE_HOST,
            path="/",
            query=query,
            body=body,
            access_key_id=self._access_key_id,
            secret_access_key=self._secret_access_key,
            region=VOLCENGINE_REGION,
            service=VOLCENGINE_SERVICE,
        )
        url = f"https://{VOLCENGINE_HOST}/?{query}"
        try:
            response = _get_shared_client().post(url, content=body, headers=headers)
        except httpx.HTTPError as err:
            raise TranslationError("火山引擎翻译请求失败，请检查网络后重试。") from err
        try:
            data = response.json()
        except ValueError as err:
            raise TranslationError("火山引擎翻译返回无法解析。") from err
        if not isinstance(data, dict):
            raise TranslationError("火山引擎翻译返回无法解析。")
        metadata = data.get("ResponseMetadata")
        if isinstance(metadata, dict) and metadata.get("Error"):
            error = metadata["Error"]
            message = ""
            if isinstance(error, dict):
                message = str(error.get("Message") or error.get("Code") or "")
            raise TranslationError(message or "火山引擎翻译失败。")
        if response.status_code >= 400:
            raise TranslationError(f"火山引擎翻译失败：HTTP {response.status_code}")
        items = data.get("TranslationList")
        if not isinstance(items, list) or len(items) != len(texts):
            raise TranslationError("火山引擎翻译返回为空。")
        translated: list[str] = []
        for item in items:
            value = item.get("Translation") if isinstance(item, dict) else None
            if not isinstance(value, str) or not value.strip():
                raise TranslationError("火山引擎翻译返回为空。")
            translated.append(value)
        return translated
