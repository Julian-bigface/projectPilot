from __future__ import annotations

from pydantic import BaseModel, Field

from app.services.translation import SUPPORTED_TARGET_LANGS


class TranslationSettingsRead(BaseModel):
    provider: str = Field(..., description="翻译 Provider（首版固定 google）")
    target_lang: str = Field(..., description="目标语言 BCP-47")
    supported_target_langs: list[str] = Field(
        default_factory=lambda: list(SUPPORTED_TARGET_LANGS),
        description="可选目标语言列表",
    )
    auto_translate_descriptions: bool = Field(
        True,
        description="发现频道列表是否自动翻译简介并默认显示译文",
    )


class TranslationSettingsUpdate(BaseModel):
    target_lang: str | None = Field(None, min_length=2, max_length=16)
    auto_translate_descriptions: bool | None = None


class TranslationTestResponse(BaseModel):
    ok: bool
    sample: str | None = None
    message: str | None = None
