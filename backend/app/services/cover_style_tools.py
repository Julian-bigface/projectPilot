"""Cover Style Agent — OpenAI-compatible tool schemas."""

from __future__ import annotations

_DESIGN_ANALYSIS_PATCH_SCHEMA: dict = {
    "type": "object",
    "description": (
        "Partial patch：只传需修改的字段，至少 1 个非空项。"
        "示例 {\"layout_system\": {\"structure\": \"上中下三区\"}, \"whitespace_usage\": \"大留白\"}。"
        "禁止 {} 或仅含空字符串。"
    ),
    "minProperties": 1,
    "properties": {
        "design_category": {"type": "string", "description": "设计类别"},
        "design_system": {"type": "string", "description": "设计体系，如 Bento、Editorial"},
        "overall_mood": {"type": "string", "description": "整体气质"},
        "information_density": {"type": "string", "description": "信息密度"},
        "whitespace_usage": {"type": "string", "description": "留白用法"},
        "unique_memory_point": {"type": "string", "description": "独特记忆点"},
        "visual_components": {
            "type": "array",
            "items": {"type": "string"},
            "description": "视觉组件列表",
        },
        "typography_strategy": {
            "type": "object",
            "description": "字体策略（partial）",
            "properties": {
                "title_ratio": {"type": "string", "description": "标题占比"},
                "weight": {"type": "string", "description": "字重策略"},
                "hierarchy_levels": {"type": "string", "description": "层级数"},
            },
        },
        "layout_system": {
            "type": "object",
            "description": "布局（partial）",
            "properties": {
                "structure": {"type": "string", "description": "布局结构，如三行卡片、Bento grid"},
                "alignment": {"type": "string", "description": "对齐方式"},
            },
        },
        "color_strategy": {
            "type": "object",
            "description": "配色说明（勿改 main_color，主色请用 update_color_tokens）",
            "properties": {
                "accent_color": {"type": "string"},
                "background_note": {"type": "string"},
            },
        },
    },
}

COVER_STYLE_TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "update_color_tokens",
            "description": (
                "修改颜色 token（background 为主色、accent 点缀色、text_safe 文字安全色）。"
                "会自动同步 design_analysis.color_strategy。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "background": {
                        "type": "string",
                        "description": "主色/背景 hex，例如 #FF7F50",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                    },
                    "accent": {
                        "type": "string",
                        "description": "点缀色 hex",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                    },
                    "text_safe": {
                        "type": "string",
                        "description": "文字安全色 hex",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                    },
                    "reason": {
                        "type": "string",
                        "description": "修改原因，写入 revision 历史",
                        "minLength": 1,
                        "maxLength": 200,
                    },
                },
                "required": ["reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_font_tokens",
            "description": "修改字体 token（heading/body/accent，取值 sans|serif|mono|display）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string", "enum": ["sans", "serif", "mono", "display"]},
                    "body": {"type": "string", "enum": ["sans", "serif", "mono", "display"]},
                    "accent": {"type": "string", "enum": ["sans", "serif", "mono", "display"]},
                    "reason": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "required": ["reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_prompt_template",
            "description": (
                "修改主视觉与构图模板。必须保留全部 7 个占位符："
                "{project_name}, {project_description}, {headline}, "
                "{cover_texts}, {highlight_tags}, {project_language}, {project_stars}。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "template": {"type": "string", "minLength": 10},
                    "reason": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "required": ["template", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_prompt_prefix",
            "description": "修改画面前缀 prompt_prefix（尺寸、构图、气质等英文描述）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt_prefix": {"type": "string", "minLength": 10},
                    "reason": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "required": ["prompt_prefix", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_negative_prompt",
            "description": "修改负向提示词。",
            "parameters": {
                "type": "object",
                "properties": {
                    "negative": {"type": "string", "minLength": 1},
                    "reason": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "required": ["negative", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_design_analysis",
            "description": (
                "修改 design_analysis 十维结构化拆解。"
                "参数必须是合法 JSON object；design_analysis 必须是 partial patch object"
                "（至少 1 个非空字段），禁止 null / 空 {} / 缺值。"
                "可改 layout_system.structure、whitespace_usage、design_system 等。"
                "改主色请用 update_color_tokens，不要在此工具填 color_strategy.main_color。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "design_analysis": _DESIGN_ANALYSIS_PATCH_SCHEMA,
                    "reason": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "required": ["design_analysis", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_style_label",
            "description": "修改风格标签名称。",
            "parameters": {
                "type": "object",
                "properties": {
                    "label": {"type": "string", "minLength": 1, "maxLength": 64},
                    "reason": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "required": ["label", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_style_report",
            "description": (
                "整段替换 style_report（1–3 句极简中文，≤480 字）。"
                "写「是什么风格、适合什么项目」；风格定位/气质/配色方向变化时应同步重写，"
                "与 design_analysis / prompt 一致；可删改旧摘要，禁止追加堆叠。"
                "构图/留白/自适应/卡片规则等细则写入 design_analysis、"
                "prompt_template、prompt_prefix 或 negative_prompt，勿写入 style_report。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "style_report": {"type": "string", "minLength": 1, "maxLength": 480},
                    "reason": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "required": ["style_report", "reason"],
            },
        },
    },
]

TOOL_TO_EVENT_TYPE = {
    "update_color_tokens": "color_tokens_changed",
    "update_font_tokens": "font_tokens_changed",
    "update_prompt_template": "prompt_template_changed",
    "update_prompt_prefix": "prompt_prefix_changed",
    "update_negative_prompt": "negative_prompt_changed",
    "update_design_analysis": "design_analysis_changed",
    "set_style_label": "label_changed",
    "update_style_report": "style_report_changed",
}
