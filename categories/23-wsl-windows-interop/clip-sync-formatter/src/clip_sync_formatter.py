#!/usr/bin/env python3
"""Clip Sync Formatter: pure-Python text payload normalizer and transformer."""

from __future__ import annotations

import argparse
import csv
from html.parser import HTMLParser
import io
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-clip-sync-formatter"
DEFAULT_MAX_BYTES = 262_144

_SMART_MAP = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
        "\u00a0": " ",
        "\u200b": "",
    }
)

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("bearer_token", re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{12,}", re.IGNORECASE)),
    ("prefixed_key", re.compile(r"\b(?:" + "sk" + r"|" + "gh" + r"[pousr]" + r")[-_][A-Za-z0-9_\-]{16,}\b")),
    ("kv_secret", re.compile(r"((?:api_?key|access_?token|secret|password)\s*[:=]\s*['\"]?)([^\s'\",;]{6,})", re.IGNORECASE)),
    ("pem_block", re.compile(r"-----BEGIN [A-Z0-9 ]*KEY-----[\s\S]*?-----END [A-Z0-9 ]*KEY-----")),
)

_ALLOWED_EOL = frozenset({"lf", "crlf", "cr", "preserve"})
_ALLOWED_TRANSFORMS = frozenset({
    "tsv_to_markdown",
    "csv_to_markdown",
    "html_to_text",
    "markdown_to_plain",
    "json_pretty",
    "lines_to_bullet",
    "lines_to_numbered",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_text",
        "description": "Normalize clipboard text payload: line endings, BOM, smart quotes, whitespace, secret masking, and size cap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "eol": {"type": "string", "enum": sorted(_ALLOWED_EOL), "default": "lf"},
                "strip_bom": {"type": "boolean", "default": True},
                "fold_smart_chars": {"type": "boolean", "default": True},
                "trim_trailing_whitespace": {"type": "boolean", "default": True},
                "collapse_blank_lines": {"type": "boolean", "default": False},
                "tabs_to_spaces": {"type": "integer", "minimum": 0, "maximum": 16, "default": 0},
                "ensure_final_newline": {"type": "boolean", "default": False},
                "mask_secrets": {"type": "boolean", "default": False},
                "max_bytes": {"type": "integer", "minimum": 1, "maximum": 2_097_152, "default": DEFAULT_MAX_BYTES},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "transform_format",
        "description": "Convert clipboard text between TSV/CSV Markdown tables, HTML/Markdown plain text, pretty JSON, and lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "mode": {"type": "string", "enum": sorted(_ALLOWED_TRANSFORMS)},
                "max_bytes": {"type": "integer", "minimum": 1, "maximum": 2_097_152, "default": DEFAULT_MAX_BYTES},
            },
            "required": ["text", "mode"],
            "additionalProperties": False,
        },
    },
    {
        "name": "inspect_clipboard_text",
        "description": "Inspect text payload metadata (BOM, EOLs, smart chars, trailing spaces, secret pattern counts) without modifying it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "max_bytes": {"type": "integer", "minimum": 1, "maximum": 2_097_152, "default": DEFAULT_MAX_BYTES},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
]


class _HTMLTextExtractor(HTMLParser):
    _BLOCK_TAGS = frozenset({"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"})
    _SKIP_TAGS = frozenset({"script", "style"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
        elif t in self._BLOCK_TAGS and self._skip_depth == 0:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t in self._BLOCK_TAGS and self._skip_depth == 0:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(data)

    def get_text(self) -> str:
        raw = "".join(self._chunks)
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        compact = "\n".join(lines)
        return re.sub(r"\n{3,}", "\n\n", compact).strip()


def _check_size(text: str, max_bytes: int) -> int:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not isinstance(max_bytes, int) or max_bytes < 1:
        raise ValueError("max_bytes must be a positive integer")
    size = len(text.encode("utf-8"))
    if size > max_bytes:
        raise ValueError(f"Input payload size {size} bytes exceeds max_bytes={max_bytes}")
    return size


def _count_eols(text: str) -> dict[str, int]:
    crlf = text.count("\r\n")
    stripped = text.replace("\r\n", "")
    lf = stripped.count("\n")
    cr = stripped.count("\r")
    return {"crlf": crlf, "lf": lf, "cr": cr}


def _apply_secret_mask(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}
    output = text
    for name, pattern in _SECRET_PATTERNS:
        if name == "bearer_token":
            output, n = pattern.subn(r"\1[REDACTED]", output)
        elif name == "kv_secret":
            output, n = pattern.subn(r"\1[REDACTED]", output)
        else:
            output, n = pattern.subn("[REDACTED]", output)
        if n:
            counts[name] = n
    return output, counts


def _rows_to_markdown_table(rows: list[list[str]]) -> str:
    clean_rows = [r for r in rows if any(cell.strip() for cell in r)]
    if not clean_rows:
        return ""
    width = max(len(r) for r in clean_rows)
    padded = [[c.strip().replace("|", "\\|") for c in r] + [""] * (width - len(r)) for r in clean_rows]
    header = "| " + " | ".join(padded[0]) + " |"
    sep = "| " + " | ".join(["---"] * width) + " |"
    body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
    return "\n".join([header, sep, *body])


def _markdown_to_plain(text: str) -> str:
    out = re.sub(r"```[\w+-]*\n?", "", text)
    out = re.sub(r"`([^`]+)`", r"\1", out)
    out = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", out)
    out = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", out)
    out = re.sub(r"^\s{0,3}#{1,6}\s+", "", out, flags=re.MULTILINE)
    out = re.sub(r"(\*\*|__)(.*?)\1", r"\2", out)
    out = re.sub(r"(\*|_)(.*?)\1", r"\2", out)
    out = re.sub(r"^\s{0,3}>\s?", "", out, flags=re.MULTILINE)
    return out.strip()


def normalize_text(
    text: str,
    eol: str = "lf",
    strip_bom: bool = True,
    fold_smart_chars: bool = True,
    trim_trailing_whitespace: bool = True,
    collapse_blank_lines: bool = False,
    tabs_to_spaces: int = 0,
    ensure_final_newline: bool = False,
    mask_secrets: bool = False,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> dict[str, Any]:
    """Normalize a clipboard text payload according to requested options."""
    if eol not in _ALLOWED_EOL:
        raise ValueError(f"Unsupported eol mode: {eol!r}")
    if not (0 <= tabs_to_spaces <= 16):
        raise ValueError("tabs_to_spaces must be between 0 and 16")

    orig_bytes = _check_size(text, max_bytes)
    applied: list[str] = []
    out = text

    if strip_bom and out.startswith("\ufeff"):
        out = out.lstrip("\ufeff")
        applied.append("strip_bom")

    if fold_smart_chars:
        translated = out.translate(_SMART_MAP)
        if translated != out:
            out = translated
            applied.append("fold_smart_chars")

    if tabs_to_spaces > 0 and "\t" in out:
        out = out.replace("\t", " " * tabs_to_spaces)
        applied.append(f"tabs_to_{tabs_to_spaces}_spaces")

    if eol != "preserve":
        unified = out.replace("\r\n", "\n").replace("\r", "\n")
    else:
        unified = out

    if trim_trailing_whitespace:
        if eol == "preserve":
            lines = re.split(r"(\r\n|\n|\r)", unified)
            trimmed = "".join(part.rstrip(" \t") if idx % 2 == 0 else part for idx, part in enumerate(lines))
        else:
            trimmed = "\n".join(line.rstrip(" \t") for line in unified.split("\n"))
        if trimmed != unified:
            unified = trimmed
            applied.append("trim_trailing_whitespace")

    if collapse_blank_lines:
        collapsed = re.sub(r"\n{3,}", "\n\n", unified)
        if collapsed != unified:
            unified = collapsed
            applied.append("collapse_blank_lines")

    if ensure_final_newline and unified and not unified.endswith(("\n", "\r")):
        unified += "\n"
        applied.append("ensure_final_newline")

    redactions: dict[str, int] = {}
    if mask_secrets:
        unified, redactions = _apply_secret_mask(unified)
        if redactions:
            applied.append("mask_secrets")

    if eol == "crlf":
        final = unified.replace("\n", "\r\n")
        if final != out:
            applied.append("eol_crlf")
    elif eol == "cr":
        final = unified.replace("\n", "\r")
        if final != out:
            applied.append("eol_cr")
    elif eol == "lf":
        final = unified
        if out.replace("\r\n", "\n").replace("\r", "\n") != out:
            applied.append("eol_lf")
    else:
        final = unified

    return {
        "text": final,
        "original_bytes": orig_bytes,
        "output_bytes": len(final.encode("utf-8")),
        "line_count": len(final.splitlines()) if final else 0,
        "applied_transforms": applied,
        "redactions": redactions,
    }


def transform_format(text: str, mode: str, max_bytes: int = DEFAULT_MAX_BYTES) -> dict[str, Any]:
    """Transform clipboard text between common structured and markup formats."""
    if mode not in _ALLOWED_TRANSFORMS:
        raise ValueError(f"Unsupported transform mode: {mode!r}")
    _check_size(text, max_bytes)

    if mode == "tsv_to_markdown":
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter="\t"))
        output = _rows_to_markdown_table(rows)
    elif mode == "csv_to_markdown":
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
        output = _rows_to_markdown_table(rows)
    elif mode == "html_to_text":
        parser = _HTMLTextExtractor()
        parser.feed(text)
        parser.close()
        output = parser.get_text()
    elif mode == "markdown_to_plain":
        output = _markdown_to_plain(text)
    elif mode == "json_pretty":
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON input: {exc}") from exc
        output = json.dumps(obj, ensure_ascii=False, indent=2)
    elif mode == "lines_to_bullet":
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        output = "\n".join(f"- {ln}" for ln in lines)
    else:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        output = "\n".join(f"{idx}. {ln}" for idx, ln in enumerate(lines, start=1))

    return {
        "mode": mode,
        "text": output,
        "output_bytes": len(output.encode("utf-8")),
    }


def inspect_clipboard_text(text: str, max_bytes: int = DEFAULT_MAX_BYTES) -> dict[str, Any]:
    """Inspect a text payload without returning modified text or raw secrets."""
    byte_len = _check_size(text, max_bytes)
    eol_counts = _count_eols(text)
    nonzero_styles = [k for k, v in eol_counts.items() if v > 0]
    if not nonzero_styles:
        style = "none"
    elif len(nonzero_styles) > 1:
        style = "mixed"
    else:
        style = nonzero_styles[0]

    smart_chars = sum(1 for ch in text if ord(ch) in _SMART_MAP)
    trailing_ws_lines = sum(1 for ln in text.splitlines() if ln.rstrip(" \t") != ln)
    _, secret_counts = _apply_secret_mask(text)

    return {
        "bytes": byte_len,
        "chars": len(text),
        "lines": len(text.splitlines()) if text else 0,
        "has_bom": text.startswith("\ufeff"),
        "eol_style": style,
        "eol_counts": eol_counts,
        "smart_char_count": smart_chars,
        "trailing_whitespace_lines": trailing_ws_lines,
        "secret_match_counts": secret_counts,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP-compatible tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "normalize_text":
            result = normalize_text(
                text=args["text"],
                eol=args.get("eol", "lf"),
                strip_bom=bool(args.get("strip_bom", True)),
                fold_smart_chars=bool(args.get("fold_smart_chars", True)),
                trim_trailing_whitespace=bool(args.get("trim_trailing_whitespace", True)),
                collapse_blank_lines=bool(args.get("collapse_blank_lines", False)),
                tabs_to_spaces=int(args.get("tabs_to_spaces", 0)),
                ensure_final_newline=bool(args.get("ensure_final_newline", False)),
                mask_secrets=bool(args.get("mask_secrets", False)),
                max_bytes=int(args.get("max_bytes", DEFAULT_MAX_BYTES)),
            )
            return {"ok": True, "result": result}

        if tool_name == "transform_format":
            result = transform_format(
                text=args["text"],
                mode=args["mode"],
                max_bytes=int(args.get("max_bytes", DEFAULT_MAX_BYTES)),
            )
            return {"ok": True, "result": result}

        if tool_name == "inspect_clipboard_text":
            result = inspect_clipboard_text(
                text=args["text"],
                max_bytes=int(args.get("max_bytes", DEFAULT_MAX_BYTES)),
            )
            return {"ok": True, "result": result}

        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clip Sync Formatter CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
