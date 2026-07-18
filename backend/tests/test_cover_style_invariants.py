"""cover_style_invariants 工具层校验测试。"""

import pytest

from app.models.content_factory_cover_style import ContentFactoryCoverStyle
from app.services.cover_style_design_analysis import CoverStyleDesignAnalysis, LayoutSystem
from app.services.cover_style_invariants import (
    CoverStyleInvariantError,
    apply_update_style_report,
    apply_update_design_analysis,
    apply_update_prompt_prefix,
    apply_update_prompt_template,
)

_FULL_TEMPLATE = (
    "主视觉 {project_name} {project_description} "
    "标题 {headline} 副 {cover_texts} 标签 {highlight_tags} "
    "语言 {project_language} 星 {project_stars}"
)


def _style_row(**overrides) -> ContentFactoryCoverStyle:
    defaults = {
        "style_id": "inv-test",
        "project_library_id": 1,
        "label": "Test",
        "source": "manual",
        "prompt_prefix": "1242x1660 vertical cover with safe margins",
        "prompt_template": _FULL_TEMPLATE,
        "negative_prompt": "blur",
        "design_analysis": CoverStyleDesignAnalysis(
            design_system="Bento",
            layout_system=LayoutSystem(structure="2x2 grid", alignment="center"),
        ).model_dump(),
    }
    defaults.update(overrides)
    return ContentFactoryCoverStyle(**defaults)


def test_apply_update_design_analysis_merges_partial_patch() -> None:
    row = _style_row()
    apply_update_design_analysis(
        row,
        {"design_analysis": {"layout_system": {"alignment": "edge-to-edge cards"}}},
    )
    da = row.design_analysis or {}
    assert da["design_system"] == "Bento"
    assert da["layout_system"]["structure"] == "2x2 grid"
    assert da["layout_system"]["alignment"] == "edge-to-edge cards"


def test_apply_update_design_analysis_rejects_empty_patch() -> None:
    row = _style_row()
    with pytest.raises(CoverStyleInvariantError, match="补丁不能为空"):
        apply_update_design_analysis(row, {"design_analysis": {}})


def test_apply_update_design_analysis_rejects_all_empty_strings() -> None:
    row = _style_row()
    with pytest.raises(CoverStyleInvariantError, match="补丁不能为空"):
        apply_update_design_analysis(row, {"design_analysis": {"whitespace_usage": "  "}})


def test_apply_update_prompt_template_rejects_drastic_shortening() -> None:
    long_template = _FULL_TEMPLATE + " " + ("extra detail " * 20)
    row = _style_row(prompt_template=long_template)
    with pytest.raises(CoverStyleInvariantError):
        apply_update_prompt_template(row, {"template": _FULL_TEMPLATE})


def test_apply_update_prompt_prefix_rejects_drastic_shortening() -> None:
    row = _style_row(prompt_prefix="1242x1660 vertical cover with generous side margins and safe zones")
    with pytest.raises(CoverStyleInvariantError):
        apply_update_prompt_prefix(row, {"prompt_prefix": "1242x1660"})


def test_apply_update_style_report_replaces_content() -> None:
    row = _style_row(style_report="旧摘要")
    apply_update_style_report(row, {"style_report": "新摘要：极简科技风。"})
    assert row.style_report == "新摘要：极简科技风。"


def test_apply_update_style_report_rejects_too_long() -> None:
    row = _style_row(style_report="极简 Bento 卡片风")
    with pytest.raises(CoverStyleInvariantError):
        apply_update_style_report(row, {"style_report": "x" * 481})
