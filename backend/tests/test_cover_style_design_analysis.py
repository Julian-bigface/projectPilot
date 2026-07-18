"""design_analysis 格式化与出图 prompt 注入测试。"""

from app.services.cover_style_design_analysis import (
    CoverStyleDesignAnalysis,
    ColorStrategy,
    LayoutSystem,
    TypographyStrategy,
    design_analysis_has_content,
    format_design_analysis_for_image_prompt,
    merge_design_analysis_dict,
    prune_design_analysis_patch,
)
from app.services.cover_style_presets import ColorTokens, CoverStylePreset, FontTokens
from app.services.cover_prompt import build_cover_prompt


def test_design_analysis_has_content_detects_nonempty() -> None:
    empty = CoverStyleDesignAnalysis()
    assert design_analysis_has_content(empty) is False
    filled = CoverStyleDesignAnalysis(design_system="Editorial", unique_memory_point="blue arrow bar")
    assert design_analysis_has_content(filled) is True


def test_format_design_analysis_for_image_prompt() -> None:
    analysis = CoverStyleDesignAnalysis(
        design_system="Bento",
        layout_system=LayoutSystem(structure="2x2 card grid", alignment="left aligned"),
        visual_components=["pill tags", "thin divider lines"],
        unique_memory_point="pastel cards with numeric corner badges",
    )
    text = format_design_analysis_for_image_prompt(analysis)
    assert "Bento" in text
    assert "2x2 card grid" in text
    assert "pastel cards" in text


def test_build_cover_prompt_includes_design_analysis() -> None:
    style = CoverStylePreset(
        id="test",
        label="Test",
        prompt_prefix="1242x1660 vertical",
        prompt_template="Cover for {project_name}: {headline}",
        negative_prompt="blur",
        design_analysis=CoverStyleDesignAnalysis(
            design_system="Swiss",
            unique_memory_point="bold left stripe",
        ),
    )

    class _Project:
        name = "Demo"
        description = "desc"
        language = "Python"
        stars = 10

    built = build_cover_prompt(style_id="test", project=_Project(), body_json={}, style=style)
    assert "Swiss" in built.image_prompt
    assert "bold left stripe" in built.image_prompt


def test_merge_design_analysis_dict_preserves_unpatched_fields() -> None:
    base = CoverStyleDesignAnalysis(
        design_system="Bento",
        layout_system=LayoutSystem(structure="2x2 grid", alignment="center"),
    ).model_dump()
    merged = merge_design_analysis_dict(
        base,
        {"layout_system": {"alignment": "left aligned"}},
    )
    assert merged["design_system"] == "Bento"
    assert merged["layout_system"]["structure"] == "2x2 grid"
    assert merged["layout_system"]["alignment"] == "left aligned"


def test_merge_design_analysis_dict_does_not_wipe_on_partial_empty_nested() -> None:
    base = CoverStyleDesignAnalysis(
        design_system="Editorial",
        color_strategy=ColorStrategy(main_color="#3366FF", accent_color="#FF0000"),
    ).model_dump()
    merged = merge_design_analysis_dict(base, {"layout_system": {"structure": "wide cards"}})
    assert merged["design_system"] == "Editorial"
    assert merged["color_strategy"]["main_color"] == "#3366FF"
    assert merged["layout_system"]["structure"] == "wide cards"


def test_prune_design_analysis_patch_strips_empty_values() -> None:
    assert prune_design_analysis_patch({}) == {}
    assert prune_design_analysis_patch({"whitespace_usage": "", "layout_system": {}}) == {}
    assert prune_design_analysis_patch(
        {"layout_system": {"structure": "三行卡片", "alignment": ""}, "design_system": "Bento"}
    ) == {"layout_system": {"structure": "三行卡片"}, "design_system": "Bento"}
