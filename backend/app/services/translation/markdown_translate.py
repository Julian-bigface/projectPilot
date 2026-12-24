from __future__ import annotations

import re

from app.services.translation import _FENCE_PATTERN, _MAX_CHUNK_CHARS
from app.services.translation.provider import TranslationError, TranslationProvider, translate_many

# 徽章嵌套链接、图片/链接、行内 code、HTML 注释、HTML 标签：整段保留，不送入 MT
# 嵌套徽章须先于普通链接匹配；链接须在内联 code 之前匹配，避免 [`/cmd`](url) 被拆坏
_PRESERVE_TOKEN = re.compile(
    r"(\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\))"
    r"|(!?\[[^\]]+\]\([^)]*\))"
    r"|(`[^`\n]+`)"
    r"|(<!--[\s\S]*?-->)"
    r"|(<[^>]+>)"
)

_ALERT_MARK = re.compile(
    r"^\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$",
    re.IGNORECASE,
)
_LINE_PREFIX = re.compile(
    r"^(?:"
    r"(?:\s{0,3}>[ \t]?)+"
    r"|\s{0,3}#{1,6}[ \t]+"
    r"|[ \t]*(?:[-*+]|\d+[.)])[ \t]+"
    r")"
)
_TASK_PREFIX = re.compile(r"^\[(?: |x|X)\][ \t]+")
_MD_BLOCK_CACHE_PREFIX = "mdfmt:2:"

_HTML_FENCE_LANGS = frozenset({"", "html", "xml"})
_HTML_MARKUP_HINT = re.compile(
    r"<\s*(?:a|div|p|h[1-6]|img|span|center|table|section|header|footer|nav|ul|ol|li|br|hr)\b",
    re.IGNORECASE,
)


def _extract_fenced_inner(segment: str) -> tuple[str, str] | None:
    """解析 fenced block，返回 (lang, inner)；格式非法时返回 None。"""
    stripped = segment.strip()
    if not stripped.startswith("```"):
        return None
    lines = stripped.split("\n")
    if len(lines) < 2 or lines[-1].strip() != "```":
        return None
    lang = lines[0].strip()[3:].strip().lower()
    inner = "\n".join(lines[1:-1])
    return lang, inner


def _is_html_markup_block(inner: str) -> bool:
    """是否为 README 常见的展示用 HTML（链接/图片/居中布局等）。"""
    s = inner.strip()
    if not s.startswith("<"):
        return False
    return _HTML_MARKUP_HINT.search(s) is not None


def _unwrap_html_fence(segment: str) -> str | None:
    """若 segment 为 ```html 类展示 HTML，返回 inner；否则 None。"""
    parsed = _extract_fenced_inner(segment)
    if parsed is None:
        return None
    lang, inner = parsed
    if lang not in _HTML_FENCE_LANGS:
        return None
    if not _is_html_markup_block(inner):
        return None
    return inner


def _iter_translatable_runs(text: str):
    """按保留 token 切分；(片段, 是否可翻译)。"""
    last_end = 0
    for match in _PRESERVE_TOKEN.finditer(text):
        if match.start() > last_end:
            yield text[last_end : match.start()], True
        yield match.group(0), False
        last_end = match.end()
    if last_end < len(text):
        yield text[last_end:], True


def split_markdown_segments(content: str) -> list[tuple[str, bool]]:
    """按 fenced code block 切分；返回 (segment, is_code) 列表。"""
    if not content:
        return []
    parts = _FENCE_PATTERN.split(content)
    segments: list[tuple[str, bool]] = []
    for part in parts:
        if not part:
            continue
        is_code = part.startswith("```")
        segments.append((part, is_code))
    if not segments and content:
        segments.append((content, False))
    return segments


def list_markdown_display_blocks(content: str) -> list[str]:
    """将 Markdown 切分为适合逐块翻译/渲染的段落（代码块整段保留）。"""
    if not content.strip():
        return []
    blocks: list[str] = []
    for segment, is_code in split_markdown_segments(content):
        if is_code:
            html_inner = _unwrap_html_fence(segment)
            blocks.append(html_inner if html_inner is not None else segment)
            continue
        for part in re.split(r"\n\n+", segment):
            if part.strip():
                blocks.append(part)
    return blocks


def join_markdown_display_blocks(blocks: list[str]) -> str:
    return "\n\n".join(blocks)


def block_needs_translation(block: str) -> bool:
    """代码围栏块无需送入 MT；展示 HTML 与普通段落需要。"""
    stripped = block.strip()
    if not stripped:
        return False
    if stripped.startswith("```") and _unwrap_html_fence(block) is None:
        return False
    return True


def translate_markdown_block(
    provider: TranslationProvider,
    block: str,
    source_lang: str,
    target_lang: str,
) -> str:
    """翻译单个 Markdown 块，规则与 translate_markdown 一致。"""
    return translate_markdown_blocks(provider, [block], source_lang, target_lang)[0]


def translate_markdown_blocks(
    provider: TranslationProvider,
    blocks: list[str],
    source_lang: str,
    target_lang: str,
) -> list[str]:
    """翻译多个 Markdown 块：跨块合并可译片段后批量送入 Provider。"""
    plans = [_plan_block_translation(block) for block in blocks]
    pending = [text for plan in plans for text, needs_mt in plan if needs_mt]
    translated = translate_many(provider, pending, source_lang, target_lang) if pending else []
    cursor = 0
    out: list[str] = []
    for plan in plans:
        pieces: list[str] = []
        for text, needs_mt in plan:
            if needs_mt:
                pieces.append(translated[cursor])
                cursor += 1
            else:
                pieces.append(text)
        out.append("".join(pieces))
    return out


def _split_long_text(text: str, max_chars: int = _MAX_CHUNK_CHARS) -> list[str]:
    if len(text) <= max_chars:
        return [text] if text else []
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break
        window = remaining[:max_chars]
        split_at = window.rfind("\n\n")
        if split_at < max_chars // 2:
            split_at = max_chars
        chunk = remaining[:split_at]
        chunks.append(chunk)
        remaining = remaining[split_at:]
    return chunks


def _should_skip_mt_fragment(text: str) -> bool:
    """过短或仅含 Markdown 标点的前缀/后缀不送入 MT（Google 对 `- ` 等会返回空）。"""
    stripped = text.strip()
    if not stripped:
        return True
    if re.fullmatch(r"[-*+>#_\s]+", stripped):
        return True
    return len(stripped) <= 1


def _plan_plain_run(text: str) -> list[tuple[str, bool]]:
    if not text.strip() or _should_skip_mt_fragment(text):
        return [(text, False)]
    planned: list[tuple[str, bool]] = []
    for chunk in _split_long_text(text):
        needs_mt = bool(chunk.strip()) and not _should_skip_mt_fragment(chunk)
        planned.append((chunk, needs_mt))
    return planned


def _plan_text_chunks(text: str) -> list[tuple[str, bool]]:
    if not text.strip():
        return [(text, False)]
    planned: list[tuple[str, bool]] = []
    for piece, translatable in _iter_translatable_runs(text):
        if translatable:
            planned.extend(_plan_plain_run(piece))
        else:
            planned.append((piece, False))
    return planned


def md_block_cache_source(block: str) -> str:
    """Markdown 缓存键加入格式版本，避免沿用已被译坏的旧译文。"""
    return f"{_MD_BLOCK_CACHE_PREFIX}{block}"


def _split_markdown_line(line: str) -> tuple[str, str]:
    """拆出行首 Markdown 结构记号与可译正文。"""
    prefix = ""
    rest = line
    match = _LINE_PREFIX.match(rest)
    if match:
        prefix = match.group(0)
        rest = rest[match.end() :]
        nested = _LINE_PREFIX.match(rest)
        if nested and rest.lstrip().startswith("#"):
            prefix += nested.group(0)
            rest = rest[nested.end() :]
    task = _TASK_PREFIX.match(rest)
    if task:
        prefix += task.group(0)
        rest = rest[task.end() :]
    return prefix, rest


def _plan_markdown_lines(text: str) -> list[tuple[str, bool]]:
    planned: list[tuple[str, bool]] = []
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if index:
            planned.append(("\n", False))
        prefix, rest = _split_markdown_line(line)
        if prefix:
            planned.append((prefix, False))
        if not rest:
            continue
        if _ALERT_MARK.match(rest.strip()):
            planned.append((rest, False))
            continue
        planned.extend(_plan_text_chunks(rest))
    return planned


def _plan_block_translation(block: str) -> list[tuple[str, bool]]:
    if not block.strip() or not block_needs_translation(block):
        return [(block, False)]
    if block.strip().startswith("```"):
        html_inner = _unwrap_html_fence(block)
        if html_inner is not None:
            return _plan_markdown_lines(html_inner)
        return [(block, False)]
    return _plan_markdown_lines(block)


def translate_markdown(
    provider: TranslationProvider,
    content: str,
    source_lang: str,
    target_lang: str,
) -> str:
    """翻译 Markdown：代码块原样保留，HTML/行内 code 不送入 MT，仅翻译可见文本。"""
    if not content.strip():
        raise TranslationError("没有可翻译的内容。")
    segments = split_markdown_segments(content)
    if not segments:
        raise TranslationError("没有可翻译的内容。")
    blocks: list[str] = []
    for segment, is_code in segments:
        if is_code:
            html_inner = _unwrap_html_fence(segment)
            blocks.append(html_inner if html_inner is not None else segment)
        else:
            blocks.append(segment)
    return "".join(translate_markdown_blocks(provider, blocks, source_lang, target_lang))


def translate_plain_text(
    provider: TranslationProvider,
    text: str,
    source_lang: str,
    target_lang: str,
) -> str:
    if not text or not text.strip():
        raise TranslationError("简介为空，无法翻译。")
    return translate_markdown_blocks(provider, [text], source_lang, target_lang)[0]
