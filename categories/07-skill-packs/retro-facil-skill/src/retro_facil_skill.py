"""Pure-stdlib agile sprint retrospective facilitator toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-retro-facil-skill"

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TAG_RE = re.compile(r"^\s*\[([A-Za-z_ -]+)\]\s*(.+?)\s*$")

_SSC_BUCKETS = ("start", "stop", "continue")
_4LS_BUCKETS = ("liked", "learned", "lacked", "longed_for")

_SSC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "start": ("start", "begin", "should add", "adopt", "try", "introduce", "开始"),
    "stop": ("stop", "avoid", "drop", "quit", "skipping", "too many", "停止"),
    "continue": ("continue", "keep", "great", "helpful", "worked well", "继续"),
}
_4LS_KEYWORDS: dict[str, tuple[str, ...]] = {
    "liked": ("liked", "loved", "great", "went well", "smooth", "喜欢"),
    "learned": ("learned", "discovered", "realized", "insight", "学到"),
    "lacked": ("lacked", "missing", "unclear", "blocked", "slow", "缺乏"),
    "longed_for": ("longed", "wish", "hope", "would love", "期待"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_feedback",
        "description": "Classify retro feedback notes into Start/Stop/Continue or 4Ls buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "string"}},
                "format": {"type": "string", "enum": ["ssc", "4ls"]},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "tally_dot_votes",
        "description": "Tally dot-votes across retro themes with per-voter budget enforcement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ballots": {"type": "array", "items": {"type": "object"}},
                "votes_per_person": {"type": "integer"},
            },
            "required": ["ballots"],
        },
    },
    {
        "name": "lint_smart_actions",
        "description": "Audit retro action items for SMART criteria (owner, measure, due date).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "actions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["actions"],
        },
    },
    {
        "name": "compute_retro_health",
        "description": "Compute sentiment balance and action-item hygiene score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "string"}},
                "actions": {"type": "array", "items": {"type": "object"}},
                "format": {"type": "string", "enum": ["ssc", "4ls"]},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "render_retro_report",
        "description": "Render a crisp bilingual EN/ZH Markdown sprint retro report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sprint": {"type": "string"},
                "notes": {"type": "array", "items": {"type": "string"}},
                "format": {"type": "string", "enum": ["ssc", "4ls"]},
                "ballots": {"type": "array", "items": {"type": "object"}},
                "actions": {"type": "array", "items": {"type": "object"}},
                "votes_per_person": {"type": "integer"},
            },
            "required": ["sprint", "notes"],
        },
    },
]


def classify_feedback(notes: list[str], fmt: str = "ssc") -> dict[str, Any]:
    """Classify feedback notes into SSC or 4Ls buckets."""
    if not isinstance(notes, list):
        raise ValueError("notes must be a list")
    f = fmt.strip().lower()
    if f not in ("ssc", "4ls"):
        raise ValueError("format must be 'ssc' or '4ls'")

    bucket_names = _SSC_BUCKETS if f == "ssc" else _4LS_BUCKETS
    kw_map = _SSC_KEYWORDS if f == "ssc" else _4LS_KEYWORDS
    buckets: dict[str, list[str]] = {b: [] for b in bucket_names}

    for raw in notes:
        text = str(raw).strip()
        if not text:
            continue
        tm = _TAG_RE.match(text)
        chosen = ""
        body = text
        if tm:
            tag = tm.group(1).strip().lower().replace(" ", "_").replace("-", "_")
            if tag in buckets:
                chosen = tag
                body = tm.group(2).strip()
        if not chosen:
            low = body.lower()
            for bucket in bucket_names:
                if any(kw in low for kw in kw_map[bucket]):
                    chosen = bucket
                    break
        if not chosen:
            chosen = "start" if f == "ssc" else "lacked"
        buckets[chosen].append(body)

    counts = {k: len(v) for k, v in buckets.items()}
    return {"format": f, "total_notes": sum(counts.values()), "counts": counts, "buckets": buckets}


def tally_dot_votes(ballots: list[dict[str, Any]], votes_per_person: int = 3) -> dict[str, Any]:
    """Tally dot-votes with per-voter cap enforcement and tie detection."""
    if not isinstance(ballots, list):
        raise ValueError("ballots must be a list")
    cap = max(1, int(votes_per_person))
    totals: dict[str, int] = {}
    over_voters: list[str] = []

    for entry in ballots:
        if not isinstance(entry, dict):
            continue
        voter = str(entry.get("voter", "anon")).strip()
        votes = entry.get("votes", [])
        if not isinstance(votes, list):
            continue
        if len(votes) > cap:
            over_voters.append(voter)
        for topic in votes[:cap]:
            t = str(topic).strip()
            if t:
                totals[t] = totals.get(t, 0) + 1

    ranked = sorted(({"topic": k, "votes": v} for k, v in totals.items()), key=lambda x: (-x["votes"], x["topic"]))
    top_votes = ranked[0]["votes"] if ranked else 0
    tied_top = [r["topic"] for r in ranked if r["votes"] == top_votes and top_votes > 0]
    return {
        "votes_per_person": cap,
        "voter_count": len(ballots),
        "total_votes_counted": sum(totals.values()),
        "over_budget_voters": over_voters,
        "has_tie_at_top": len(tied_top) > 1,
        "tied_top_topics": tied_top,
        "ranked": ranked,
    }


def lint_smart_actions(actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit retro action items against SMART criteria."""
    if not isinstance(actions, list):
        raise ValueError("actions must be a list")
    results: list[dict[str, Any]] = []
    valid_count = 0
    for idx, raw in enumerate(actions, start=1):
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title", "")).strip()
        owner = str(raw.get("owner", "")).strip()
        due_date = str(raw.get("due_date", "")).strip()
        measure = str(raw.get("measure", "")).strip()
        issues: list[str] = []
        if len(title) < 6:
            issues.append("not_specific")
        if not owner:
            issues.append("missing_owner")
        if not measure:
            issues.append("missing_measure")
        if not _ISO_DATE_RE.match(due_date):
            issues.append("missing_or_invalid_due_date")
        is_valid = len(issues) == 0
        if is_valid:
            valid_count += 1
        results.append({"index": idx, "title": title, "owner": owner, "due_date": due_date, "measure": measure, "valid": is_valid, "issues": issues})

    score = round((valid_count / len(results)) * 100) if results else 0
    return {
        "total": len(results),
        "valid_count": valid_count,
        "score": score,
        "items": results,
    }


def compute_retro_health(
    notes: list[str],
    actions: list[dict[str, Any]] | None = None,
    fmt: str = "ssc",
) -> dict[str, Any]:
    """Compute positive/friction balance and action hygiene score."""
    cls = classify_feedback(notes, fmt=fmt)
    if fmt == "ssc":
        positive = cls["counts"]["continue"]
        friction = cls["counts"]["stop"]
    else:
        positive = cls["counts"]["liked"] + cls["counts"]["learned"]
        friction = cls["counts"]["lacked"] + cls["counts"]["longed_for"]

    total_pf = max(1, positive + friction)
    pos_ratio = round((positive / total_pf) * 100.0, 1)
    act = lint_smart_actions(actions or [])
    overall = round(pos_ratio * 0.4 + act["score"] * 0.6) if actions else round(pos_ratio)
    grade = "A" if overall >= 85 else ("B" if overall >= 70 else ("C" if overall >= 55 else "D"))
    return {
        "positive_count": positive,
        "friction_count": friction,
        "positive_ratio_pct": pos_ratio,
        "action_score": act["score"],
        "overall_score": overall,
        "grade": grade,
    }


def render_retro_report(
    sprint: str,
    notes: list[str],
    fmt: str = "ssc",
    ballots: list[dict[str, Any]] | None = None,
    actions: list[dict[str, Any]] | None = None,
    votes_per_person: int = 3,
) -> dict[str, Any]:
    """Render a crisp bilingual EN/ZH Markdown sprint retro report."""
    if not sprint.strip():
        raise ValueError("sprint must be non-empty")
    cls = classify_feedback(notes, fmt=fmt)
    tally = tally_dot_votes(ballots or [], votes_per_person=votes_per_person) if ballots else None
    act = lint_smart_actions(actions or [])
    health = compute_retro_health(notes, actions=actions, fmt=fmt)

    lines: list[str] = [
        f"# Sprint Retrospective: {sprint.strip()} / {sprint.strip()} 迭代复盘",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Format | `{fmt.upper()}` |",
        f"| Total Notes | {cls['total_notes']} |",
        f"| Positive / Friction | {health['positive_count']} / {health['friction_count']} ({health['positive_ratio_pct']}%) |",
        f"| SMART Action Score | {act['score']}/100 |",
        f"| Health Grade | **Grade {health['grade']} ({health['overall_score']}/100)** |",
        "",
        "## Feedback Summary / 反馈汇总",
    ]
    for bucket, entries in cls["buckets"].items():
        lines.append(f"### `{bucket}` ({len(entries)})")
        if entries:
            lines.extend(f"- {e}" for e in entries)
        else:
            lines.append("- —")

    if tally and tally["ranked"]:
        lines.extend(["", "## Dot-Vote Priority / 点票优先级", "| Topic | Votes |", "| --- | --- |"])
        for row in tally["ranked"]:
            lines.append(f"| {row['topic']} | {row['votes']} |")

    lines.extend(["", "## SMART Action Items / 改进项清单"])
    if act["items"]:
        lines.extend(["| # | Owner | Due Date | Action | Measure | Valid |", "| --- | --- | --- | --- | --- | --- |"])
        for it in act["items"]:
            flag = "yes" if it["valid"] else f"no ({', '.join(it['issues'])})"
            lines.append(f"| {it['index']} | {it['owner'] or 'TBD'} | {it['due_date'] or 'TBD'} | {it['title']} | {it['measure'] or 'TBD'} | {flag} |")
    else:
        lines.append("- No action items recorded.")

    return {
        "markdown": "\n".join(lines) + "\n",
        "feedback": cls,
        "votes": tally,
        "actions": act,
        "health": health,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "classify_feedback":
            result = classify_feedback(payload["notes"], str(payload.get("format", "ssc")))
        elif name == "tally_dot_votes":
            result = tally_dot_votes(payload["ballots"], int(payload.get("votes_per_person", 3)))
        elif name == "lint_smart_actions":
            result = lint_smart_actions(payload["actions"])
        elif name == "compute_retro_health":
            result = compute_retro_health(payload["notes"], payload.get("actions"), str(payload.get("format", "ssc")))
        elif name == "render_retro_report":
            result = render_retro_report(
                sprint=payload["sprint"],
                notes=payload["notes"],
                fmt=str(payload.get("format", "ssc")),
                ballots=payload.get("ballots"),
                actions=payload.get("actions"),
                votes_per_person=int(payload.get("votes_per_person", 3)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Agile sprint retrospective facilitator skill")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
