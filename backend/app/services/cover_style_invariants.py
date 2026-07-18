from __future__ import annotations

import re

from pydantic import ValidationError

from app.models.content_factory_cover_style import ContentFactoryCoverStyle
from app.services.cover_style_design_analysis import (
    CoverStyleDesignAnalysis,
    design_analysis_has_content,
    merge_design_analysis_dict,
    parse_design_analysis,
    prune_design_analysis_patch,
)
from app.services.cover_style_presets import ColorTokens, FontTokens

_REQUIRED_PLACEHOLDERS = (
    "{project_name}",
    "{project_description}",
    "{headline}",
    "{cover_texts}",
    "{highlight_tags}",
    "{project_language}",
    "{project_stars}",
)

_HEX_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")
_MIN_TEXT_RETAIN_RATIO = 0.35
_STYLE_REPORT_MAX_LEN = 480


def normalize_multiline_text(value: str) -> str:
    if not value or "\\n" not in value:
        return value
    return value.replace("\\n", "\n").replace("\\t", "\t")


class CoverStyleInvariantError(Exception):
    """业务不变量违反。"""


def validate_prompt_template_placeholders(template: str) -> None:
    missing = [p for p in _REQUIRED_PLACEHOLDERS if p not in template]
    if missing:
        joined = ", ".join(missing)
        raise CoverStyleInvariantError(f"缺少占位符：{joined}")


def validate_hex_color(value: str, field_name: str) -> None:
    if not _HEX_PATTERN.match(value):
        raise CoverStyleInvariantError(f"{field_name} 不是合法 hex 颜色：{value}")


def _color_tokens_from_row(row: ContentFactoryCoverStyle) -> ColorTokens:
    try:
        return ColorTokens.model_validate(row.color_tokens or {})
    except Exception:
        return ColorTokens()


def _font_tokens_from_row(row: ContentFactoryCoverStyle) -> FontTokens:
    try:
        return FontTokens.model_validate(row.font_tokens or {})
    except Exception:
        return FontTokens()


def _design_analysis_from_row(row: ContentFactoryCoverStyle) -> CoverStyleDesignAnalysis:
    parsed = parse_design_analysis(row.design_analysis)
    return parsed or CoverStyleDesignAnalysis()


def snapshot_style_row(row: ContentFactoryCoverStyle) -> dict:
    color = _color_tokens_from_row(row)
    font = _font_tokens_from_row(row)
    design = _design_analysis_from_row(row)
    return {
        "label": row.label,
        "prompt_prefix": row.prompt_prefix or "",
        "prompt_template": row.prompt_template or "",
        "negative_prompt": row.negative_prompt or "",
        "color_tokens": color.model_dump(),
        "font_tokens": font.model_dump(),
        "style_report": row.style_report or "",
        "design_analysis": design.model_dump(),
    }


def restore_style_row(row: ContentFactoryCoverStyle, snapshot: dict) -> None:
    """将 ORM 行恢复为 snapshot（Agent B2：流末不持久化 tool 变更）。"""
    row.label = snapshot["label"]
    row.prompt_prefix = snapshot["prompt_prefix"]
    row.prompt_template = snapshot["prompt_template"]
    row.negative_prompt = snapshot["negative_prompt"]
    row.color_tokens = snapshot["color_tokens"]
    row.font_tokens = snapshot["font_tokens"]
    row.style_report = snapshot["style_report"]
    row.design_analysis = snapshot["design_analysis"]


def apply_update_color_tokens(row: ContentFactoryCoverStyle, args: dict) -> None:
    color = _color_tokens_from_row(row)
    if "background" in args:
        validate_hex_color(args["background"], "background")
        color = color.model_copy(update={"background": args["background"]})
    if "accent" in args:
        validate_hex_color(args["accent"], "accent")
        color = color.model_copy(update={"accent": args["accent"]})
    if "text_safe" in args:
        validate_hex_color(args["text_safe"], "text_safe")
        color = color.model_copy(update={"text_safe": args["text_safe"]})
    row.color_tokens = color.model_dump()

    design = _design_analysis_from_row(row)
    if "background" in args:
        design.color_strategy.main_color = args["background"]
    if "accent" in args:
        design.color_strategy.accent_color = args["accent"]
    row.design_analysis = design.model_dump()


def apply_update_font_tokens(row: ContentFactoryCoverStyle, args: dict) -> None:
    font = _font_tokens_from_row(row)
    allowed = {"heading", "body", "accent"}
    updates = {k: v for k, v in args.items() if k in allowed and isinstance(v, str)}
    if not updates:
        raise CoverStyleInvariantError("font_tokens 至少提供一个字段")
    for key, value in updates.items():
        if value not in ("sans", "serif", "mono", "display"):
            raise CoverStyleInvariantError(f"font_tokens.{key} 无效：{value}")
    font = font.model_copy(update=updates)
    row.font_tokens = font.model_dump()


def apply_update_prompt_template(row: ContentFactoryCoverStyle, args: dict) -> None:
    template = str(args.get("template", "")).strip()
    if not template:
        raise CoverStyleInvariantError("template 不能为空")
    validate_prompt_template_placeholders(template)
    old = (row.prompt_template or "").strip()
    if len(old) >= 80 and len(template) < len(old) * _MIN_TEXT_RETAIN_RATIO:
        raise CoverStyleInvariantError(
            "新 template 过短，疑似误清空。请在现有 template 基础上修改，保留原有结构与占位符。"
        )
    row.prompt_template = normalize_multiline_text(template)


def apply_update_negative_prompt(row: ContentFactoryCoverStyle, args: dict) -> None:
    negative = str(args.get("negative", "")).strip()
    if not negative:
        raise CoverStyleInvariantError("negative 不能为空")
    row.negative_prompt = normalize_multiline_text(negative)


def apply_update_design_analysis(row: ContentFactoryCoverStyle, args: dict) -> None:
    raw = args.get("design_analysis")
    if not isinstance(raw, dict):
        raise CoverStyleInvariantError("design_analysis 必须是 object")
    pruned = prune_design_analysis_patch(raw)
    if not pruned:
        raise CoverStyleInvariantError(
            "design_analysis 补丁不能为空，请至少传入 1 个非空字段，"
            "例如 layout_system.structure、whitespace_usage 或 design_system"
        )

    current = _design_analysis_from_row(row)
    merged = merge_design_analysis_dict(current.model_dump(), pruned)
    try:
        new_da = CoverStyleDesignAnalysis.model_validate(merged)
    except ValidationError as err:
        raise CoverStyleInvariantError(f"design_analysis 校验失败：{err}") from err

    if design_analysis_has_content(current) and not design_analysis_has_content(new_da):
        raise CoverStyleInvariantError(
            "design_analysis 变更会导致内容被清空，请仅 patch 需修改的字段"
        )

    color = _color_tokens_from_row(row)
    if (
        new_da.color_strategy.main_color.strip()
        and new_da.color_strategy.main_color != color.background
    ):
        raise CoverStyleInvariantError(
            "design_analysis.color_strategy.main_color 与 color_tokens.background 不一致，"
            "请用 update_color_tokens 改主色"
        )
    row.design_analysis = new_da.model_dump()


def apply_set_style_label(row: ContentFactoryCoverStyle, args: dict) -> None:
    label = str(args.get("label", "")).strip()
    if not label or len(label) > 128:
        raise CoverStyleInvariantError("label 长度须在 1–128")
    row.label = label


def apply_update_style_report(row: ContentFactoryCoverStyle, args: dict) -> None:
    report = normalize_multiline_text(str(args.get("style_report", "")).strip())
    if not report:
        raise CoverStyleInvariantError("style_report 不能为空")
    if len(report) > _STYLE_REPORT_MAX_LEN:
        raise CoverStyleInvariantError(
            f"风格说明总长超限（≤{_STYLE_REPORT_MAX_LEN} 字）。"
            "请只写 1–3 句极简摘要；构图/留白/自适应等细则写入 design_analysis 或 prompt 字段"
        )
    row.style_report = report


def apply_update_prompt_prefix(row: ContentFactoryCoverStyle, args: dict) -> None:
    prefix = str(args.get("prompt_prefix", "")).strip()
    if not prefix:
        raise CoverStyleInvariantError("prompt_prefix 不能为空")
    old = (row.prompt_prefix or "").strip()
    if len(old) >= 40 and len(prefix) < len(old) * _MIN_TEXT_RETAIN_RATIO:
        raise CoverStyleInvariantError(
            "新 prompt_prefix 过短，疑似误清空。请在现有前缀基础上修改。"
        )
    row.prompt_prefix = normalize_multiline_text(prefix)


TOOL_APPLIERS = {
    "update_color_tokens": apply_update_color_tokens,
    "update_font_tokens": apply_update_font_tokens,
    "update_prompt_template": apply_update_prompt_template,
    "update_negative_prompt": apply_update_negative_prompt,
    "update_design_analysis": apply_update_design_analysis,
    "set_style_label": apply_set_style_label,
    "update_style_report": apply_update_style_report,
    "update_prompt_prefix": apply_update_prompt_prefix,
}
