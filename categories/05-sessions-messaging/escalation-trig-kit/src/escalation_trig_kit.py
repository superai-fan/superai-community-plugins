"""Pure-stdlib support/conversation escalation trigger detector, P1-P4 router, and warm-handoff builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-escalation-trig-kit"

_TRIGGER_RULES: tuple[tuple[str, int, str], ...] = (
    ("legal_regulatory", 45, r"\b(?:lawsuit|legal action|attorney|lawyer|subpoena|gdpr violation|regulator|sue you|compliance breach)\b|法务|律师|起诉|监管|合规投诉"),
    ("urgency_outage", 35, r"\b(?:production outage|system down|all users affected|data loss|sev1|p0|emergency|urgent|critical outage)\b|生产故障|宕机|全员无法使用|数据丢失|紧急|严重故障"),
    ("churn_refund", 28, r"\b(?:cancel my account|full refund|chargeback|switch(?:ing)? provider|churn|terminate contract|speak to (?:a )?manager)\b|退款|退订|注销账号|终止合同|找主管|经理"),
    ("repeat_issue", 22, r"\b(?:third time|second time|again|still broken|already asked|multiple times|reopened|same issue)\b|第三次|第二次|多次反馈|还是不行|反复出现|已经问过"),
    ("frustration", 18, r"\b(?:unacceptable|ridiculous|furious|terrible|worst|frustrated|angry|disappointed|formal complaint)\b|无法接受|太差了|生气|失望|投诉|离谱"),
)
_TIER_BONUS: dict[str, int] = {"enterprise": 15, "pro": 8, "standard": 0, "free": 0}
_QUEUE_MAP: dict[str, dict[str, Any]] = {
    "P1": {"queue": "incident-command", "response_sla_min": 15, "notify": ["oncall_lead", "duty_manager"]},
    "P2": {"queue": "tier2-specialists", "response_sla_min": 60, "notify": ["tier2_lead"]},
    "P3": {"queue": "priority-support", "response_sla_min": 240, "notify": ["queue_owner"]},
    "P4": {"queue": "standard-support", "response_sla_min": 1440, "notify": []},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_escalation_triggers",
        "description": "Score escalation risk across urgency, legal, churn, repeat-issue, and frustration triggers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "route_priority_tier",
        "description": "Route a thread to P1-P4 priority tier, target queue, and response SLA based on triggers and account tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "account_tier": {"type": "string", "enum": list(_TIER_BONUS.keys())},
                "repeat_ticket_count": {"type": "integer"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "triage_thread_queue",
        "description": "Batch-score and sort multiple support threads by escalation risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["threads"],
        },
    },
    {
        "name": "build_warm_handoff_note",
        "description": "Generate a concise warm-handoff note for the receiving specialist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "thread_id": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "account_tier": {"type": "string"},
                "repeat_ticket_count": {"type": "integer"},
            },
            "required": ["thread_id", "messages"],
        },
    },
    {
        "name": "render_escalation_digest",
        "description": "Render a queue triage or warm-handoff object as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["payload"],
        },
    },
]


def _normalize_messages(messages: Any) -> list[dict[str, str]]:
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list of objects")
    out: list[dict[str, str]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        text = str(msg.get("content", "")).strip()
        if text:
            out.append({"role": str(msg.get("role", "user")).strip().lower(), "content": text})
    if not out:
        raise ValueError("messages contained no text")
    return out


def score_escalation_triggers(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect escalation signals in user turns and calculate weighted risk score (0-100)."""
    msgs = _normalize_messages(messages)
    category_scores: dict[str, int] = {}
    hits: list[dict[str, Any]] = []

    for idx, msg in enumerate(msgs):
        if msg["role"] not in ("user", "customer", "client"):
            continue
        text = msg["content"]
        for category, weight, pattern in _TRIGGER_RULES:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                prev = category_scores.get(category, 0)
                category_scores[category] = max(prev, weight)
                hits.append({
                    "turn_index": idx,
                    "category": category,
                    "weight": weight,
                    "matched": match.group(0),
                    "excerpt": text[:120],
                })

    raw_total = sum(category_scores.values())
    if len(category_scores) >= 3:
        raw_total += 10
    score = min(100, raw_total)
    return {
        "escalation_score": score,
        "should_escalate": score >= 40,
        "trigger_count": len(hits),
        "categories_triggered": sorted(category_scores.keys()),
        "category_scores": category_scores,
        "hits": hits,
    }


def route_priority_tier(
    messages: list[dict[str, Any]],
    account_tier: str = "standard",
    repeat_ticket_count: int = 0,
) -> dict[str, Any]:
    """Route a thread to P1-P4 priority tier, target queue, and response SLA."""
    tier_key = account_tier.strip().lower()
    if tier_key not in _TIER_BONUS:
        raise ValueError(f"Unknown account_tier '{account_tier}'; expected one of {list(_TIER_BONUS.keys())}")
    if repeat_ticket_count < 0:
        raise ValueError("repeat_ticket_count must be >= 0")

    scored = score_escalation_triggers(messages)
    repeat_bonus = min(20, repeat_ticket_count * 7)
    adjusted = min(100, scored["escalation_score"] + _TIER_BONUS[tier_key] + repeat_bonus)

    if adjusted >= 75 or "legal_regulatory" in scored["categories_triggered"] and adjusted >= 55:
        priority = "P1"
    elif adjusted >= 50:
        priority = "P2"
    elif adjusted >= 28:
        priority = "P3"
    else:
        priority = "P4"

    routing = _QUEUE_MAP[priority]
    return {
        "priority_tier": priority,
        "base_score": scored["escalation_score"],
        "adjusted_score": adjusted,
        "account_tier": tier_key,
        "repeat_ticket_count": repeat_ticket_count,
        "target_queue": routing["queue"],
        "response_sla_min": routing["response_sla_min"],
        "notify_roles": routing["notify"],
        "categories_triggered": scored["categories_triggered"],
        "should_escalate": priority in ("P1", "P2"),
    }


def triage_thread_queue(threads: list[dict[str, Any]]) -> dict[str, Any]:
    """Score and rank multiple threads by descending escalation priority."""
    if not isinstance(threads, list) or not threads:
        raise ValueError("threads must be a non-empty list of objects")
    ranked: list[dict[str, Any]] = []
    for idx, th in enumerate(threads, start=1):
        if not isinstance(th, dict):
            continue
        tid = str(th.get("thread_id", f"TKT-{idx:03d}"))
        routed = route_priority_tier(
            th.get("messages", []),
            str(th.get("account_tier", "standard")),
            int(th.get("repeat_ticket_count", 0)),
        )
        ranked.append({"thread_id": tid, **routed})

    tier_order = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}
    ranked.sort(key=lambda r: (tier_order[r["priority_tier"]], -r["adjusted_score"], r["thread_id"]))
    p_counts = {p: sum(1 for r in ranked if r["priority_tier"] == p) for p in ("P1", "P2", "P3", "P4")}
    return {
        "thread_count": len(ranked),
        "tier_counts": p_counts,
        "escalate_count": sum(1 for r in ranked if r["should_escalate"]),
        "queue": ranked,
    }


def build_warm_handoff_note(
    thread_id: str,
    messages: list[dict[str, Any]],
    account_tier: str = "standard",
    repeat_ticket_count: int = 0,
) -> dict[str, Any]:
    """Generate a concise warm-handoff brief for a receiving specialist."""
    if not isinstance(thread_id, str) or not thread_id.strip():
        raise ValueError("thread_id must be a non-empty string")
    msgs = _normalize_messages(messages)
    scored = score_escalation_triggers(msgs)
    routed = route_priority_tier(msgs, account_tier=account_tier, repeat_ticket_count=repeat_ticket_count)
    user_msgs = [m["content"] for m in msgs if m["role"] in ("user", "customer", "client")]
    latest_ask = user_msgs[-1][:180] if user_msgs else msgs[-1]["content"][:180]

    opening = (
        "Thank you for your patience — I have reviewed your conversation history and am taking ownership of this immediately."
        if routed["priority_tier"] in ("P1", "P2")
        else "Thanks for reaching out — I have reviewed the previous context so you will not need to repeat yourself."
    )
    return {
        "thread_id": thread_id.strip(),
        "priority_tier": routed["priority_tier"],
        "target_queue": routed["target_queue"],
        "response_sla_min": routed["response_sla_min"],
        "adjusted_score": routed["adjusted_score"],
        "account_tier": routed["account_tier"],
        "categories_triggered": scored["categories_triggered"],
        "matched_phrases": [h["matched"] for h in scored["hits"][:6]],
        "latest_customer_ask": latest_ask,
        "suggested_opening": opening,
        "notify_roles": routed["notify_roles"],
    }


def render_escalation_digest(
    payload: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Escalation Triage Digest",
) -> dict[str, Any]:
    """Render a queue triage or warm-handoff payload as Markdown or JSON."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **payload}, ensure_ascii=False, indent=2)}

    lines = [f"# {title}", ""]
    if "queue" in payload:
        tc = payload.get("tier_counts", {})
        lines.append(f"- **Threads**: {payload.get('thread_count', 0)} | **P1**: {tc.get('P1', 0)} | **P2**: {tc.get('P2', 0)} | **P3**: {tc.get('P3', 0)} | **P4**: {tc.get('P4', 0)}")
        lines.append("")
        lines.append("| Thread | Tier | Score | Queue | SLA (m) | Triggers |")
        lines.append("| --- | --- | ---: | --- | ---: | --- |")
        for row in payload["queue"]:
            trigs = ", ".join(row.get("categories_triggered", [])) or "none"
            lines.append(f"| {row['thread_id']} | {row['priority_tier']} | {row['adjusted_score']} | {row['target_queue']} | {row['response_sla_min']} | {trigs} |")
    else:
        lines.extend([
            f"- **Thread**: `{payload.get('thread_id', '')}` | **Tier**: **{payload.get('priority_tier', '')}** | **Queue**: `{payload.get('target_queue', '')}` (SLA {payload.get('response_sla_min', 0)}m)",
            f"- **Triggers**: {', '.join(payload.get('categories_triggered', [])) or 'none'}",
            f"- **Latest Ask**: {payload.get('latest_customer_ask', '')}",
            f"- **Suggested Opening**: {payload.get('suggested_opening', '')}",
        ])
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "score_escalation_triggers":
            result = score_escalation_triggers(payload["messages"])
        elif name == "route_priority_tier":
            result = route_priority_tier(
                payload["messages"],
                str(payload.get("account_tier", "standard")),
                int(payload.get("repeat_ticket_count", 0)),
            )
        elif name == "triage_thread_queue":
            result = triage_thread_queue(payload["threads"])
        elif name == "build_warm_handoff_note":
            result = build_warm_handoff_note(
                payload["thread_id"],
                payload["messages"],
                str(payload.get("account_tier", "standard")),
                int(payload.get("repeat_ticket_count", 0)),
            )
        elif name == "render_escalation_digest":
            result = render_escalation_digest(
                payload["payload"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Escalation Triage Digest")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Conversation escalation trigger detector and triage router")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
