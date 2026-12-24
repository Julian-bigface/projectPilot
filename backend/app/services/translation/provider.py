from __future__ import annotations

from typing import Protocol


class TranslationProvider(Protocol):
    """机器翻译 Provider 抽象。"""

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        """将 text 从 source_lang 翻译为 target_lang；source_lang 可为 auto。"""


class TranslationError(Exception):
    """翻译失败（网络、限流、Provider 错误等）。"""


def translate_many(
    provider: TranslationProvider,
    texts: list[str],
    source_lang: str,
    target_lang: str,
) -> list[str]:
    """批量翻译；Provider 未实现 translate_many 时回退为逐条 translate。"""
    if not texts:
        return []
    many = getattr(provider, "translate_many", None)
    if callable(many):
        translated = many(texts, source_lang, target_lang)
        if not isinstance(translated, list) or len(translated) != len(texts):
            raise TranslationError("翻译返回数量不匹配。")
        return [item if isinstance(item, str) else "" for item in translated]
    return [provider.translate(text, source_lang, target_lang) for text in texts]
