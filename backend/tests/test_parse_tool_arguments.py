"""parse_tool_arguments 容错测试。"""

from __future__ import annotations

import json

from app.services.llm.json_extract import parse_tool_arguments


def test_parse_tool_arguments_accepts_dict() -> None:
    assert parse_tool_arguments({"reason": "x", "background": "#FF0000"})["reason"] == "x"


def test_parse_tool_arguments_trailing_commas() -> None:
    raw = '{"design_analysis": {"whitespace_usage": "大留白",}, "reason": "充实底部",}'
    data = parse_tool_arguments(raw)
    assert data["reason"] == "充实底部"
    assert data["design_analysis"]["whitespace_usage"] == "大留白"


def test_parse_tool_arguments_single_quotes_python_literal() -> None:
    raw = "{'design_analysis': {'layout_system': {'structure': '三区'}}, 'reason': '调布局'}"
    data = parse_tool_arguments(raw)
    assert data["design_analysis"]["layout_system"]["structure"] == "三区"


def test_parse_tool_arguments_undefined_to_null() -> None:
    raw = '{"design_analysis": undefined, "reason": "x"}'
    data = parse_tool_arguments(raw)
    assert data["design_analysis"] is None
    assert data["reason"] == "x"


def test_parse_tool_arguments_empty_value_after_colon() -> None:
    """线上 char20：缺值修复为 null 后可解析。"""
    raw = '{"design_analysis": , "reason": "充实底部视觉"}'
    data = parse_tool_arguments(raw)
    assert data["design_analysis"] is None
    assert data["reason"] == "充实底部视觉"


def test_parse_tool_arguments_empty_brace_value() -> None:
    raw = '{"design_analysis": }'
    data = parse_tool_arguments(raw)
    assert data["design_analysis"] is None


def test_parse_tool_arguments_unquoted_keys() -> None:
    raw = '{design_analysis: {whitespace_usage: "大留白"}, reason: "x"}'
    data = parse_tool_arguments(raw)
    assert data["design_analysis"]["whitespace_usage"] == "大留白"


def test_parse_tool_arguments_double_encoded() -> None:
    inner = {"design_analysis": {"overall_mood": "克制"}, "reason": "同步气质"}
    raw = json.dumps(json.dumps(inner, ensure_ascii=False))
    data = parse_tool_arguments(raw)
    assert data["reason"] == "同步气质"
