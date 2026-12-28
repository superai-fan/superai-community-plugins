"""Side-by-Side Split Diff Viewer (pure Python 3.12 stdlib, zero external deps)."""

from __future__ import annotations

import argparse
import difflib
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-split-diff-viewer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_split_diff",
        "description": "Compute aligned side-by-side diff rows with intraline spans and optional context folding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
                "context_lines": {"type": "integer", "minimum": 0, "maximum": 50, "default": 3},
                "fold_context": {"type": "boolean", "default": True},
            },
            "required": ["old_text", "new_text"],
        },
    },
    {
        "name": "render_split_html",
        "description": "Render a 100% self-contained HTML side-by-side split-diff view with dark/light theme vars and intraline highlighting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
                "left_label": {"type": "string", "default": "Original"},
                "right_label": {"type": "string", "default": "Modified"},
                "context_lines": {"type": "integer", "minimum": 0, "maximum": 50, "default": 3},
                "fold_context": {"type": "boolean", "default": True},
                "theme": {"type": "string", "enum": ["dark", "light"], "default": "dark"},
            },
            "required": ["old_text", "new_text"],
        },
    },
    {
        "name": "diff_stats",
        "description": "Compute added, deleted, modified, unchanged line counts, hunk count, and similarity ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
            },
            "required": ["old_text", "new_text"],
        },
    },
]


def _intraline_spans(left: str, right: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute character-level changed ranges for a paired replace line."""
    sm = difflib.SequenceMatcher(a=left, b=right, autojunk=False)
    left_spans: list[dict[str, Any]] = []
    right_spans: list[dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if i1 < i2:
            left_spans.append({"start": i1, "end": i2, "kind": tag})
        if j1 < j2:
            right_spans.append({"start": j1, "end": j2, "kind": tag})
    return left_spans, right_spans


def _build_rows(
    old_text: str,
    new_text: str,
    context_lines: int = 3,
    fold_context: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not isinstance(old_text, str) or not isinstance(new_text, str):
        raise ValueError("old_text and new_text must be strings")
    if not (0 <= context_lines <= 50):
        raise ValueError("context_lines must be between 0 and 50")

    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    sm = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)

    raw_rows: list[dict[str, Any]] = []
    added = deleted = modified = unchanged = 0
    hunks = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                raw_rows.append({
                    "kind": "equal",
                    "left_line": i1 + offset + 1,
                    "right_line": j1 + offset + 1,
                    "left_text": old_lines[i1 + offset],
                    "right_text": new_lines[j1 + offset],
                    "left_spans": [],
                    "right_spans": [],
                })
                unchanged += 1
        elif tag == "insert":
            hunks += 1
            for offset in range(j2 - j1):
                raw_rows.append({
                    "kind": "insert",
                    "left_line": None,
                    "right_line": j1 + offset + 1,
                    "left_text": "",
                    "right_text": new_lines[j1 + offset],
                    "left_spans": [],
                    "right_spans": [],
                })
                added += 1
        elif tag == "delete":
            hunks += 1
            for offset in range(i2 - i1):
                raw_rows.append({
                    "kind": "delete",
                    "left_line": i1 + offset + 1,
                    "right_line": None,
                    "left_text": old_lines[i1 + offset],
                    "right_text": "",
                    "left_spans": [],
                    "right_spans": [],
                })
                deleted += 1
        elif tag == "replace":
            hunks += 1
            left_count = i2 - i1
            right_count = j2 - j1
            paired = min(left_count, right_count)
            for offset in range(paired):
                lt = old_lines[i1 + offset]
                rt = new_lines[j1 + offset]
                ls, rs = _intraline_spans(lt, rt)
                raw_rows.append({
                    "kind": "replace",
                    "left_line": i1 + offset + 1,
                    "right_line": j1 + offset + 1,
                    "left_text": lt,
                    "right_text": rt,
                    "left_spans": ls,
                    "right_spans": rs,
                })
                modified += 1
            for offset in range(paired, left_count):
                raw_rows.append({
                    "kind": "delete",
                    "left_line": i1 + offset + 1,
                    "right_line": None,
                    "left_text": old_lines[i1 + offset],
                    "right_text": "",
                    "left_spans": [],
                    "right_spans": [],
                })
                deleted += 1
            for offset in range(paired, right_count):
                raw_rows.append({
                    "kind": "insert",
                    "left_line": None,
                    "right_line": j1 + offset + 1,
                    "left_text": "",
                    "right_text": new_lines[j1 + offset],
                    "left_spans": [],
                    "right_spans": [],
                })
                added += 1

    folded_lines = 0
    if fold_context and raw_rows:
        changed_indices = [idx for idx, row in enumerate(raw_rows) if row["kind"] != "equal"]
        if not changed_indices:
            final_rows = [{
                "kind": "fold",
                "folded_count": len(raw_rows),
                "left_line": None,
                "right_line": None,
                "left_text": "",
                "right_text": "",
                "left_spans": [],
                "right_spans": [],
            }]
            folded_lines = len(raw_rows)
        else:
            keep = [False] * len(raw_rows)
            for idx in changed_indices:
                lo = max(0, idx - context_lines)
                hi = min(len(raw_rows), idx + context_lines + 1)
                for k in range(lo, hi):
                    keep[k] = True
            final_rows = []
            idx = 0
            while idx < len(raw_rows):
                if keep[idx]:
                    final_rows.append(raw_rows[idx])
                    idx += 1
                else:
                    start = idx
                    while idx < len(raw_rows) and not keep[idx]:
                        idx += 1
                    count = idx - start
                    folded_lines += count
                    final_rows.append({
                        "kind": "fold",
                        "folded_count": count,
                        "left_line": None,
                        "right_line": None,
                        "left_text": "",
                        "right_text": "",
                        "left_spans": [],
                        "right_spans": [],
                    })
    else:
        final_rows = raw_rows

    stats = {
        "added": added,
        "deleted": deleted,
        "modified": modified,
        "unchanged": unchanged,
        "folded": folded_lines,
        "hunks": hunks,
        "similarity": round(sm.ratio(), 4),
    }
    return final_rows, stats


def _highlight_text(text: str, spans: list[dict[str, Any]], cls: str) -> str:
    if not spans:
        return html.escape(text)
    out: list[str] = []
    cursor = 0
    for sp in spans:
        s, e = sp["start"], sp["end"]
        if s > cursor:
            out.append(html.escape(text[cursor:s]))
        out.append(f'<mark class="{cls}">{html.escape(text[s:e])}</mark>')
        cursor = e
    if cursor < len(text):
        out.append(html.escape(text[cursor:]))
    return "".join(out)


def _compute_split_diff(args: dict[str, Any]) -> dict[str, Any]:
    rows, stats = _build_rows(
        args.get("old_text"),
        args.get("new_text"),
        int(args.get("context_lines", 3)),
        bool(args.get("fold_context", True)),
    )
    return {"stats": stats, "rows": rows}


def _diff_stats(args: dict[str, Any]) -> dict[str, Any]:
    _, stats = _build_rows(args.get("old_text"), args.get("new_text"), fold_context=False)
    return stats


def _render_split_html(args: dict[str, Any]) -> dict[str, Any]:
    theme = str(args.get("theme", "dark") or "dark")
    if theme not in {"dark", "light"}:
        raise ValueError("theme must be 'dark' or 'light'")
    left_label = str(args.get("left_label", "Original") or "Original")
    right_label = str(args.get("right_label", "Modified") or "Modified")
    rows, stats = _build_rows(
        args.get("old_text"),
        args.get("new_text"),
        int(args.get("context_lines", 3)),
        bool(args.get("fold_context", True)),
    )

    is_light = theme == "light"
    vars_css = (
        "--bg:#ffffff;--panel:#f8fafc;--fg:#0f172a;--muted:#64748b;--border:#e2e8f0;"
        "--add-bg:#ecfdf5;--add-mark:#bbf7d0;--del-bg:#fef2f2;--del-mark:#fecaca;--fold-bg:#f1f5f9;"
        if is_light
        else "--bg:#0f172a;--panel:#1e293b;--fg:#e2e8f0;--muted:#94a3b8;--border:#334155;"
        "--add-bg:#052e16;--add-mark:#166534;--del-bg:#450a0a;--del-mark:#991b1b;--fold-bg:#172033;"
    )

    body_rows: list[str] = []
    for row in rows:
        kind = row["kind"]
        if kind == "fold":
            body_rows.append(
                f'<tr class="fold"><td colspan="4">⋯ {row["folded_count"]} unchanged line(s) folded ⋯</td></tr>'
            )
            continue
        ln = "" if row["left_line"] is None else str(row["left_line"])
        rn = "" if row["right_line"] is None else str(row["right_line"])
        lcls = "del" if kind in {"delete", "replace"} else ""
        rcls = "add" if kind in {"insert", "replace"} else ""
        lhtml = _highlight_text(row["left_text"], row["left_spans"], "hl-del")
        rhtml = _highlight_text(row["right_text"], row["right_spans"], "hl-add")
        body_rows.append(
            f'<tr><td class="ln {lcls}">{ln}</td><td class="code {lcls}">{lhtml}</td>'
            f'<td class="ln {rcls}">{rn}</td><td class="code {rcls}">{rhtml}</td></tr>'
        )

    summary = (
        f'+{stats["added"]} −{stats["deleted"]} ~{stats["modified"]} '
        f'· {stats["hunks"]} hunk(s) · {int(stats["similarity"] * 100)}% similar'
    )
    html_doc = (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8"><title>Split Diff</title>'
        "<style>"
        f":root{{{vars_css}}}"
        "body{margin:0;padding:16px;background:var(--bg);color:var(--fg);font-family:system-ui,sans-serif;}"
        ".wrap{border:1px solid var(--border);border-radius:10px;overflow:hidden;background:var(--panel);}"
        ".bar{display:flex;justify-content:space-between;padding:10px 14px;border-bottom:1px solid var(--border);font-size:12px;color:var(--muted);}"
        "table{width:100%;border-collapse:collapse;table-layout:fixed;font-family:ui-monospace,monospace;font-size:12px;}"
        "th{text-align:left;padding:6px 10px;border-bottom:1px solid var(--border);color:var(--muted);font-weight:600;}"
        "td{padding:2px 8px;vertical-align:top;white-space:pre-wrap;word-break:break-word;}"
        "td.ln{width:44px;text-align:right;color:var(--muted);user-select:none;border-right:1px solid var(--border);}"
        "td.del{background:var(--del-bg);}td.add{background:var(--add-bg);}"
        "mark.hl-del{background:var(--del-mark);color:inherit;border-radius:2px;}"
        "mark.hl-add{background:var(--add-mark);color:inherit;border-radius:2px;}"
        "tr.fold td{text-align:center;color:var(--muted);background:var(--fold-bg);padding:4px 8px;font-style:italic;}"
        "</style></head><body>"
        f'<div class="wrap"><div class="bar"><span>{html.escape(left_label)} ↔ {html.escape(right_label)}</span>'
        f"<span>{html.escape(summary)}</span></div>"
        f'<table><thead><tr><th>#</th><th>{html.escape(left_label)}</th>'
        f'<th>#</th><th>{html.escape(right_label)}</th></tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div></body></html>'
    )
    return {"theme": theme, "stats": stats, "html": html_doc}


_HANDLERS = {
    "compute_split_diff": _compute_split_diff,
    "render_split_html": _render_split_html,
    "diff_stats": _diff_stats,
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
    parser = argparse.ArgumentParser(description="Side-by-Side Split Diff Viewer MCP plugin")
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
