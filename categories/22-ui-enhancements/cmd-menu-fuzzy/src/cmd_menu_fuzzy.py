"""Pure-stdlib weighted subsequence fuzzy search, frecency ranker, and command-palette auditor."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-cmd-menu-fuzzy"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "fuzzy_rank_commands",
        "description": "Fuzzy-match and rank command-palette entries with boundary, camelCase, and frecency boosts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "commands": {"type": "array", "items": {"type": "object"}},
                "limit": {"type": "integer", "minimum": 1, "default": 20},
                "frecency_weight": {"type": "number", "minimum": 0, "default": 1.0},
            },
            "required": ["query", "commands"],
        },
    },
    {
        "name": "highlight_match_html",
        "description": "Safely HTML-escape text and highlight matched character indices with <mark>.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "indices": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["text", "indices"],
        },
    },
    {
        "name": "group_command_results",
        "description": "Rank and group command-palette matches by category with per-group caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "commands": {"type": "array", "items": {"type": "object"}},
                "per_group_limit": {"type": "integer", "minimum": 1, "default": 5},
                "total_limit": {"type": "integer", "minimum": 1, "default": 25},
            },
            "required": ["query", "commands"],
        },
    },
    {
        "name": "audit_command_catalog",
        "description": "Audit a command-palette catalog for duplicate ids/titles, missing metadata, and long labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["commands"],
        },
    },
]


def _is_word_boundary(text: str, idx: int) -> bool:
    if idx == 0:
        return True
    prev = text[idx - 1]
    cur = text[idx]
    if prev in " _-/:.[]()":
        return True
    if prev.islower() and cur.isupper():
        return True
    return False


def _match_subsequence(query: str, target: str) -> tuple[bool, float, list[int]]:
    """Score subsequence match using dynamic best-position greedy with boundary/camelCase bonuses."""
    q = query.lower()
    t = target.lower()
    if not q:
        return True, 0.0, []
    if len(q) > len(t):
        return False, -1e9, []

    # Fast exact/substring check first for best alignment hints
    exact_pos = t.find(q)
    indices: list[int] = []
    if exact_pos != -1:
        indices = list(range(exact_pos, exact_pos + len(q)))
    else:
        qi = 0
        for ti, ch in enumerate(t):
            if ch == q[qi]:
                indices.append(ti)
                qi += 1
                if qi == len(q):
                    break
        if qi != len(q):
            return False, -1e9, []

    score = 0.0
    prev_idx = -2
    consecutive = 0
    for pos_in_q, idx in enumerate(indices):
        ch_score = 10.0
        if idx == prev_idx + 1:
            consecutive += 1
            ch_score += 8.0 + min(consecutive * 2.0, 10.0)
        else:
            consecutive = 0
            if prev_idx >= 0:
                gap = idx - prev_idx - 1
                ch_score -= min(gap * 1.2, 8.0)
        if _is_word_boundary(target, idx):
            ch_score += 9.0
        if pos_in_q == 0 and idx == 0:
            ch_score += 12.0
        if target[idx] == query[pos_in_q]:
            ch_score += 1.5
        score += ch_score
        prev_idx = idx

    if t == q:
        score += 30.0
    elif t.startswith(q):
        score += 18.0
    # Slight preference for tighter, shorter labels
    score -= max(0, len(target) - len(query)) * 0.25
    return True, round(score, 2), indices


def _frecency_bonus(usage_count: int, last_used_hours: float | None, weight: float) -> float:
    if usage_count <= 0 or weight <= 0:
        return 0.0
    freq_part = math.log1p(usage_count) * 4.0
    if last_used_hours is None:
        decay = 0.5
    elif last_used_hours <= 4:
        decay = 1.0
    elif last_used_hours <= 24:
        decay = 0.8
    elif last_used_hours <= 168:
        decay = 0.5
    else:
        decay = 0.2
    return round(freq_part * decay * weight, 2)


def _indices_to_spans(indices: list[int]) -> list[list[int]]:
    if not indices:
        return []
    spans: list[list[int]] = []
    start = prev = indices[0]
    for idx in indices[1:]:
        if idx == prev + 1:
            prev = idx
        else:
            spans.append([start, prev + 1])
            start = prev = idx
    spans.append([start, prev + 1])
    return spans


def highlight_match_html(text: str, indices: list[int]) -> dict[str, Any]:
    """Escape text and wrap matched character indices in <mark> elements."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    idx_set = {int(i) for i in indices if 0 <= int(i) < len(text)}
    parts: list[str] = []
    in_mark = False
    for pos, ch in enumerate(text):
        hit = pos in idx_set
        if hit and not in_mark:
            parts.append("<mark>")
            in_mark = True
        elif not hit and in_mark:
            parts.append("</mark>")
            in_mark = False
        parts.append(html.escape(ch))
    if in_mark:
        parts.append("</mark>")
    return {
        "text": text,
        "match_count": len(idx_set),
        "spans": _indices_to_spans(sorted(idx_set)),
        "html": "".join(parts),
    }


def fuzzy_rank_commands(
    query: str,
    commands: list[dict[str, Any]],
    limit: int = 20,
    frecency_weight: float = 1.0,
) -> dict[str, Any]:
    """Rank command-palette entries using weighted fuzzy score and frecency decay."""
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    if not isinstance(commands, list):
        raise ValueError("commands must be a list")
    q = query.strip()
    results: list[dict[str, Any]] = []

    for cmd in commands:
        if not isinstance(cmd, dict) or "title" not in cmd:
            continue
        title = str(cmd["title"])
        category = str(cmd.get("category") or "General")
        keywords = [str(k) for k in (cmd.get("keywords") or [])]
        usage_count = int(cmd.get("usage_count", 0) or 0)
        last_used = float(cmd["last_used_hours"]) if cmd.get("last_used_hours") is not None else None
        bonus = _frecency_bonus(usage_count, last_used, float(frecency_weight))

        matched, base_score, hit_indices = _match_subsequence(q, title)
        matched_in = "title"
        if not matched:
            for kw in keywords:
                ok_kw, kw_score, _ = _match_subsequence(q, kw)
                if ok_kw:
                    matched = True
                    base_score = round(kw_score * 0.72, 2)
                    hit_indices = []
                    matched_in = f"keyword:{kw}"
                    break
        if not matched:
            ok_cat, cat_score, _ = _match_subsequence(q, category)
            if ok_cat:
                matched = True
                base_score = round(cat_score * 0.5, 2)
                hit_indices = []
                matched_in = "category"
        if not matched:
            continue

        total_score = round(base_score + bonus, 2)
        hl = highlight_match_html(title, hit_indices) if hit_indices else {"html": html.escape(title), "spans": []}
        results.append(
            {
                "id": str(cmd.get("id") or title),
                "title": title,
                "category": category,
                "shortcut": cmd.get("shortcut"),
                "score": total_score,
                "fuzzy_score": base_score,
                "frecency_bonus": bonus,
                "matched_in": matched_in,
                "indices": hit_indices,
                "spans": hl["spans"],
                "highlighted_html": hl["html"],
            }
        )

    results.sort(key=lambda item: (-item["score"], len(item["title"]), item["title"].lower()))
    capped = results[: max(1, int(limit))]
    return {
        "query": q,
        "total_matches": len(results),
        "returned": len(capped),
        "results": capped,
    }


def group_command_results(
    query: str,
    commands: list[dict[str, Any]],
    per_group_limit: int = 5,
    total_limit: int = 25,
) -> dict[str, Any]:
    """Rank commands and group them into ordered category buckets."""
    ranked = fuzzy_rank_commands(query, commands, limit=max(len(commands), 1))
    buckets: dict[str, list[dict[str, Any]]] = {}
    emitted = 0
    for item in ranked["results"]:
        if emitted >= total_limit:
            break
        cat = item["category"]
        group = buckets.setdefault(cat, [])
        if len(group) < per_group_limit:
            group.append(item)
            emitted += 1
    groups = [
        {"category": cat, "count": len(items), "top_score": items[0]["score"], "items": items}
        for cat, items in buckets.items()
    ]
    groups.sort(key=lambda g: (-g["top_score"], g["category"].lower()))
    return {
        "query": query,
        "group_count": len(groups),
        "returned": emitted,
        "groups": groups,
    }


def audit_command_catalog(commands: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit command catalog quality for duplicates and missing metadata."""
    if not isinstance(commands, list):
        raise ValueError("commands must be a list")
    seen_ids: set[str] = set()
    seen_titles: set[str] = set()
    issues: list[dict[str, str]] = []

    for idx, cmd in enumerate(commands):
        if not isinstance(cmd, dict) or "title" not in cmd:
            issues.append({"severity": "error", "rule": "invalid-entry", "target": f"index:{idx}", "message": "Entry missing title."})
            continue
        cid = str(cmd.get("id") or f"idx-{idx}")
        title = str(cmd["title"]).strip()
        if cid in seen_ids:
            issues.append({"severity": "error", "rule": "duplicate-id", "target": cid, "message": f"Duplicate command id '{cid}'."})
        seen_ids.add(cid)
        title_key = title.lower()
        if title_key in seen_titles:
            issues.append({"severity": "warning", "rule": "duplicate-title", "target": cid, "message": f"Duplicate title '{title}'."})
        seen_titles.add(title_key)
        if not cmd.get("category"):
            issues.append({"severity": "info", "rule": "missing-category", "target": cid, "message": "Assign a category for grouped palettes."})
        if len(title) > 48:
            issues.append({"severity": "warning", "rule": "label-too-long", "target": cid, "message": f"Title length {len(title)} exceeds 48 characters."})

    penalty = sum(20 if i["severity"] == "error" else (10 if i["severity"] == "warning" else 3) for i in issues)
    return {
        "command_count": len(commands),
        "score": max(0, 100 - penalty),
        "healthy": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-cmd-menu-fuzzy."""
    args = arguments or {}
    if name == "fuzzy_rank_commands":
        if "query" not in args or "commands" not in args:
            raise ValueError("Missing required arguments: query, commands")
        return fuzzy_rank_commands(
            str(args["query"]),
            args["commands"],
            limit=int(args.get("limit", 20)),
            frecency_weight=float(args.get("frecency_weight", 1.0)),
        )
    if name == "highlight_match_html":
        if "text" not in args or "indices" not in args:
            raise ValueError("Missing required arguments: text, indices")
        return highlight_match_html(str(args["text"]), args["indices"])
    if name == "group_command_results":
        if "query" not in args or "commands" not in args:
            raise ValueError("Missing required arguments: query, commands")
        return group_command_results(
            str(args["query"]),
            args["commands"],
            per_group_limit=int(args.get("per_group_limit", 5)),
            total_limit=int(args.get("total_limit", 25)),
        )
    if name == "audit_command_catalog":
        if "commands" not in args:
            raise ValueError("Missing required argument: commands")
        return audit_command_catalog(args["commands"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Weighted Fuzzy Search & Command Ranker")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
