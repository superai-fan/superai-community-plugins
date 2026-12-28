"""Pure-stdlib conversation-to-handoff brief synthesizer and completeness scorer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-handoff-brief-gen"

_AUDIENCE_NOTES: dict[str, str] = {
    "engineering": "Focus on current system state, decisions made, constraints, and concrete next engineering actions.",
    "support": "Highlight customer impact, promised follow-ups, open questions, and escalation boundaries.",
    "incident": "Prioritize timeline, active risks, mitigation decisions, owner handoff, and recovery criteria.",
    "executive": "Emphasize overall goal, key decisions, major risks, and unresolved blockers requiring alignment.",
}

_SECTION_WEIGHTS: dict[str, int] = {
    "goal": 18,
    "current_state": 18,
    "completed_decisions": 15,
    "next_actions": 19,
    "open_questions": 10,
    "constraints": 10,
    "risks": 10,
}

_SPEAKER_RE = re.compile(
    r"^\s*(?:\[(?P<ts>[^\]]+)\]\s*)?(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})\s*[:：]\s*(?P<text>.+?)\s*$"
)
_OWNER_RE = re.compile(
    r"@(?P<m>[A-Za-z\u4e00-\u9fff0-9_.-]{2,20})|\b(?P<en>[A-Z][a-zA-Z0-9_-]{1,18})\s+(?:will|to|should|needs?\s+to|owns?)\b|(?:请|由|安排)\s*(?P<zh>[\u4e00-\u9fff]{2,4}?)(?=\s*(?:今天|明天|本周|下周)?\s*(?:负责|跟进|处理|完成|确认|提交|推进))"
)
_DATE_RE = re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b(?:today|tomorrow|eod|eow|monday|tuesday|wednesday|thursday|friday)\b|今天|明天|后天|本周内|下周[一二三四五日天]?", re.IGNORECASE)
_NON_OWNERS = {
    "we", "they", "this", "that", "next", "team", "someone", "need", "needs", "must",
    "should", "please", "action", "goal", "status", "note", "update", "risk",
}

_GOAL_SIGNALS = (
    "goal is", "goal:", "objective:", "objective is", "trying to", "we aim to", "purpose:",
    "target is", "mission:", "目标", "目的", "希望实现", "主要任务",
)
_STATE_SIGNALS = (
    "currently", "current state", "status:", "right now", "so far", "in progress",
    "draining", "partially", "completed", "pending", "at the moment", "standing by",
    "目前", "当前状态", "当前进展", "进展", "已完成", "进行中", "暂未", "恢复中",
)
_DECISION_SIGNALS = (
    "decided", "decision:", "agreed", "approved", "confirmed", "aligned on",
    "we will adopt", "paused rollout", "rolled back", "signed off",
    "决定", "已定", "同意", "确认", "拍板", "达成一致", "采用", "暂停发布", "回滚",
)
_CONSTRAINT_SIGNALS = (
    "must not", "cannot ", "can't ", "do not ", "don't ", "freeze", "constraint",
    "requirement", "sla", "budget", "limit", "deadline", "no downtime", "read-only",
    "约束", "限制", "不能", "必须", "禁止", "冻结", "前提", "红线", "只读", "预算",
)
_ACTION_SIGNALS = (
    "next step", "action:", "action item", "todo", "will ", "need to", "needs to",
    "should ", "please ", "follow up", "owner:", "assign ", "verify ", "monitor ",
    "下一步", "待办", "行动项", "负责", "跟进", "请", "需要", "完成", "排查", "验证", "监控",
)
_RISK_SIGNALS = (
    "risk", "blocker", "blocked", "warning", "concern", "impact", "outage",
    "degraded", "failure", "regression", "timeout", "vulnerability", "at risk",
    "风险", "阻塞", "卡住", "隐患", "影响", "故障", "降级", "超时", "回归", "异常",
)
_QUESTION_SIGNALS = (
    "open question", "tbd", "to be confirmed", "unclear", "need to confirm",
    "待确认", "待定", "未确定", "是否", "请问", "不确定",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_handoff_brief",
        "description": "Extract a structured 7-section handoff brief from a transcript or messages array.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "audience": {"type": "string", "enum": list(_AUDIENCE_NOTES.keys())},
                "reference_date": {"type": "string"},
            },
        },
    },
    {
        "name": "score_brief_completeness",
        "description": "Score a handoff brief for section coverage, owner clarity, and missing items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brief": {"type": "object"},
            },
            "required": ["brief"],
        },
    },
    {
        "name": "diff_handoff_briefs",
        "description": "Compare two handoff briefs to track added and resolved decisions, actions, risks, and questions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "previous_brief": {"type": "object"},
                "current_brief": {"type": "object"},
            },
            "required": ["previous_brief", "current_brief"],
        },
    },
    {
        "name": "render_handoff_brief",
        "description": "Render a structured handoff brief as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brief": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
            },
            "required": ["brief"],
        },
    },
    {
        "name": "generate_escalation_summary",
        "description": "Create a concise escalation packet with risks, open questions, timeline, and immediate actions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                "reason": {"type": "string"},
            },
        },
    },
]


def _normalize_entries(transcript: str | None, messages: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    if messages is not None:
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list of objects")
        for idx, msg in enumerate(messages, start=1):
            if not isinstance(msg, dict):
                raise ValueError("each message must be an object")
            speaker = str(msg.get("speaker") or msg.get("role") or "Unknown").strip()
            text = str(msg.get("content", "")).strip()
            ts = str(msg.get("timestamp", "")).strip()
            if not text:
                continue
            for seg in re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+(?=[A-Z])", text):
                part = seg.strip()
                if part:
                    entries.append({"line": idx, "speaker": speaker, "timestamp": ts, "text": part})
        if not entries:
            raise ValueError("messages contained no readable text")
        return entries

    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("Provide either non-empty transcript text or messages list")

    current_speaker = "Unknown"
    current_ts = ""
    for idx, raw in enumerate(transcript.splitlines(), start=1):
        line = re.sub(r"^[-*•]\s+", "", raw.strip())
        if not line:
            continue
        m = _SPEAKER_RE.match(line)
        if m and m.group("speaker").lower() not in ("goal", "status", "note", "risk", "decision", "action", "constraint", "objective"):
            current_speaker = m.group("speaker").strip()
            current_ts = (m.group("ts") or "").strip()
            body = m.group("text").strip()
        else:
            body = line
        for seg in re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+(?=[A-Z])", body):
            part = seg.strip()
            if part:
                entries.append({"line": idx, "speaker": current_speaker, "timestamp": current_ts, "text": part})
    if not entries:
        raise ValueError("transcript contained no readable entries")
    return entries


def _dedupe_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        key = re.sub(r"\s+", " ", item["text"].strip().lower())
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _detect_owner(text: str) -> str | None:
    m = _OWNER_RE.search(text)
    if not m:
        return None
    cand = (m.group("m") or m.group("en") or m.group("zh") or "").strip()
    if cand and cand.lower() not in _NON_OWNERS:
        return cand
    return None


def _detect_due(text: str) -> str | None:
    m = _DATE_RE.search(text)
    return m.group(0) if m else None


def score_brief_completeness(brief: dict[str, Any]) -> dict[str, Any]:
    """Evaluate handoff brief completeness and highlight actionable gaps."""
    if not isinstance(brief, dict):
        raise ValueError("brief must be an object")
    score = 0
    present: list[str] = []
    missing: list[str] = []
    gaps: list[str] = []
    recs: list[str] = []

    for section, weight in _SECTION_WEIGHTS.items():
        val = brief.get(section)
        has_content = bool(val) if not isinstance(val, str) else bool(val.strip())
        if has_content:
            score += weight
            present.append(section)
        else:
            missing.append(section)
            recs.append(f"Add '{section}' details before handing off.")

    actions = brief.get("next_actions", [])
    if isinstance(actions, list) and actions:
        unowned = sum(1 for a in actions if isinstance(a, dict) and not a.get("owner"))
        if unowned > 0:
            penalty = min(8, unowned * 3)
            score -= penalty
            gaps.append(f"{unowned}_unassigned_next_action(s)")
            recs.append("Assign an explicit owner to every next action item.")
        no_due = sum(1 for a in actions if isinstance(a, dict) and not a.get("due_hint"))
        if no_due == len(actions):
            gaps.append("all_next_actions_missing_due_hint")
            recs.append("Include target timestamps or due hints on priority actions.")

    score = max(0, min(100, score))
    grade = "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 65 else "D" if score >= 50 else "F"
    return {
        "score": score,
        "grade": grade,
        "ready_for_handoff": score >= 70 and "goal" in present and "next_actions" in present,
        "present_sections": present,
        "missing_sections": missing,
        "quality_gaps": gaps,
        "recommendations": recs,
    }


def build_handoff_brief(
    transcript: str | None = None,
    messages: list[dict[str, Any]] | None = None,
    title: str = "Shift Handoff Brief",
    audience: str = "engineering",
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Synthesize a structured 7-section handoff brief from conversation turns."""
    if audience not in _AUDIENCE_NOTES:
        raise ValueError(f"Unknown audience '{audience}'; expected one of {list(_AUDIENCE_NOTES.keys())}")
    entries = _normalize_entries(transcript, messages)

    participants: list[str] = []
    seen_p: set[str] = set()
    goal_items: list[dict[str, Any]] = []
    state_items: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []
    constraints: list[dict[str, Any]] = []
    open_questions: list[dict[str, Any]] = []
    next_actions: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []
    timeline: list[dict[str, str]] = []

    for entry in entries:
        text = entry["text"]
        low = text.lower()
        spk = entry["speaker"]
        if spk != "Unknown" and spk not in seen_p:
            seen_p.add(spk)
            participants.append(spk)
        if entry["timestamp"]:
            timeline.append({"timestamp": entry["timestamp"], "speaker": spk, "text": text[:120]})

        base = {"text": text, "speaker": spk, "line": entry["line"], "timestamp": entry["timestamp"]}
        if any(s in low or s in text for s in _GOAL_SIGNALS):
            goal_items.append(base)
        if any(s in low or s in text for s in _STATE_SIGNALS):
            state_items.append(base)
        if any(s in low or s in text for s in _DECISION_SIGNALS):
            decisions.append(base)
        if any(s in low or s in text for s in _CONSTRAINT_SIGNALS):
            constraints.append(base)
        if any(s in low or s in text for s in _RISK_SIGNALS):
            risks.append(base)
        if text.endswith("?") or text.endswith("？") or any(s in low or s in text for s in _QUESTION_SIGNALS):
            open_questions.append(base)
        if any(s in low or s in text for s in _ACTION_SIGNALS) and not (text.endswith("?") or text.endswith("？")):
            owner = _detect_owner(text)
            next_actions.append({
                **base,
                "owner": owner,
                "due_hint": _detect_due(text),
            })

    if not goal_items and entries:
        first_line = entries[0]["text"]
        if len(first_line) >= 12 and not first_line.endswith("?"):
            goal_items.append({"text": first_line, "speaker": entries[0]["speaker"], "line": entries[0]["line"], "timestamp": entries[0]["timestamp"], "inferred": True})

    brief: dict[str, Any] = {
        "title": title,
        "audience": audience,
        "audience_note": _AUDIENCE_NOTES[audience],
        "reference_date": reference_date,
        "participants": participants,
        "turn_count": len(entries),
        "goal": _dedupe_items(goal_items)[:3],
        "current_state": _dedupe_items(state_items)[-5:],
        "completed_decisions": _dedupe_items(decisions),
        "constraints": _dedupe_items(constraints),
        "open_questions": _dedupe_items(open_questions),
        "next_actions": _dedupe_items(next_actions),
        "risks": _dedupe_items(risks),
        "timeline": timeline[:10],
    }
    brief["completeness"] = score_brief_completeness(brief)
    return brief


def _text_set(items: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(items, list):
        for item in items:
            raw = item.get("text", "") if isinstance(item, dict) else str(item)
            norm = re.sub(r"\s+", " ", raw.strip().lower())
            if norm:
                out[norm] = item
    return out


def diff_handoff_briefs(previous_brief: dict[str, Any], current_brief: dict[str, Any]) -> dict[str, Any]:
    """Compare two handoff briefs to report delta across decisions, actions, questions, and risks."""
    if not isinstance(previous_brief, dict) or not isinstance(current_brief, dict):
        raise ValueError("previous_brief and current_brief must be objects")
    deltas: dict[str, dict[str, list[Any]]] = {}
    for section in ("completed_decisions", "next_actions", "open_questions", "risks", "constraints"):
        prev_map = _text_set(previous_brief.get(section, []))
        curr_map = _text_set(current_brief.get(section, []))
        added = [curr_map[k] for k in curr_map if k not in prev_map]
        resolved = [prev_map[k] for k in prev_map if k not in curr_map]
        deltas[section] = {"added": added, "resolved_or_removed": resolved}

    prev_state = set(_text_set(previous_brief.get("current_state", [])).keys())
    curr_state = set(_text_set(current_brief.get("current_state", [])).keys())
    prev_score = int(previous_brief.get("completeness", {}).get("score", score_brief_completeness(previous_brief)["score"]))
    curr_score = int(current_brief.get("completeness", {}).get("score", score_brief_completeness(current_brief)["score"]))
    return {
        "current_state_changed": prev_state != curr_state,
        "completeness_delta": curr_score - prev_score,
        "previous_score": prev_score,
        "current_score": curr_score,
        "deltas": deltas,
    }


def render_handoff_brief(brief: dict[str, Any], fmt: str = "markdown") -> dict[str, Any]:
    """Render a handoff brief dict as Markdown or JSON."""
    if not isinstance(brief, dict):
        raise ValueError("brief must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps(brief, ensure_ascii=False, indent=2)}

    comp = brief.get("completeness") or score_brief_completeness(brief)
    lines = [
        f"# {brief.get('title', 'Shift Handoff Brief')}",
        f"- **Audience**: {brief.get('audience', 'engineering')} | **Completeness**: {comp['score']}/100 (Grade **{comp['grade']}**)",
    ]
    if brief.get("participants"):
        lines.append(f"- **Participants**: {', '.join(brief['participants'])}")
    if brief.get("reference_date"):
        lines.append(f"- **Reference Date**: {brief['reference_date']}")
    if brief.get("audience_note"):
        lines.append(f"> {brief['audience_note']}")

    headings = (
        ("Goal", "goal"),
        ("Current State", "current_state"),
        ("Completed Decisions", "completed_decisions"),
        ("Constraints", "constraints"),
        ("Next Actions", "next_actions"),
        ("Open Questions", "open_questions"),
        ("Risks & Blockers", "risks"),
    )
    for title, key in headings:
        lines.append("")
        lines.append(f"## {title}")
        items = brief.get(key, [])
        if not items:
            lines.append("- _None recorded._")
            continue
        for item in items:
            if isinstance(item, dict):
                text = item.get("text", "")
                if key == "next_actions":
                    owner = f"@{item['owner']}" if item.get("owner") else "**Unassigned**"
                    due = f" | due: {item['due_hint']}" if item.get("due_hint") else ""
                    lines.append(f"- [ ] {text} — {owner}{due}")
                else:
                    spk = f" ({item['speaker']})" if item.get("speaker") and item["speaker"] != "Unknown" else ""
                    lines.append(f"- {text}{spk}")
            else:
                lines.append(f"- {item}")

    if comp.get("recommendations"):
        lines.append("")
        lines.append("## Handoff Recommendations")
        for rec in comp["recommendations"]:
            lines.append(f"- {rec}")

    return {"format": "markdown", "rendered": "\n".join(lines)}


def generate_escalation_summary(
    transcript: str | None = None,
    messages: list[dict[str, Any]] | None = None,
    severity: str = "medium",
    reason: str = "",
) -> dict[str, Any]:
    """Generate a concise escalation packet from a conversation."""
    if severity not in ("low", "medium", "high", "critical"):
        raise ValueError("severity must be one of low, medium, high, critical")
    brief = build_handoff_brief(transcript=transcript, messages=messages, title="Escalation Summary", audience="incident")
    effective_reason = reason.strip() if reason.strip() else (
        brief["risks"][0]["text"] if brief["risks"] else "Escalated for specialist review."
    )
    return {
        "severity": severity,
        "reason": effective_reason,
        "participants": brief["participants"],
        "goal": brief["goal"],
        "current_state": brief["current_state"],
        "risks": brief["risks"],
        "open_questions": brief["open_questions"],
        "immediate_actions": brief["next_actions"][:5],
        "timeline": brief["timeline"],
        "completeness_score": brief["completeness"]["score"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "build_handoff_brief":
            result = build_handoff_brief(
                transcript=payload.get("transcript"),
                messages=payload.get("messages"),
                title=str(payload.get("title", "Shift Handoff Brief")),
                audience=str(payload.get("audience", "engineering")),
                reference_date=payload.get("reference_date"),
            )
        elif name == "score_brief_completeness":
            result = score_brief_completeness(payload["brief"])
        elif name == "diff_handoff_briefs":
            result = diff_handoff_briefs(payload["previous_brief"], payload["current_brief"])
        elif name == "render_handoff_brief":
            result = render_handoff_brief(payload["brief"], str(payload.get("fmt", "markdown")))
        elif name == "generate_escalation_summary":
            result = generate_escalation_summary(
                transcript=payload.get("transcript"),
                messages=payload.get("messages"),
                severity=str(payload.get("severity", "medium")),
                reason=str(payload.get("reason", "")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Conversation handoff brief generator")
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
