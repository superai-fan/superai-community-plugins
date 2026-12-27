"""Stale TODO, FIXME & Comment-Ratio Auditor (code-comment-qa).

Pure Python 3.12 stdlib implementation using tokenize:
- Real Python comment extraction (never confused by string literals)
- Orphan TODO / FIXME / HACK / XXX marker detection missing ticket references
- Probable commented-out Python code detector
- Comment-to-code density scorer and Markdown report builder
"""

from __future__ import annotations

import argparse
import io
import json
import re
import tokenize
from typing import Any

PLUGIN_ID = "superai-code-comment-qa"

_MARKER_RE = r"\b(TODO|FIXME|HACK|XXX)\b(?:[(]([^)]+)[)])?[: \t-]*(.*)$"
_TICKET_RE = r"(?:#\d+|[A-Z][A-Z0-9]+-\d+)"
_CODE_SMELL_RE = (
    r"^(?:def\s+\w+\(|class\s+\w+|import\s+\w+|from\s+\w+\s+import\s+|"
    r"return\b.*|raise\b.*|if\s+.+:|for\s+\w+\s+in\s+.+:|while\s+.+:|"
    r"[A-Za-z_][A-Za-z0-9_]*\s*=\s*.+|print\(.+\))"
)


def _extract_comments(source: str) -> list[tuple[int, str]]:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python source string.")
    comments: list[tuple[int, str]] = []
    try:
        reader = io.StringIO(source).readline
        for tok in tokenize.generate_tokens(reader):
            if tok.type == tokenize.COMMENT:
                comments.append((tok.start[0], tok.string.lstrip("#").strip()))
    except tokenize.TokenError as exc:
        raise ValueError(f"Python tokenization error: {exc}") from exc
    return comments


def audit_todo_markers(
    source: str,
    filename: str = "<input>",
    require_ticket: bool = True,
) -> dict[str, Any]:
    """Extract TODO/FIXME/HACK/XXX comments and flag entries missing ticket IDs."""
    comments = _extract_comments(source)
    markers: list[dict[str, Any]] = []
    counts = {"TODO": 0, "FIXME": 0, "HACK": 0, "XXX": 0}
    orphan_count = 0

    for line_no, text in comments:
        m = re.search(_MARKER_RE, text)
        if not m:
            continue
        tag = m.group(1)
        owner = (m.group(2) or "").strip()
        note = (m.group(3) or "").strip()
        has_ticket = bool(re.search(_TICKET_RE, text))
        counts[tag] = counts.get(tag, 0) + 1
        is_orphan = require_ticket and not has_ticket
        if is_orphan:
            orphan_count += 1
        markers.append(
            {
                "line": line_no,
                "tag": tag,
                "owner": owner,
                "has_ticket": has_ticket,
                "orphan": is_orphan,
                "note": note[:120],
            }
        )

    return {
        "filename": filename,
        "total_markers": len(markers),
        "orphan_count": orphan_count,
        "tag_counts": counts,
        "markers": markers,
    }


def detect_commented_out_code(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Flag comment lines that appear to be disabled Python code statements."""
    comments = _extract_comments(source)
    hits: list[dict[str, Any]] = []

    for line_no, text in comments:
        if not text or re.search(r"\b(TODO|FIXME|HACK|XXX|NOTE|WARNING)\b", text):
            continue
        if text.startswith(("type:", "noqa", "pragma:", "pylint:", "fmt:")):
            continue
        if re.match(_CODE_SMELL_RE, text):
            hits.append({"line": line_no, "text": text[:120]})

    return {
        "filename": filename,
        "hit_count": len(hits),
        "commented_code": hits,
    }


def measure_comment_ratio(
    source: str,
    filename: str = "<input>",
    min_ratio_pct: float = 5.0,
    max_ratio_pct: float = 45.0,
) -> dict[str, Any]:
    """Calculate code, comment, and blank line totals and comment-ratio health."""
    comments = _extract_comments(source)
    comment_lines = {ln for ln, _ in comments}
    raw_lines = source.replace("\r\n", "\n").split("\n")
    blank_count = 0
    code_count = 0

    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not stripped:
            blank_count += 1
        elif idx in comment_lines and stripped.startswith("#"):
            continue
        else:
            code_count += 1

    pure_comment_count = sum(
        1 for idx, raw in enumerate(raw_lines, start=1)
        if idx in comment_lines and raw.strip().startswith("#")
    )
    ratio = round((pure_comment_count / code_count) * 100.0, 1) if code_count else 0.0

    if code_count < 15:
        status = "sample_too_small"
    elif ratio < min_ratio_pct:
        status = "under_commented"
    elif ratio > max_ratio_pct:
        status = "over_commented"
    else:
        status = "healthy"

    return {
        "filename": filename,
        "code_lines": code_count,
        "comment_lines": pure_comment_count,
        "inline_comment_tokens": len(comments) - pure_comment_count,
        "blank_lines": blank_count,
        "comment_ratio_pct": ratio,
        "status": status,
    }


def render_comment_qa_report(
    source: str,
    filename: str = "<input>",
    require_ticket: bool = True,
) -> dict[str, Any]:
    """Render a combined Markdown QA report for markers, dead comments, and ratio."""
    todos = audit_todo_markers(source, filename=filename, require_ticket=require_ticket)
    dead = detect_commented_out_code(source, filename=filename)
    ratio = measure_comment_ratio(source, filename=filename)
    passed = todos["orphan_count"] == 0 and dead["hit_count"] == 0

    lines = [
        f"## Comment Hygiene Report: `{filename}` — `{'PASS' if passed else 'ATTENTION'}`",
        "",
        f"- **Comment Ratio**: `{ratio['comment_ratio_pct']}%` (`{ratio['status']}`, code={ratio['code_lines']}, comments={ratio['comment_lines']})",
        f"- **Markers**: {todos['total_markers']} total ({todos['orphan_count']} orphan without ticket)",
        f"- **Commented-Out Code Hits**: {dead['hit_count']}",
    ]
    if todos["markers"]:
        lines.extend(["", "### Markers"])
        for m in todos["markers"]:
            flag = " [ORPHAN]" if m["orphan"] else ""
            lines.append(f"- L{m['line']} `{m['tag']}`{flag}: {m['note']}")
    if dead["commented_code"]:
        lines.extend(["", "### Probable Commented-Out Code"])
        for d in dead["commented_code"]:
            lines.append(f"- L{d['line']}: `{d['text']}`")

    return {
        "passed": passed,
        "todos": todos,
        "commented_code": dead,
        "ratio": ratio,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_todo_markers",
        "description": "Extract TODO/FIXME/HACK/XXX comments and flag entries missing ticket IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "require_ticket": {"type": "boolean", "default": True},
            },
            "required": ["source"],
        },
    },
    {
        "name": "detect_commented_out_code",
        "description": "Detect Python comment lines resembling disabled code statements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "measure_comment_ratio",
        "description": "Measure code, comment, and blank line totals and comment density status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "min_ratio_pct": {"type": "number", "default": 5.0},
                "max_ratio_pct": {"type": "number", "default": 45.0},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_comment_qa_report",
        "description": "Render a combined Markdown report covering markers, dead comments, and ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "require_ticket": {"type": "boolean", "default": True},
            },
            "required": ["source"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    filename = str(args.get("filename", "<input>"))
    if name == "audit_todo_markers":
        return audit_todo_markers(
            source=args["source"],
            filename=filename,
            require_ticket=bool(args.get("require_ticket", True)),
        )
    if name == "detect_commented_out_code":
        return detect_commented_out_code(source=args["source"], filename=filename)
    if name == "measure_comment_ratio":
        return measure_comment_ratio(
            source=args["source"],
            filename=filename,
            min_ratio_pct=float(args.get("min_ratio_pct", 5.0)),
            max_ratio_pct=float(args.get("max_ratio_pct", 45.0)),
        )
    if name == "render_comment_qa_report":
        return render_comment_qa_report(
            source=args["source"],
            filename=filename,
            require_ticket=bool(args.get("require_ticket", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Stale TODO, FIXME & Comment-Ratio Auditor MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
