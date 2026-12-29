"""RFC Debate Tally: stakeholder stances (+1/0/-1/concern), objections, quorum, and consensus verdicts."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rfc-debate-tally"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_stakeholder_stances",
        "description": "Map each stakeholder's latest stance (+1/support, 0/neutral, -1/oppose, concern) from RFC comments.",
        "parameters": {
            "type": "object",
            "properties": {"comments": {"type": "array", "description": "Comment dicts (author, text, optional stance, resolved)."}},
            "required": ["comments"],
        },
    },
    {
        "name": "extract_unresolved_objections",
        "description": "Extract open -1/oppose objections and unresolved concern items from RFC review threads.",
        "parameters": {
            "type": "object",
            "properties": {"comments": {"type": "array", "description": "RFC comment dicts."}},
            "required": ["comments"],
        },
    },
    {
        "name": "evaluate_quorum_verdict",
        "description": "Evaluate quorum, required approvers, objections, and final RFC verdict.",
        "parameters": {
            "type": "object",
            "properties": {
                "comments": {"type": "array", "description": "RFC comment dicts."},
                "quorum_min": {"type": "integer", "description": "Minimum distinct voters required (default 3)."},
                "required_approvers": {"type": "array", "description": "Optional list of mandatory approver names."},
            },
            "required": ["comments"],
        },
    },
    {
        "name": "tally_rfc_thread",
        "description": "Run complete stance mapping, objection tracking, and quorum verdict analysis on an RFC thread.",
        "parameters": {
            "type": "object",
            "properties": {
                "comments": {"type": "array", "description": "RFC comment dicts."},
                "quorum_min": {"type": "integer", "description": "Minimum voters (default 3)."},
                "required_approvers": {"type": "array", "description": "Mandatory approver names."},
            },
            "required": ["comments"],
        },
    },
    {
        "name": "render_rfc_tally_report",
        "description": "Render Markdown or JSON RFC consensus tally report.",
        "parameters": {
            "type": "object",
            "properties": {
                "comments": {"type": "array", "description": "RFC comment dicts."},
                "quorum_min": {"type": "integer", "description": "Minimum voters (default 3)."},
                "required_approvers": {"type": "array", "description": "Mandatory approver names."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["comments"],
        },
    },
]

_OPPOSE_RE = re.compile(r"(?:(?<!\w)-1(?!\w)|\b(?:oppose|object|veto|reject|nack|blocking|block\s*:|cannot\s+approve)\b|反对|否决|不赞成|阻塞)", re.IGNORECASE)
_CONCERN_RE = re.compile(r"(?:\b(?:concern|caveat|hesitat\w*|worried|risk\s*:|minor\s+objection|conditional)\b|顾虑|担心|保留意见|风险|有条件)", re.IGNORECASE)
_SUPPORT_RE = re.compile(r"(?:(?<!\w)\+1(?!\w)|\b(?:lgtm|support|approve[d]?|agree|ship\s+it|endorse|ack)\b|支持|赞成|同意|通过|没问题)", re.IGNORECASE)
_NEUTRAL_RE = re.compile(r"(?:(?<!\w)0(?!\w)|\b(?:neutral|abstain|no\s+strong\s+opinion|either\s+way|defer)\b|中立|弃权|都可以)", re.IGNORECASE)
_STANCE_MAP = {
    "+1": "support", "support": "support", "approve": "support", "yes": "support",
    "0": "neutral", "neutral": "neutral", "abstain": "neutral",
    "-1": "oppose", "oppose": "oppose", "block": "oppose", "reject": "oppose",
    "concern": "concern",
}


def _detect_stance(raw: dict[str, Any]) -> str:
    explicit = str(raw.get("stance") or "").strip().lower()
    if explicit in _STANCE_MAP:
        return _STANCE_MAP[explicit]
    text = str(raw.get("text") or "").strip()
    if _OPPOSE_RE.search(text):
        return "oppose"
    if _CONCERN_RE.search(text):
        return "concern"
    if _SUPPORT_RE.search(text):
        return "support"
    if _NEUTRAL_RE.search(text):
        return "neutral"
    return "neutral"


def map_stakeholder_stances(comments: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(comments, list) or not comments:
        raise ValueError("comments must be a non-empty list.")
    latest: dict[str, dict[str, Any]] = {}
    changes = 0
    for idx, raw in enumerate(comments, start=1):
        if not isinstance(raw, dict):
            continue
        author = str(raw.get("author") or raw.get("speaker") or f"Reviewer-{idx}").strip()
        text = str(raw.get("text") or "").strip()
        stance = _detect_stance(raw)
        resolved = bool(raw.get("resolved", False))
        key = author.lower()
        if key in latest and latest[key]["stance"] != stance:
            changes += 1
        latest[key] = {
            "author": author,
            "stance": stance,
            "resolved": resolved,
            "turn": idx,
            "excerpt": text[:140],
        }

    if not latest:
        raise ValueError("comments must contain at least one valid object.")
    counts = Counter(v["stance"] for v in latest.values())
    return {
        "voter_count": len(latest),
        "stance_changes": changes,
        "counts": {
            "support": counts["support"],
            "neutral": counts["neutral"],
            "concern": counts["concern"],
            "oppose": counts["oppose"],
        },
        "stakeholders": sorted(latest.values(), key=lambda s: s["author"]),
    }


def extract_unresolved_objections(comments: list[dict[str, Any]]) -> dict[str, Any]:
    mapped = map_stakeholder_stances(comments)
    objections = [s for s in mapped["stakeholders"] if s["stance"] == "oppose" and not s["resolved"]]
    concerns = [s for s in mapped["stakeholders"] if s["stance"] == "concern" and not s["resolved"]]
    return {
        "objection_count": len(objections),
        "concern_count": len(concerns),
        "objections": objections,
        "concerns": concerns,
    }


def evaluate_quorum_verdict(
    comments: list[dict[str, Any]],
    quorum_min: int = 3,
    required_approvers: list[str] | None = None,
) -> dict[str, Any]:
    mapped = map_stakeholder_stances(comments)
    obj = extract_unresolved_objections(comments)
    q_min = max(1, int(quorum_min))
    quorum_met = mapped["voter_count"] >= q_min

    approver_set = {s["author"].lower() for s in mapped["stakeholders"] if s["stance"] == "support"}
    req = [str(r).strip() for r in (required_approvers or []) if str(r).strip()]
    missing_req = [r for r in req if r.lower() not in approver_set]

    c = mapped["counts"]
    approval_ratio = round(c["support"] / max(1, mapped["voter_count"]), 3)
    if obj["objection_count"] > 0:
        verdict = "blocked"
    elif not quorum_met or missing_req:
        verdict = "no_quorum"
    elif obj["concern_count"] > 0 and c["support"] >= c["neutral"]:
        verdict = "approved_with_concerns"
    elif c["support"] > 0 and approval_ratio >= 0.5:
        verdict = "approved"
    else:
        verdict = "no_consensus"

    return {
        "verdict": verdict,
        "quorum_min": q_min,
        "voter_count": mapped["voter_count"],
        "quorum_met": quorum_met,
        "approval_ratio": approval_ratio,
        "missing_required_approvers": missing_req,
        "unresolved_objections": obj["objection_count"],
        "unresolved_concerns": obj["concern_count"],
        "counts": c,
    }


def tally_rfc_thread(
    comments: list[dict[str, Any]],
    quorum_min: int = 3,
    required_approvers: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "stances": map_stakeholder_stances(comments),
        "objections": extract_unresolved_objections(comments),
        "verdict": evaluate_quorum_verdict(comments, quorum_min=quorum_min, required_approvers=required_approvers),
    }


def render_rfc_tally_report(
    comments: list[dict[str, Any]],
    quorum_min: int = 3,
    required_approvers: list[str] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    data = tally_rfc_thread(comments, quorum_min=quorum_min, required_approvers=required_approvers)
    if fmt == "json":
        return {"format": "json", "report": data}
    v = data["verdict"]
    c = v["counts"]
    lines = [
        "# RFC Consensus Tally Report",
        "",
        f"- **Verdict**: `{v['verdict'].upper()}`",
        f"- **Quorum**: {v['voter_count']}/{v['quorum_min']} (met: `{v['quorum_met']}`)",
        f"- **Votes**: Support {c['support']} | Neutral {c['neutral']} | Concern {c['concern']} | Oppose {c['oppose']}",
        "",
        "| Reviewer | Stance | Resolved | Latest Note |",
        "| --- | --- | --- | --- |",
    ]
    for s in data["stances"]["stakeholders"]:
        lines.append(f"| {s['author']} | `{s['stance']}` | {s['resolved']} | {s['excerpt'][:55]} |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": data}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "map_stakeholder_stances":
            res = map_stakeholder_stances(params.get("comments", []))
        elif name == "extract_unresolved_objections":
            res = extract_unresolved_objections(params.get("comments", []))
        elif name == "evaluate_quorum_verdict":
            res = evaluate_quorum_verdict(params.get("comments", []), int(params.get("quorum_min", 3)), params.get("required_approvers"))
        elif name == "tally_rfc_thread":
            res = tally_rfc_thread(params.get("comments", []), int(params.get("quorum_min", 3)), params.get("required_approvers"))
        elif name == "render_rfc_tally_report":
            res = render_rfc_tally_report(params.get("comments", []), int(params.get("quorum_min", 3)), params.get("required_approvers"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RFC Debate Tally CLI")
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
