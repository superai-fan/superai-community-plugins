"""PR Reviewability, Cognitive Load & Churn (pr-size-metrics).

Pure Python 3.12 stdlib implementation providing:
- Unified diff metrics (files, hunks, added/removed lines, churn ratio, nesting delta)
- Cognitive load and 0..100 reviewability scorer (A..F)
- Context-switch-aware reviewer time estimator
- Markdown reviewability scorecard with splitting advice
"""

from __future__ import annotations

import argparse
import json
import math
import re
from typing import Any

PLUGIN_ID = "superai-pr-size-metrics"

_DIFF_HEADER_RE = r"^diff --git a/(.+) b/(.+)$"


def _indent_level(line: str) -> int:
    expanded = line.expandtabs(4)
    return (len(expanded) - len(expanded.lstrip(" "))) // 4


def compute_pr_metrics(diff_text: str) -> dict[str, Any]:
    """Extract structural reviewability metrics from a unified diff string."""
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise ValueError("'diff_text' must be a non-empty unified diff string.")

    lines = diff_text.replace("\r\n", "\n").split("\n")
    files: list[str] = []
    cur_file: str | None = None
    hunks = 0
    added = 0
    removed = 0
    add_indents: list[int] = []
    rem_indents: list[int] = []
    extensions: set[str] = set()
    dirs: set[str] = set()

    for line in lines:
        gm = re.match(_DIFF_HEADER_RE, line)
        if gm:
            cur_file = gm.group(2).strip().replace("\\", "/")
            if cur_file not in files:
                files.append(cur_file)
            base = cur_file.rsplit("/", 1)[-1]
            if "." in base:
                extensions.add(base.rsplit(".", 1)[-1].lower())
            if "/" in cur_file:
                dirs.add(cur_file.split("/", 1)[0])
            else:
                dirs.add("(root)")
            continue
        if line.startswith("@@ "):
            hunks += 1
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
            body = line[1:]
            if body.strip():
                add_indents.append(_indent_level(body))
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
            body = line[1:]
            if body.strip():
                rem_indents.append(_indent_level(body))

    total_changed = added + removed
    churn_ratio = round(min(added, removed) / max(added, removed, 1), 3) if total_changed else 0.0
    avg_add_indent = (sum(add_indents) / len(add_indents)) if add_indents else 0.0
    avg_rem_indent = (sum(rem_indents) / len(rem_indents)) if rem_indents else 0.0
    nesting_delta = round(avg_add_indent - avg_rem_indent, 2)
    hunk_scatter = round(hunks / max(len(files), 1), 2)

    return {
        "file_count": len(files),
        "directory_count": len(dirs),
        "extension_count": len(extensions),
        "hunk_count": hunks,
        "added_lines": added,
        "removed_lines": removed,
        "total_changed": total_changed,
        "churn_ratio": churn_ratio,
        "nesting_delta": nesting_delta,
        "avg_hunks_per_file": hunk_scatter,
        "files": files,
    }


def estimate_reviewer_minutes(
    diff_text: str,
    base_lines_per_min: float = 12.0,
    file_switch_min: float = 1.5,
) -> dict[str, Any]:
    """Estimate reviewer minutes factoring file-switching overhead and nesting delta."""
    if base_lines_per_min <= 0 or file_switch_min < 0:
        raise ValueError("Invalid rate parameters for review time estimation.")
    m = compute_pr_metrics(diff_text)
    reading_min = m["total_changed"] / base_lines_per_min
    switch_min = max(0, m["file_count"] - 1) * file_switch_min
    complexity_mult = 1.0 + max(0.0, m["nesting_delta"]) * 0.15 + (0.15 if m["extension_count"] >= 3 else 0.0)
    total_min = round((reading_min + switch_min) * complexity_mult, 1)
    sessions = max(1, math.ceil(total_min / 30.0))

    return {
        "estimated_minutes": total_min,
        "reading_minutes": round(reading_min, 1),
        "context_switch_minutes": round(switch_min, 1),
        "complexity_multiplier": round(complexity_mult, 2),
        "recommended_sessions": sessions,
    }


def score_reviewability(diff_text: str) -> dict[str, Any]:
    """Score PR reviewability (0..100, higher is easier to review) and grade (A..F)."""
    m = compute_pr_metrics(diff_text)
    est = estimate_reviewer_minutes(diff_text)

    penalty = 0.0
    notes: list[str] = []

    if m["total_changed"] > 50:
        p = min(40.0, math.log1p(m["total_changed"] - 50) * 6.2)
        penalty += p
        if m["total_changed"] > 300:
            notes.append(f"Large diff ({m['total_changed']} lines); consider splitting.")
    if m["file_count"] > 4:
        p = min(20.0, (m["file_count"] - 4) * 2.5)
        penalty += p
        if m["file_count"] >= 10:
            notes.append(f"Touches {m['file_count']} files across {m['directory_count']} director(y/ies).")
    if m["hunk_count"] > 6:
        penalty += min(15.0, (m["hunk_count"] - 6) * 1.5)
    if m["nesting_delta"] > 0.5:
        penalty += min(15.0, m["nesting_delta"] * 6.0)
        notes.append(f"Average indentation increased (+{m['nesting_delta']} levels); review control flow carefully.")
    if m["extension_count"] >= 3:
        penalty += 8.0
        notes.append(f"Spans {m['extension_count']} file types; multi-domain context switch.")

    score = round(max(0.0, 100.0 - penalty), 1)
    grade = (
        "A" if score >= 88 else
        "B" if score >= 75 else
        "C" if score >= 60 else
        "D" if score >= 45 else
        "F"
    )
    cog_load = "low" if score >= 75 else ("medium" if score >= 50 else "high")
    return {
        "reviewability_score": score,
        "grade": grade,
        "cognitive_load": cog_load,
        "estimated_minutes": est["estimated_minutes"],
        "metrics": m,
        "notes": notes,
    }


def render_reviewability_report(diff_text: str) -> dict[str, Any]:
    """Render a concise Markdown reviewability scorecard."""
    res = score_reviewability(diff_text)
    m = res["metrics"]
    lines = [
        f"## PR Reviewability Scorecard — Grade `{res['grade']}` (`{res['reviewability_score']}/100`)",
        "",
        f"- **Cognitive Load**: `{res['cognitive_load']}` | **Est. Review Time**: `{res['estimated_minutes']} min`",
        f"- **Scope**: {m['file_count']} file(s), {m['hunk_count']} hunk(s), {m['total_changed']} line(s) (+{m['added_lines']}/-{m['removed_lines']})",
        f"- **Churn Ratio**: `{m['churn_ratio']}` | **Nesting Delta**: `{m['nesting_delta']}`",
    ]
    if res["notes"]:
        lines.extend(["", "### Advice"])
        for note in res["notes"]:
            lines.append(f"- {note}")
    return {
        "scorecard": res,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_pr_metrics",
        "description": "Extract file, hunk, line, churn-ratio, and nesting-delta metrics from unified diff.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
    {
        "name": "estimate_reviewer_minutes",
        "description": "Estimate review time accounting for file switching overhead and nesting delta.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "base_lines_per_min": {"type": "number", "default": 12.0},
                "file_switch_min": {"type": "number", "default": 1.5},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "score_reviewability",
        "description": "Compute 0..100 PR reviewability score, grade (A..F), and cognitive load.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
    {
        "name": "render_reviewability_report",
        "description": "Render a Markdown PR reviewability scorecard with splitting advice.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "compute_pr_metrics":
        return compute_pr_metrics(diff_text=args["diff_text"])
    if name == "estimate_reviewer_minutes":
        return estimate_reviewer_minutes(
            diff_text=args["diff_text"],
            base_lines_per_min=float(args.get("base_lines_per_min", 12.0)),
            file_switch_min=float(args.get("file_switch_min", 1.5)),
        )
    if name == "score_reviewability":
        return score_reviewability(diff_text=args["diff_text"])
    if name == "render_reviewability_report":
        return render_reviewability_report(diff_text=args["diff_text"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="PR Reviewability, Cognitive Load & Churn MCP plugin")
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
