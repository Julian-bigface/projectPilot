from __future__ import annotations

from pydantic import BaseModel, Field

from app.services.translation import SUPPORTED_TARGET_LANGS


class TranslationQuotaRead(BaseModel):
    period: str = Field(..., description="用量统计月份 YYYY-MM")
    quota_chars: int = Field(..., description="火山引擎每月免费字符额度")
    used_chars: int = Field(..., description="本月已计入火山引擎的源文字符数")
    remaining_chars: int = Field(..., description="距离免费额度剩余字符数")
    used_ratio: float = Field(..., description="已用比例 0-1")
    fallback_threshold_chars: int = Field(..., description="开始回退免费通道的字符阈值")
    fallback_threshold_ratio: float = Field(..., description="回退阈值比例")
    fallback_active: bool = Field(..., description="是否已达到回退阈值")


class TranslationSettingsRead(BaseModel):
    provider: str = Field(..., description="当前实际使用的翻译通道：volcengine 或 google")
    target_lang: str = Field(..., description="目标语言 BCP-47")
    supported_target_langs: list[str] = Field(
        default_factory=lambda: list(SUPPORTED_TARGET_LANGS),
        description="可选目标语言列表",
    )
    auto_translate_descriptions: bool = Field(
        True,
        description="发现频道列表是否自动翻译简介并默认显示译文",
    )
    has_volcengine_keys: bool = Field(False, description="是否已保存火山引擎 AccessKey")
    volcengine_access_key_preview: str | None = Field(
        None, description="AccessKey ID 末四位预览"
    )
    quota: TranslationQuotaRead = Field(..., description="火山引擎本月免费额度进度")


class TranslationSettingsUpdate(BaseModel):
    target_lang: str | None = Field(None, min_length=2, max_length=16)
    auto_translate_descriptions: bool | None = None
    volcengine_access_key_id: str | None = Field(None, max_length=128)
    volcengine_secret_access_key: str | None = Field(None, max_length=256)
    clear_volcengine_keys: bool | None = None


class TranslationTestResponse(BaseModel):
    ok: bool
    sample: str | None = None
    message: str | None = None
    provider: str | None = None
