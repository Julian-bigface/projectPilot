from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class PlainTextTranslateRequest(BaseModel):
    content: str = Field(..., min_length=1, description="待翻译的纯文本")

    @field_validator("content")
    @classmethod
    def strip_and_require_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("content 不能为空")
        return stripped


class PlainTextTranslateRead(BaseModel):
    translated: str


class BatchTextTranslateRequest(BaseModel):
    contents: list[str] = Field(..., min_length=1, max_length=50, description="待翻译的纯文本列表")


class BatchTextTranslateItem(BaseModel):
    source: str
    translated: str | None = Field(None, description="翻译失败或原文为空时为 null")


class BatchTextTranslateRead(BaseModel):
    items: list[BatchTextTranslateItem]


class CachedReadmeBlocksRead(BaseModel):
    blocks: list[str] = Field(default_factory=list)
    translated: list[str | None] = Field(
        default_factory=list,
        description="与 blocks 一一对应；null 表示本地尚无该段译文",
    )


class ReadmeBlocksTranslateRequest(BaseModel):
    contents: list[str] = Field(
        ...,
        min_length=1,
        max_length=40,
        description="待翻译的 Markdown 段落列表",
    )


class ReadmeBlocksTranslateRead(BaseModel):
    translated: list[str]
