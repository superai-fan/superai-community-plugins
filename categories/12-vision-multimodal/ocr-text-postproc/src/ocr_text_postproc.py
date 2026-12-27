"""Pure-Python 3.12 stdlib OCR output post-processor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ocr-text-postproc"

_CJK_RANGE = r"\u4e00-\u9fff\u3400-\u4dbf"
_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z])-\s*\r?\n\s*([a-z])")
_CJK_LATIN_RE = re.compile(rf"([{_CJK_RANGE}])([A-Za-z0-9])")
_LATIN_CJK_RE = re.compile(rf"([A-Za-z0-9])([{_CJK_RANGE}])")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_KV_RE = re.compile(r"^\s*([^:=\t|]{1,36}?)\s*[:：]\s*(.+?)\s*$")
_NUM_CONFUSION_RE = re.compile(r"(?<![A-Za-z0-9])(?=[0-9OlI|]*\d)[0-9OlI|]{2,}(?![A-Za-z0-9])")
_WORD_GLYPH_MAP = (
    (re.compile(r"\b([a-zA-Z]+)0([a-zA-Z]+)\b"), r"\1o\2"),
    (re.compile(r"\brn([aeiou])"), r"m\1"),
    (re.compile(r"\bvv([aeiou])"), r"w\1"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "clean_ocr_text",
        "description": "Clean OCR text by fixing hyphenated line breaks, CJK/Latin spacing, and common glyph confusions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Raw OCR text."},
                "cjk_latin_space": {"type": "boolean", "description": "Insert single space between CJK and Latin/digit tokens (default true)."},
                "fix_glyphs": {"type": "boolean", "description": "Apply conservative glyph confusion repair (default true)."},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "sort_reading_order",
        "description": "Sort OCR blocks containing text and bbox [x, y, w, h] into human reading order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blocks": {
                    "type": "array",
                    "description": "List of objects with 'text' and 'bbox' [x, y, w, h].",
                    "items": {"type": "object"},
                },
                "row_tolerance": {"type": "number", "description": "Vertical pixel tolerance to group same row (default 12)."},
                "columns": {"type": "integer", "description": "Number of layout columns: 1 or 2 (default 1)."},
            },
            "required": ["blocks"],
            "additionalProperties": False,
        },
    },
    {
        "name": "extract_kv_and_tables",
        "description": "Extract structured key-value pairs and table rows from OCR text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Cleaned or raw OCR text."},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
]


def _fix_numeric_token(match: re.Match[str]) -> str:
    token = match.group(0)
    if re.search(r"[a-z]{2,}", token):
        return token
    table = str.maketrans({"O": "0", "I": "1", "l": "1", "|": "1"})
    return token.translate(table)


def clean_ocr_text(
    text: str,
    *,
    cjk_latin_space: bool = True,
    fix_glyphs: bool = True,
) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    changes: dict[str, int] = {"hyphen_joins": 0, "glyph_fixes": 0, "spacing_fixes": 0}
    out = text.replace("\r\n", "\n").replace("\r", "\n")

    out, n_hyph = _HYPHEN_BREAK_RE.subn(r"\1\2", out)
    changes["hyphen_joins"] += n_hyph

    # Normalize fullwidth spaces and trailing spaces per line
    lines = []
    for raw_line in out.split("\n"):
        line = raw_line.replace("\u3000", " ").strip()
        line, n_sp = _MULTI_SPACE_RE.subn(" ", line)
        changes["spacing_fixes"] += n_sp
        lines.append(line)
    out = "\n".join(lines)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()

    if fix_glyphs:
        def _num_sub(m: re.Match[str]) -> str:
            rep = _fix_numeric_token(m)
            if rep != m.group(0):
                changes["glyph_fixes"] += 1
            return rep

        out = _NUM_CONFUSION_RE.sub(_num_sub, out)
        for pat, repl in _WORD_GLYPH_MAP:
            out, n_g = pat.subn(repl, out)
            changes["glyph_fixes"] += n_g

    if cjk_latin_space:
        out, n1 = _CJK_LATIN_RE.subn(r"\1 \2", out)
        out, n2 = _LATIN_CJK_RE.subn(r"\1 \2", out)
        changes["spacing_fixes"] += n1 + n2

    return {
        "text": out,
        "changes": changes,
        "char_count": len(out),
        "line_count": len(out.splitlines()) if out else 0,
    }


def sort_reading_order(
    blocks: list[dict[str, Any]],
    *,
    row_tolerance: float = 12.0,
    columns: int = 1,
) -> dict[str, Any]:
    if not isinstance(blocks, list):
        raise ValueError("blocks must be a list")
    if columns not in (1, 2):
        raise ValueError("columns must be 1 or 2")
    if row_tolerance < 0:
        raise ValueError("row_tolerance must be non-negative")

    normalized: list[dict[str, Any]] = []
    for idx, blk in enumerate(blocks):
        if not isinstance(blk, dict) or "bbox" not in blk or "text" not in blk:
            raise ValueError(f"Block {idx} must have 'text' and 'bbox'")
        bbox = blk["bbox"]
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            raise ValueError(f"Block {idx} bbox must be [x, y, w, h]")
        x, y, w, h = (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
        normalized.append({"index": idx, "text": str(blk["text"]), "bbox": [x, y, w, h]})

    if not normalized:
        return {"ordered_blocks": [], "joined_text": "", "columns": columns}

    def _sort_column(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_y = sorted(items, key=lambda b: (b["bbox"][1], b["bbox"][0]))
        rows: list[list[dict[str, Any]]] = []
        for item in by_y:
            if rows and abs(item["bbox"][1] - rows[-1][0]["bbox"][1]) <= row_tolerance:
                rows[-1].append(item)
            else:
                rows.append([item])
        ordered: list[dict[str, Any]] = []
        for row in rows:
            row.sort(key=lambda b: b["bbox"][0])
            ordered.extend(row)
        return ordered

    if columns == 2:
        max_x = max(b["bbox"][0] + b["bbox"][2] for b in normalized)
        mid_x = max_x / 2.0
        left = [b for b in normalized if b["bbox"][0] + b["bbox"][2] / 2.0 <= mid_x]
        right = [b for b in normalized if b["bbox"][0] + b["bbox"][2] / 2.0 > mid_x]
        ordered = _sort_column(left) + _sort_column(right)
    else:
        ordered = _sort_column(normalized)

    joined = "\n".join(b["text"].strip() for b in ordered if b["text"].strip())
    return {
        "ordered_blocks": ordered,
        "joined_text": joined,
        "columns": columns,
        "block_count": len(ordered),
    }


def _split_table_row(line: str) -> list[str] | None:
    if "|" in line:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and not all(re.fullmatch(r":?-+:?", c) for c in cells if c):
            return cells
        return None
    if "\t" in line:
        cells = [c.strip() for c in line.split("\t") if c.strip()]
        return cells if len(cells) >= 2 else None
    if re.search(r" {2,}", line.strip()):
        cells = [c.strip() for c in re.split(r" {2,}", line.strip()) if c.strip()]
        return cells if len(cells) >= 2 else None
    return None


def extract_kv_and_tables(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    kv_pairs: dict[str, str] = {}
    tables: list[dict[str, Any]] = []
    cur_rows: list[list[str]] = []

    def _flush_table() -> None:
        nonlocal cur_rows
        if len(cur_rows) >= 2:
            headers = cur_rows[0]
            body = cur_rows[1:]
            records = []
            for row in body:
                rec = {
                    (headers[i] if i < len(headers) else f"col_{i+1}"): cell
                    for i, cell in enumerate(row)
                }
                records.append(rec)
            tables.append({"headers": headers, "rows": body, "records": records})
        cur_rows = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            _flush_table()
            continue
        cells = _split_table_row(line)
        if cells is not None:
            cur_rows.append(cells)
            continue
        if "|" in line and re.fullmatch(r"[\s|:\-]+", line):
            continue
        _flush_table()
        m = _KV_RE.match(line)
        if m:
            kv_pairs[m.group(1).strip()] = m.group(2).strip()
    _flush_table()

    return {
        "kv_pairs": kv_pairs,
        "tables": tables,
        "kv_count": len(kv_pairs),
        "table_count": len(tables),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "clean_ocr_text":
            return {
                "ok": True,
                "result": clean_ocr_text(
                    args["text"],
                    cjk_latin_space=bool(args.get("cjk_latin_space", True)),
                    fix_glyphs=bool(args.get("fix_glyphs", True)),
                ),
            }
        if tool_name == "sort_reading_order":
            return {
                "ok": True,
                "result": sort_reading_order(
                    args["blocks"],
                    row_tolerance=float(args.get("row_tolerance", 12.0)),
                    columns=int(args.get("columns", 1)),
                ),
            }
        if tool_name == "extract_kv_and_tables":
            return {"ok": True, "result": extract_kv_and_tables(args["text"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI OCR Text Post-Processor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Either --list-tools or --tool is required")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    result = handle_tool(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
