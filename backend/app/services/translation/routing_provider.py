"""按额度在火山引擎与免费 Google 之间选择通道。"""

from __future__ import annotations

import threading

from app.services.translation.google_provider import GoogleTranslationProvider
from app.services.translation.provider import (
    TranslationError,
    TranslationProvider,
)
from app.services.translation.provider import (
    translate_many as provider_translate_many,
)
from app.services.translation.volcengine_provider import VolcengineTranslationProvider
from app.services.translation_usage import fallback_threshold_chars


class RoutingTranslationProvider:
    """优先火山引擎；达到回退阈值或单次会超额时改用 Google。"""

    def __init__(
        self,
        *,
        volcengine: VolcengineTranslationProvider | None,
        used_chars: int,
        google: TranslationProvider | None = None,
    ) -> None:
        self._volcengine = volcengine
        self._google = google or GoogleTranslationProvider()
        self._used = max(0, used_chars)
        self._pending = 0
        self._lock = threading.Lock()
        self.last_provider_name = "google"

    @property
    def pending_volcengine_chars(self) -> int:
        with self._lock:
            return self._pending

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        chars = len(text)
        use_volcengine = False
        with self._lock:
            threshold = fallback_threshold_chars()
            if self._volcengine is not None:
                projected = self._used + chars
                if self._used < threshold and projected <= threshold:
                    use_volcengine = True
                    self._used = projected
                    self._pending += chars
        if use_volcengine and self._volcengine is not None:
            try:
                result = self._volcengine.translate(text, source_lang, target_lang)
                self.last_provider_name = "volcengine"
                return result
            except TranslationError:
                with self._lock:
                    self._used = max(0, self._used - chars)
                    self._pending = max(0, self._pending - chars)
                # 火山失败时回退免费通道，避免整次翻译中断
        self.last_provider_name = "google"
        return self._google.translate(text, source_lang, target_lang)

    def translate_many(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]:
        if not texts:
            return []
        assigned_volc: list[bool] = []
        reserved = 0
        with self._lock:
            threshold = fallback_threshold_chars()
            projected = self._used
            for text in texts:
                chars = len(text)
                can_use = (
                    self._volcengine is not None
                    and projected < threshold
                    and projected + chars <= threshold
                )
                assigned_volc.append(can_use)
                if can_use:
                    projected += chars
                    reserved += chars
            if reserved:
                self._used = projected
                self._pending += reserved

        volc_indices = [i for i, use in enumerate(assigned_volc) if use]
        google_indices = [i for i, use in enumerate(assigned_volc) if not use]
        out = [""] * len(texts)

        if volc_indices and self._volcengine is not None:
            volc_texts = [texts[i] for i in volc_indices]
            try:
                translated = provider_translate_many(
                    self._volcengine, volc_texts, source_lang, target_lang
                )
            except TranslationError:
                with self._lock:
                    self._used = max(0, self._used - reserved)
                    self._pending = max(0, self._pending - reserved)
                google_indices = list(range(len(texts)))
                volc_indices = []
            else:
                for index, value in zip(volc_indices, translated, strict=True):
                    out[index] = value
                self.last_provider_name = "volcengine"

        if google_indices:
            google_texts = [texts[i] for i in google_indices]
            translated = provider_translate_many(
                self._google, google_texts, source_lang, target_lang
            )
            for index, value in zip(google_indices, translated, strict=True):
                out[index] = value
            if not volc_indices:
                self.last_provider_name = "google"
        return out

    def consume_pending_volcengine_chars(self) -> int:
        with self._lock:
            pending = self._pending
            self._pending = 0
            return pending
