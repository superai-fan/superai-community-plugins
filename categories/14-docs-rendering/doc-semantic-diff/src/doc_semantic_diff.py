"""Paragraph/section/sentence-level Markdown & text semantic diff engine.

Pure-Python 3.12 stdlib implementation for the SuperAI community plugin ecosystem.
"""

from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-semantic-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_documents",
        "description": "Compute structured diff, similarity ratio, and unified diff at paragraph, section, sentence, or line level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
                "granularity": {
                    "type": "string",
                    "enum": ["paragraph", "section", "sentence", "line"],
                    "default": "paragraph",
                },
                "ignore_case": {"type": "boolean", "default": False},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "detect_moved_sections",
        "description": "Detect reordered or renamed Markdown sections between two document revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
                "threshold": {"type": "number", "minimum": 0.3, "maximum": 1.0, "default": 0.72},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "render_diff_html",
        "description": "Render a 100% self-contained side-by-side HTML diff summary with inline CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
                "title": {"type": "string", "default": "Document Diff Summary"},
                "granularity": {
                    "type": "string",
                    "enum": ["paragraph", "section", "sentence", "line"],
                    "default": "paragraph",
                },
            },
            "required": ["before", "after"],
        },
    },
]

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+")


def _split_sections(text: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    cur_heading = "(Preamble)"
    cur_level = 0
    cur_lines: list[str] = []

    def _push() -> None:
        body = "\n".join(cur_lines).strip()
        if body or cur_heading != "(Preamble)":
            sections.append(
                {
                    "index": len(sections),
                    "heading": cur_heading,
                    "level": cur_level,
                    "body": body,
                    "full_text": f"{cur_heading}\n{body}".strip() if cur_heading != "(Preamble)" else body,
                }
            )

    for line in text.splitlines():
        hm = _HEADING_RE.match(line)
        if hm:
            _push()
            cur_level = len(hm.group(1))
            cur_heading = hm.group(2).strip()
            cur_lines = []
        else:
            cur_lines.append(line)
    _push()
    return sections


def _segment(text: str, granularity: str) -> list[str]:
    if granularity == "line":
        return text.splitlines()
    if granularity == "paragraph":
        return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    if granularity == "sentence":
        chunks: list[str] = []
        for para in re.split(r"\n\s*\n", text.strip()):
            para_clean = " ".join(para.split())
            if not para_clean:
                continue
            for sent in _SENTENCE_SPLIT_RE.split(para_clean):
                if sent.strip():
                    chunks.append(sent.strip())
        return chunks
    if granularity == "section":
        return [s["full_text"] for s in _split_sections(text)]
    raise ValueError(f"Unsupported granularity: {granularity}")


def _normalize_unit(unit: str, ignore_case: bool) -> str:
    norm = re.sub(r"\s+", " ", unit).strip()
    return norm.lower() if ignore_case else norm


def _diff_documents(args: dict[str, Any]) -> dict[str, Any]:
    before = args.get("before")
    after = args.get("after")
    if not isinstance(before, str) or not isinstance(after, str):
        raise ValueError("'before' and 'after' must be strings")
    granularity = str(args.get("granularity", "paragraph"))
    ignore_case = bool(args.get("ignore_case", False))

    left_units = _segment(before, granularity)
    right_units = _segment(after, granularity)
    left_norm = [_normalize_unit(u, ignore_case) for u in left_units]
    right_norm = [_normalize_unit(u, ignore_case) for u in right_units]

    matcher = difflib.SequenceMatcher(a=left_norm, b=right_norm)
    similarity = round(matcher.ratio(), 4)

    changes: list[dict[str, Any]] = []
    added = removed = modified = unchanged = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        before_slice = left_units[i1:i2]
        after_slice = right_units[j1:j2]
        if tag == "equal":
            unchanged += len(before_slice)
        elif tag == "insert":
            added += len(after_slice)
        elif tag == "delete":
            removed += len(before_slice)
        elif tag == "replace":
            modified += max(len(before_slice), len(after_slice))
        changes.append(
            {
                "op": tag,
                "before_range": [i1, i2],
                "after_range": [j1, j2],
                "before": before_slice,
                "after": after_slice,
            }
        )

    unified = "\n".join(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile="before",
            tofile="after",
            lineterm="",
        )
    )
    return {
        "granularity": granularity,
        "similarity": similarity,
        "stats": {
            "before_units": len(left_units),
            "after_units": len(right_units),
            "added": added,
            "removed": removed,
            "modified": modified,
            "unchanged": unchanged,
        },
        "changes": changes,
        "unified_diff": unified,
    }


def _detect_moved_sections(args: dict[str, Any]) -> dict[str, Any]:
    before = args.get("before")
    after = args.get("after")
    if not isinstance(before, str) or not isinstance(after, str):
        raise ValueError("'before' and 'after' must be strings")
    threshold = float(args.get("threshold", 0.72))
    if not (0.3 <= threshold <= 1.0):
        raise ValueError("'threshold' must be between 0.3 and 1.0")

    old_secs = _split_sections(before)
    new_secs = _split_sections(after)
    moved: list[dict[str, Any]] = []
    used_new: set[int] = set()

    for old_s in old_secs:
        best_score = 0.0
        best_new: dict[str, Any] | None = None
        old_norm = _normalize_unit(old_s["body"] or old_s["heading"], True)
        for new_s in new_secs:
            if new_s["index"] in used_new:
                continue
            new_norm = _normalize_unit(new_s["body"] or new_s["heading"], True)
            score = difflib.SequenceMatcher(a=old_norm, b=new_norm).ratio()
            if score > best_score:
                best_score = score
                best_new = new_s
        if best_new is not None and best_score >= threshold:
            index_changed = old_s["index"] != best_new["index"]
            heading_changed = old_s["heading"].strip().lower() != best_new["heading"].strip().lower()
            if index_changed or heading_changed:
                used_new.add(best_new["index"])
                moved.append(
                    {
                        "before_index": old_s["index"],
                        "after_index": best_new["index"],
                        "before_heading": old_s["heading"],
                        "after_heading": best_new["heading"],
                        "similarity": round(best_score, 4),
                        "reordered": index_changed,
                        "renamed": heading_changed,
                    }
                )

    return {
        "threshold": threshold,
        "before_section_count": len(old_secs),
        "after_section_count": len(new_secs),
        "moved_count": len(moved),
        "moved_sections": moved,
    }


def _render_diff_html(args: dict[str, Any]) -> dict[str, Any]:
    diff_data = _diff_documents(
        {
            "before": args.get("before"),
            "after": args.get("after"),
            "granularity": args.get("granularity", "paragraph"),
        }
    )
    title = str(args.get("title", "Document Diff Summary")).strip() or "Document Diff Summary"
    rows: list[str] = []
    for ch in diff_data["changes"]:
        op = ch["op"]
        left_items = ch["before"] or [""]
        right_items = ch["after"] or [""]
        max_len = max(len(left_items), len(right_items))
        for k in range(max_len):
            l_txt = left_items[k] if k < len(left_items) else ""
            r_txt = right_items[k] if k < len(right_items) else ""
            cls = f"op-{op}"
            rows.append(
                f'<tr class="{cls}">'
                f'<td class="op-tag">{html.escape(op)}</td>'
                f"<td><pre>{html.escape(l_txt)}</pre></td>"
                f"<td><pre>{html.escape(r_txt)}</pre></td>"
                "</tr>"
            )

    stats = diff_data["stats"]
    css = (
        "body { font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; margin: 20px; color: #1f2937; }\n"
        ".summary { display: flex; gap: 16px; background: #f8fafc; border: 1px solid #e2e8f0; "
        "padding: 12px 16px; border-radius: 6px; margin-bottom: 16px; font-size: 14px; }\n"
        "table { width: 100%; border-collapse: collapse; table-layout: fixed; }\n"
        "th, td { border: 1px solid #d1d5db; padding: 8px; vertical-align: top; }\n"
        "th { background: #f3f4f6; }\n"
        "th.col-op, td.op-tag { width: 84px; text-align: center; font-weight: 600; font-size: 12px; }\n"
        "pre { margin: 0; white-space: pre-wrap; word-break: break-word; font-family: ui-monospace, monospace; font-size: 13px; }\n"
        ".op-insert { background: #ecfdf5; } .op-delete { background: #fef2f2; } "
        ".op-replace { background: #fffbeb; } .op-equal { background: #ffffff; }"
    )
    html_doc = (
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<title>{html.escape(title)}</title>\n<style>\n{css}\n</style>\n</head>\n<body>\n"
        f"<h1>{html.escape(title)}</h1>\n"
        f'<div class="summary">'
        f"<span>Granularity: <strong>{html.escape(diff_data['granularity'])}</strong></span>"
        f"<span>Similarity: <strong>{diff_data['similarity']:.2%}</strong></span>"
        f"<span>Added: <strong>{stats['added']}</strong></span>"
        f"<span>Removed: <strong>{stats['removed']}</strong></span>"
        f"<span>Modified: <strong>{stats['modified']}</strong></span>"
        f"</div>\n"
        "<table><thead><tr><th class=\"col-op\">Op</th><th>Before</th><th>After</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>\n</body>\n</html>\n"
    )
    return {
        "title": title,
        "similarity": diff_data["similarity"],
        "stats": stats,
        "self_contained": True,
        "html": html_doc,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    dispatch = {
        "diff_documents": _diff_documents,
        "detect_moved_sections": _detect_moved_sections,
        "render_diff_html": _render_diff_html,
    }
    handler = dispatch.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": handler(args)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI doc-semantic-diff plugin CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, args_obj)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
