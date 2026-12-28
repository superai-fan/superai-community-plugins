"""PRD Comment Miner: classify review comments, group by section, flag stale threads, and gate readiness."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prd-comment-miner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_review_comments",
        "description": "Classify PRD/design review comments into blocking, open, or resolved buckets.",
        "parameters": {
            "type": "object",
            "properties": {"comments": {"type": "array", "description": "Comment dicts (id, section, author, text, status, age_days)."}},
            "required": ["comments"],
        },
    },
    {
        "name": "group_comments_by_section",
        "description": "Group classified review comments by document section and highlight blocker hotspots.",
        "parameters": {
            "type": "object",
            "properties": {"comments": {"type": "array", "description": "List of review comment objects."}},
            "required": ["comments"],
        },
    },
    {
        "name": "flag_stale_threads",
        "description": "Flag open or blocking comment threads older than stale_days.",
        "parameters": {
            "type": "object",
            "properties": {
                "comments": {"type": "array", "description": "Review comments with age_days."},
                "stale_days": {"type": "number", "description": "Age threshold in days (default 5)."},
            },
            "required": ["comments"],
        },
    },
    {
        "name": "score_ship_readiness",
        "description": "Compute PRD sign-off readiness score (0-100) and ready/conditional/blocked verdict.",
        "parameters": {
            "type": "object",
            "properties": {
                "comments": {"type": "array", "description": "Review comments."},
                "stale_days": {"type": "number", "description": "Stale thread age threshold (default 5)."},
            },
            "required": ["comments"],
        },
    },
    {
        "name": "render_prd_review_report",
        "description": "Render Markdown or JSON PRD review synthesis with sections, stale items, and blockers.",
        "parameters": {
            "type": "object",
            "properties": {
                "comments": {"type": "array", "description": "Review comments."},
                "stale_days": {"type": "number", "description": "Stale age threshold (default 5)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["comments"],
        },
    },
]

_BLOCKER_RE = re.compile(r"(?:\b(?:blocker|blocking|must\s+fix|show[\s-]?stopper|cannot\s+ship|p0|security\s+gap|breaking\s+change|missing\s+rollback)\b|阻塞|必须修改|不能上线|安全隐患|严重风险|缺少回滚)", re.IGNORECASE)
_RESOLVED_RE = re.compile(r"(?:\b(?:resolved|fixed|done|lgtm|approved|addressed|updated\s+per\s+feedback)\b|已解决|已修改|已更新|同意|通过|没问题)", re.IGNORECASE)
_QUESTION_RE = re.compile(r"(?:\?|？|\b(?:should\s+we|what\s+if|clarify|confirm|why\s+not|tbd)\b|请确认|是否|为何|待定)", re.IGNORECASE)


def _classify_one(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    cid = str(raw.get("id") or f"C-{idx}").strip()
    section = str(raw.get("section") or "General").strip()
    author = str(raw.get("author") or "Reviewer").strip()
    text = str(raw.get("text") or "").strip()
    explicit_status = str(raw.get("status") or "").strip().lower()
    age_days = max(0.0, float(raw.get("age_days") or 0.0))

    if explicit_status in {"resolved", "closed", "done", "approved"}:
        bucket = "resolved"
    elif explicit_status in {"blocking", "blocker", "must_fix"}:
        bucket = "blocking"
    elif _RESOLVED_RE.search(text) and not _BLOCKER_RE.search(text):
        bucket = "resolved"
    elif _BLOCKER_RE.search(text):
        bucket = "blocking"
    else:
        bucket = "open"

    return {
        "id": cid,
        "section": section,
        "author": author,
        "text": text[:160],
        "bucket": bucket,
        "is_question": bool(_QUESTION_RE.search(text)),
        "age_days": age_days,
    }


def classify_review_comments(comments: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(comments, list) or not comments:
        raise ValueError("comments must be a non-empty list of objects.")
    items = [_classify_one(c, idx) for idx, c in enumerate(comments, start=1) if isinstance(c, dict)]
    if not items:
        raise ValueError("comments must contain at least one valid object.")
    counts = {"blocking": 0, "open": 0, "resolved": 0}
    for it in items:
        counts[it["bucket"]] += 1
    resolution_rate = round(counts["resolved"] / len(items), 3)
    return {
        "comment_count": len(items),
        "counts": counts,
        "resolution_rate": resolution_rate,
        "blocking_items": [i for i in items if i["bucket"] == "blocking"],
        "open_items": [i for i in items if i["bucket"] == "open"],
        "resolved_items": [i for i in items if i["bucket"] == "resolved"],
    }


def group_comments_by_section(comments: list[dict[str, Any]]) -> dict[str, Any]:
    classified = classify_review_comments(comments)
    all_items = classified["blocking_items"] + classified["open_items"] + classified["resolved_items"]
    buckets: dict[str, dict[str, Any]] = defaultdict(lambda: {"total": 0, "blocking": 0, "open": 0, "resolved": 0, "items": []})
    for it in all_items:
        sec = buckets[it["section"]]
        sec["total"] += 1
        sec[it["bucket"]] += 1
        sec["items"].append(it["id"])

    sections = [
        {"section": name, **data, "hotspot": data["blocking"] > 0 or data["open"] >= 3}
        for name, data in buckets.items()
    ]
    sections.sort(key=lambda s: (-s["blocking"], -s["open"], -s["total"], s["section"]))
    return {
        "section_count": len(sections),
        "hotspot_sections": [s["section"] for s in sections if s["hotspot"]],
        "sections": sections,
    }


def flag_stale_threads(comments: list[dict[str, Any]], stale_days: float = 5.0) -> dict[str, Any]:
    classified = classify_review_comments(comments)
    cutoff = max(0.0, float(stale_days))
    unresolved = classified["blocking_items"] + classified["open_items"]
    stale = [it for it in unresolved if it["age_days"] >= cutoff]
    stale.sort(key=lambda s: (-s["age_days"], 0 if s["bucket"] == "blocking" else 1))
    return {
        "stale_days_threshold": cutoff,
        "unresolved_count": len(unresolved),
        "stale_count": len(stale),
        "stale_threads": stale,
    }


def score_ship_readiness(comments: list[dict[str, Any]], stale_days: float = 5.0) -> dict[str, Any]:
    classified = classify_review_comments(comments)
    stale = flag_stale_threads(comments, stale_days=stale_days)
    c = classified["counts"]
    score = 100.0 - (c["blocking"] * 30.0) - (c["open"] * 7.0) - (stale["stale_count"] * 8.0)
    score = round(max(0.0, min(100.0, score)), 1)

    if c["blocking"] > 0:
        verdict = "blocked"
    elif c["open"] > 0 or stale["stale_count"] > 0:
        verdict = "conditional"
    else:
        verdict = "ready"

    return {
        "readiness_score": score,
        "verdict": verdict,
        "blocking_count": c["blocking"],
        "open_count": c["open"],
        "resolved_count": c["resolved"],
        "stale_count": stale["stale_count"],
        "resolution_rate": classified["resolution_rate"],
    }


def render_prd_review_report(
    comments: list[dict[str, Any]],
    stale_days: float = 5.0,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    classified = classify_review_comments(comments)
    sections = group_comments_by_section(comments)
    stale = flag_stale_threads(comments, stale_days=stale_days)
    readiness = score_ship_readiness(comments, stale_days=stale_days)
    payload = {"readiness": readiness, "sections": sections, "stale": stale, "counts": classified["counts"]}
    if fmt == "json":
        return {"format": "json", "report": payload}

    lines = [
        "# PRD Review Comment Synthesis",
        "",
        f"- **Ship Readiness**: `{readiness['verdict'].upper()}` (score {readiness['readiness_score']})",
        f"- **Counts**: {readiness['blocking_count']} blocking | {readiness['open_count']} open | {readiness['resolved_count']} resolved",
        f"- **Stale Threads (>= {stale['stale_days_threshold']}d)**: {stale['stale_count']}",
        "",
        "## Section Breakdown",
        "",
        "| Section | Total | Blocking | Open | Resolved |",
        "| --- | --- | --- | --- | --- |",
    ]
    for s in sections["sections"]:
        lines.append(f"| {s['section']} | {s['total']} | {s['blocking']} | {s['open']} | {s['resolved']} |")
    if classified["blocking_items"]:
        lines.extend(["", "## Blocking Items", ""])
        for b in classified["blocking_items"]:
            lines.append(f"- `{b['id']}` ({b['section']}, {b['author']}): {b['text']}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "classify_review_comments":
            res = classify_review_comments(params.get("comments", []))
        elif name == "group_comments_by_section":
            res = group_comments_by_section(params.get("comments", []))
        elif name == "flag_stale_threads":
            res = flag_stale_threads(params.get("comments", []), float(params.get("stale_days", 5.0)))
        elif name == "score_ship_readiness":
            res = score_ship_readiness(params.get("comments", []), float(params.get("stale_days", 5.0)))
        elif name == "render_prd_review_report":
            res = render_prd_review_report(params.get("comments", []), float(params.get("stale_days", 5.0)), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PRD Comment Miner CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
