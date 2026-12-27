"""Code Card Beautifier — standalone SVG & self-contained HTML share cards (pure stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-code-card-beautify"

THEMES: dict[str, dict[str, str]] = {
    "midnight": {
        "backdrop": "#1e293b",
        "window": "#0f172a",
        "fg": "#e2e8f0",
        "muted": "#64748b",
        "keyword": "#c084fc",
        "string": "#86efac",
        "comment": "#64748b",
        "number": "#fbbf24",
        "title": "#94a3b8",
        "border": "#334155",
    },
    "dracula": {
        "backdrop": "#44475a",
        "window": "#282a36",
        "fg": "#f8f8f2",
        "muted": "#6272a4",
        "keyword": "#ff79c6",
        "string": "#f1fa8c",
        "comment": "#6272a4",
        "number": "#bd93f9",
        "title": "#bd93f9",
        "border": "#44475a",
    },
    "ocean": {
        "backdrop": "#0ea5e9",
        "window": "#0b1929",
        "fg": "#e0f2fe",
        "muted": "#5c7d99",
        "keyword": "#38bdf8",
        "string": "#6ee7b7",
        "comment": "#5c7d99",
        "number": "#fcd34d",
        "title": "#7dd3fc",
        "border": "#1e3a5f",
    },
    "paper": {
        "backdrop": "#e2e8f0",
        "window": "#ffffff",
        "fg": "#0f172a",
        "muted": "#94a3b8",
        "keyword": "#7c3aed",
        "string": "#15803d",
        "comment": "#64748b",
        "number": "#b45309",
        "title": "#475569",
        "border": "#cbd5e1",
    },
    "sand": {
        "backdrop": "#e7d8c9",
        "window": "#fdf6e3",
        "fg": "#3b3a30",
        "muted": "#93a1a1",
        "keyword": "#cb4b16",
        "string": "#2aa198",
        "comment": "#93a1a1",
        "number": "#6c71c4",
        "title": "#657b83",
        "border": "#dfd3b8",
    },
}

PADDING_PRESETS: dict[str, int] = {"compact": 20, "cozy": 36, "spacious": 52}
CHROME_STYLES = ("macos", "minimal")

_KEYWORDS: dict[str, set[str]] = {
    "python": {"def", "class", "return", "import", "from", "as", "if", "elif", "else", "for", "while", "in", "not", "and", "or", "with", "try", "except", "finally", "raise", "yield", "lambda", "async", "await", "pass", "True", "False", "None"},
    "javascript": {"function", "const", "let", "var", "return", "if", "else", "for", "while", "class", "new", "async", "await", "import", "export", "from", "try", "catch", "throw", "true", "false", "null", "undefined"},
    "typescript": {"function", "const", "let", "var", "return", "if", "else", "for", "while", "class", "interface", "type", "new", "async", "await", "import", "export", "from", "try", "catch", "true", "false", "null"},
    "go": {"func", "package", "import", "return", "if", "else", "for", "range", "struct", "interface", "type", "var", "const", "go", "defer", "select", "chan", "true", "false", "nil"},
    "rust": {"fn", "let", "mut", "pub", "struct", "enum", "impl", "trait", "use", "mod", "return", "if", "else", "match", "for", "while", "in", "async", "await", "true", "false", "Some", "None", "Ok", "Err"},
    "json": {"true", "false", "null"},
    "bash": {"if", "then", "else", "fi", "for", "do", "done", "case", "esac", "function", "export", "local", "echo", "exit", "return"},
}

_TOKEN_RE = re.compile(
    r"(?P<comment>#[^\n]*|//[^\n]*)"
    r"|(?P<string>\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`[^`]*`)"
    r"|(?P<number>\b\d+(?:\.\d+)?\b)"
    r"|(?P<word>\b[A-Za-z_][A-Za-z0-9_]*\b)"
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_svg_card",
        "description": "Render a standalone SVG code-snippet share card with window chrome, line numbers, syntax coloring, and theme/padding presets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "language": {"type": "string", "default": "python"},
                "title": {"type": "string", "default": "snippet.py"},
                "theme": {"type": "string", "enum": list(THEMES.keys()), "default": "midnight"},
                "chrome": {"type": "string", "enum": list(CHROME_STYLES), "default": "macos"},
                "padding": {"type": "string", "enum": list(PADDING_PRESETS.keys()), "default": "cozy"},
                "show_line_numbers": {"type": "boolean", "default": True},
            },
            "required": ["code"],
        },
    },
    {
        "name": "render_html_card",
        "description": "Render a 100% self-contained HTML code share card with inline CSS and syntax-colored markup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "language": {"type": "string", "default": "python"},
                "title": {"type": "string", "default": "snippet.py"},
                "theme": {"type": "string", "enum": list(THEMES.keys()), "default": "midnight"},
                "chrome": {"type": "string", "enum": list(CHROME_STYLES), "default": "macos"},
                "padding": {"type": "string", "enum": list(PADDING_PRESETS.keys()), "default": "cozy"},
                "show_line_numbers": {"type": "boolean", "default": True},
            },
            "required": ["code"],
        },
    },
    {
        "name": "list_presets",
        "description": "List available themes, chrome styles, padding presets, and supported languages.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _tokenize_line(line: str, language: str) -> list[tuple[str, str]]:
    kw = _KEYWORDS.get(language.lower(), set())
    tokens: list[tuple[str, str]] = []
    pos = 0
    for m in _TOKEN_RE.finditer(line):
        if m.start() > pos:
            tokens.append(("fg", line[pos:m.start()]))
        if m.group("comment") is not None:
            # Avoid treating Python/Bash hash comments inside JS/Go/Rust unless # is hash-lang
            if m.group("comment").startswith("#") and language.lower() in {"javascript", "typescript", "go", "rust", "json"}:
                tokens.append(("fg", m.group("comment")))
            else:
                tokens.append(("comment", m.group("comment")))
        elif m.group("string") is not None:
            tokens.append(("string", m.group("string")))
        elif m.group("number") is not None:
            tokens.append(("number", m.group("number")))
        elif m.group("word") is not None:
            word = m.group("word")
            tokens.append(("keyword" if word in kw else "fg", word))
        pos = m.end()
    if pos < len(line):
        tokens.append(("fg", line[pos:]))
    return tokens


def _validate_card_args(args: dict[str, Any]) -> tuple[str, str, str, str, str, str, bool]:
    code = args.get("code")
    if not isinstance(code, str) or not code.strip():
        raise ValueError("code must be a non-empty string")
    language = str(args.get("language", "python") or "python").lower()
    title = str(args.get("title", "") or "")
    theme = str(args.get("theme", "midnight") or "midnight")
    if theme not in THEMES:
        raise ValueError(f"theme must be one of {sorted(THEMES.keys())}")
    chrome = str(args.get("chrome", "macos") or "macos")
    if chrome not in CHROME_STYLES:
        raise ValueError(f"chrome must be one of {list(CHROME_STYLES)}")
    padding = str(args.get("padding", "cozy") or "cozy")
    if padding not in PADDING_PRESETS:
        raise ValueError(f"padding must be one of {sorted(PADDING_PRESETS.keys())}")
    show_ln = bool(args.get("show_line_numbers", True))
    return code, language, title, theme, chrome, padding, show_ln


def _render_svg_card(args: dict[str, Any]) -> dict[str, Any]:
    code, language, title, theme_name, chrome, padding_name, show_ln = _validate_card_args(args)
    theme = THEMES[theme_name]
    pad = PADDING_PRESETS[padding_name]
    lines = code.splitlines()
    max_cols = max((len(line) for line in lines), default=20)
    gutter_w = (len(str(len(lines))) * 9 + 20) if show_ln else 0
    line_h = 22
    header_h = 40 if chrome == "macos" else (34 if title else 16)
    win_pad_x = 22
    win_pad_y = 18
    win_w = max(360, win_pad_x * 2 + gutter_w + int(max_cols * 8.4) + 20)
    win_h = header_h + win_pad_y * 2 + len(lines) * line_h
    total_w = win_w + pad * 2
    total_h = win_h + pad * 2

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="{total_h}" viewBox="0 0 {total_w} {total_h}">',
        f'<rect width="{total_w}" height="{total_h}" rx="16" fill="{theme["backdrop"]}"/>',
        f'<rect x="{pad}" y="{pad}" width="{win_w}" height="{win_h}" rx="12" fill="{theme["window"]}" stroke="{theme["border"]}" stroke-width="1"/>',
    ]

    if chrome == "macos":
        cy = pad + 20
        parts.append(f'<circle cx="{pad + 20}" cy="{cy}" r="6" fill="#ff5f56"/>')
        parts.append(f'<circle cx="{pad + 40}" cy="{cy}" r="6" fill="#ffbd2e"/>')
        parts.append(f'<circle cx="{pad + 60}" cy="{cy}" r="6" fill="#27c93f"/>')
    if title:
        tx = pad + win_w // 2
        ty = pad + 24
        parts.append(
            f'<text x="{tx}" y="{ty}" text-anchor="middle" font-family="ui-monospace, monospace" '
            f'font-size="12" fill="{theme["title"]}">{html.escape(title)}</text>'
        )

    for idx, line in enumerate(lines, start=1):
        y = pad + header_h + win_pad_y + idx * line_h - 6
        if show_ln:
            parts.append(
                f'<text x="{pad + win_pad_x + gutter_w - 16}" y="{y}" text-anchor="end" '
                f'font-family="ui-monospace, monospace" font-size="13" fill="{theme["muted"]}">{idx}</text>'
            )
        tspans = "".join(
            f'<tspan fill="{theme[kind]}">{html.escape(txt)}</tspan>'
            for kind, txt in _tokenize_line(line, language)
        )
        parts.append(
            f'<text x="{pad + win_pad_x + gutter_w}" y="{y}" xml:space="preserve" '
            f'font-family="ui-monospace, monospace" font-size="14">{tspans}</text>'
        )
    parts.append("</svg>")
    return {
        "width": total_w,
        "height": total_h,
        "theme": theme_name,
        "chrome": chrome,
        "lines": len(lines),
        "svg": "\n".join(parts),
    }


def _render_html_card(args: dict[str, Any]) -> dict[str, Any]:
    code, language, title, theme_name, chrome, padding_name, show_ln = _validate_card_args(args)
    theme = THEMES[theme_name]
    pad = PADDING_PRESETS[padding_name]
    lines = code.splitlines()

    rows: list[str] = []
    for idx, line in enumerate(lines, start=1):
        ln_html = f'<span class="ln">{idx}</span>' if show_ln else ""
        tok_html = "".join(
            f'<span class="t-{kind}">{html.escape(txt)}</span>'
            for kind, txt in _tokenize_line(line, language)
        )
        rows.append(f'<div class="line">{ln_html}<span class="src">{tok_html or " "}</span></div>')

    dots = (
        '<div class="dots"><i class="r"></i><i class="y"></i><i class="g"></i></div>'
        if chrome == "macos"
        else ""
    )
    title_html = f'<div class="title">{html.escape(title)}</div>' if title else ""
    header_html = f'<div class="hdr">{dots}{title_html}</div>' if (dots or title_html) else ""

    doc = (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title or "Code Card")}</title>'
        "<style>"
        f"body{{margin:0;padding:24px;background:{theme['backdrop']};font-family:ui-monospace,monospace;}}"
        f".frame{{display:inline-block;padding:{pad}px;border-radius:16px;background:{theme['backdrop']};}}"
        f".win{{background:{theme['window']};border:1px solid {theme['border']};border-radius:12px;overflow:hidden;min-width:340px;}}"
        ".hdr{display:flex;align-items:center;gap:12px;padding:12px 16px;position:relative;}"
        ".dots{display:flex;gap:7px;}.dots i{display:inline-block;width:11px;height:11px;border-radius:50%;}"
        ".dots .r{background:#ff5f56;}.dots .y{background:#ffbd2e;}.dots .g{background:#27c93f;}"
        f".title{{color:{theme['title']};font-size:12px;margin:0 auto;}}"
        ".code{padding:12px 20px 18px;font-size:14px;line-height:1.55;}"
        ".line{display:flex;white-space:pre;}"
        f".ln{{min-width:2.2em;text-align:right;margin-right:16px;color:{theme['muted']};user-select:none;}}"
        f".t-fg{{color:{theme['fg']};}}.t-keyword{{color:{theme['keyword']};font-weight:600;}}"
        f".t-string{{color:{theme['string']};}}.t-comment{{color:{theme['comment']};font-style:italic;}}"
        f".t-number{{color:{theme['number']};}}"
        "</style></head><body>"
        f'<div class="frame"><div class="win">{header_html}'
        f'<div class="code" data-language="{html.escape(language)}">{"".join(rows)}</div>'
        "</div></div></body></html>"
    )
    return {
        "theme": theme_name,
        "chrome": chrome,
        "padding": padding_name,
        "lines": len(lines),
        "html": doc,
    }


def _list_presets(_args: dict[str, Any]) -> dict[str, Any]:
    return {
        "themes": sorted(THEMES.keys()),
        "chrome_styles": list(CHROME_STYLES),
        "padding_presets": PADDING_PRESETS,
        "languages": sorted(_KEYWORDS.keys()),
    }


_HANDLERS = {
    "render_svg_card": _render_svg_card,
    "render_html_card": _render_html_card,
    "list_presets": _list_presets,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        return {"ok": True, "result": handler(arguments)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Code Card Beautifier MCP plugin")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    res = handle_tool(ns.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
