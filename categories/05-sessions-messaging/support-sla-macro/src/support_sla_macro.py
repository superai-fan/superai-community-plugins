"""Support SLA Macro: severity/tier escalation notices, promise-safety checks, credits, and EN/ZH parity."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-support-sla-macro"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_escalation_notice",
        "description": "Generate promise-safe EN and ZH customer escalation notice drafts tailored to severity and tier.",
        "parameters": {
            "type": "object",
            "properties": {
                "severity": {"type": "string", "enum": ["sev1", "sev2", "sev3", "sev4"], "description": "Incident severity."},
                "tier": {"type": "string", "enum": ["enterprise", "pro", "standard"], "description": "Customer tier."},
                "ticket_id": {"type": "string", "description": "Incident or ticket reference ID."},
                "impact": {"type": "string", "description": "Brief customer-facing impact description."},
                "status": {"type": "string", "enum": ["investigating", "identified", "mitigating", "resolved"], "description": "Lifecycle status."},
            },
            "required": ["severity", "impact"],
        },
    },
    {
        "name": "check_promise_safety",
        "description": "Flag risky over-promising guarantees, unapproved refund statements, or blame phrases in drafts.",
        "parameters": {
            "type": "object",
            "properties": {"draft_text": {"type": "string", "description": "Outbound draft text (EN/ZH)."}},
            "required": ["draft_text"],
        },
    },
    {
        "name": "evaluate_compensation_flag",
        "description": "Evaluate downtime duration against tier SLA thresholds to flag internal credit-review eligibility.",
        "parameters": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": ["enterprise", "pro", "standard"], "description": "Customer tier."},
                "downtime_min": {"type": "number", "description": "Measured outage duration in minutes."},
            },
            "required": ["tier", "downtime_min"],
        },
    },
    {
        "name": "check_bilingual_parity",
        "description": "Verify that EN and ZH escalation drafts preserve matching ticket IDs, severity, and numeric values.",
        "parameters": {
            "type": "object",
            "properties": {
                "en_text": {"type": "string", "description": "English draft text."},
                "zh_text": {"type": "string", "description": "Chinese draft text."},
            },
            "required": ["en_text", "zh_text"],
        },
    },
    {
        "name": "render_escalation_packet",
        "description": "Generate bilingual drafts plus promise-safety, credit-flag, and parity checks in Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "severity": {"type": "string", "enum": ["sev1", "sev2", "sev3", "sev4"]},
                "tier": {"type": "string", "enum": ["enterprise", "pro", "standard"]},
                "ticket_id": {"type": "string"},
                "impact": {"type": "string"},
                "downtime_min": {"type": "number"},
                "status": {"type": "string"},
                "format": {"type": "string", "enum": ["markdown", "json"]},
            },
            "required": ["severity", "impact"],
        },
    },
]

_UPDATE_INTERVAL_MIN = {"sev1": 30, "sev2": 60, "sev3": 240, "sev4": 1440}
_TIER_SLA_MIN = {"enterprise": 43.2, "pro": 86.4, "standard": 216.0}
_STATUS_ZH = {
    "investigating": "排查中",
    "identified": "已定位原因",
    "mitigating": "恢复缓解中",
    "resolved": "已恢复",
}
_RISK_PHRASES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "absolute_guarantee",
        re.compile(r"(?:\b(?:never\s+happen\s+again|100%\s+guaranteed|guarantee\s+zero|impossible\s+to\s+recur)\b|保证永远不再|绝不会再发生|100%保证)", re.IGNORECASE),
        "Replace absolute guarantees with specific preventive actions and monitoring.",
    ),
    (
        "unauthorized_refund",
        re.compile(r"(?:\b(?:full\s+refund\s+approved|will\s+refund\s+your|guaranteed\s+service\s+credit|we\s+will\s+compensate\s+you)\b|承诺全额退款|保证赔付|已批准退款)", re.IGNORECASE),
        "Route compensation through internal credit review instead of making direct promises.",
    ),
    (
        "root_cause_speculation",
        re.compile(r"(?:\b(?:probably\s+because|must\s+be\s+our\s+vendor|someone\s+pushed\s+a\s+bad)\b|应该是供应商|大概是因为|某同事改错)", re.IGNORECASE),
        "Share confirmed facts only; defer root cause details until post-incident review.",
    ),
]
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_TICKET_RE = re.compile(r"\b[A-Z]{2,5}-\d+\b")
_SEV_RE = re.compile(r"\bsev[1-4]\b", re.IGNORECASE)


def generate_escalation_notice(
    severity: str,
    impact: str,
    tier: str = "standard",
    ticket_id: str = "INC-001",
    status: str = "investigating",
) -> dict[str, Any]:
    sev = str(severity or "").strip().lower()
    if sev not in _UPDATE_INTERVAL_MIN:
        raise ValueError("severity must be sev1, sev2, sev3, or sev4.")
    t_key = str(tier or "standard").strip().lower()
    if t_key not in _TIER_SLA_MIN:
        raise ValueError("tier must be enterprise, pro, or standard.")
    st = str(status or "investigating").strip().lower()
    if st not in _STATUS_ZH:
        st = "investigating"
    tid = str(ticket_id or "INC-001").strip().upper()
    imp = str(impact or "").strip()
    if not imp:
        raise ValueError("impact must be non-empty.")

    cadence = _UPDATE_INTERVAL_MIN[sev]
    en_draft = (
        f"[{tid} | {sev.upper()} | {st.upper()}] We sincerely apologize for the disruption involving {imp}. "
        f"Our on-call engineering team is actively working on recovery for your {t_key} account. "
        f"We will share the next confirmed update within {cadence} minutes."
    )
    zh_draft = (
        f"[{tid} | {sev.upper()} | {_STATUS_ZH[st]}] 对于 {imp} 造成的不便我们深表歉意。"
        f"我们的值班工程团队正在全力推进您的 {t_key} 账户恢复工作。"
        f"我们将在 {cadence} 分钟内同步下一次确认进展。"
    )
    return {
        "ticket_id": tid,
        "severity": sev,
        "tier": t_key,
        "status": st,
        "next_update_min": cadence,
        "en_draft": en_draft,
        "zh_draft": zh_draft,
    }


def check_promise_safety(draft_text: str) -> dict[str, Any]:
    if not isinstance(draft_text, str) or not draft_text.strip():
        raise ValueError("draft_text must be a non-empty string.")
    flags: list[dict[str, str]] = []
    for code, pat, guidance in _RISK_PHRASES:
        m = pat.search(draft_text)
        if m:
            flags.append({"code": code, "matched": m.group(0), "guidance": guidance})
    return {"safe": len(flags) == 0, "flag_count": len(flags), "flags": flags}


def evaluate_compensation_flag(tier: str, downtime_min: float) -> dict[str, Any]:
    t_key = str(tier or "").strip().lower()
    if t_key not in _TIER_SLA_MIN:
        raise ValueError("tier must be enterprise, pro, or standard.")
    down = max(0.0, float(downtime_min))
    budget = _TIER_SLA_MIN[t_key]
    breached = down > budget
    if not breached:
        pct = 0
    elif down >= budget * 4:
        pct = 25
    elif down >= budget * 2:
        pct = 15
    else:
        pct = 10
    return {
        "tier": t_key,
        "downtime_min": round(down, 1),
        "monthly_sla_budget_min": budget,
        "sla_breached": breached,
        "credit_review_required": breached,
        "suggested_credit_pct": pct,
        "note": "Internal billing review required before communicating any credit.",
    }


def check_bilingual_parity(en_text: str, zh_text: str) -> dict[str, Any]:
    if not isinstance(en_text, str) or not isinstance(zh_text, str):
        raise ValueError("en_text and zh_text must be strings.")
    en_nums = sorted(set(_NUM_RE.findall(en_text)))
    zh_nums = sorted(set(_NUM_RE.findall(zh_text)))
    en_tids = sorted(set(_TICKET_RE.findall(en_text.upper())))
    zh_tids = sorted(set(_TICKET_RE.findall(zh_text.upper())))
    en_sevs = sorted({s.upper() for s in _SEV_RE.findall(en_text)})
    zh_sevs = sorted({s.upper() for s in _SEV_RE.findall(zh_text)})

    mismatches: list[str] = []
    if en_tids != zh_tids:
        mismatches.append("ticket_id_mismatch")
    if en_sevs != zh_sevs:
        mismatches.append("severity_mismatch")
    if en_nums != zh_nums:
        mismatches.append("numeric_value_mismatch")
    return {
        "in_parity": len(mismatches) == 0,
        "mismatches": mismatches,
        "en_tokens": {"tickets": en_tids, "severities": en_sevs, "numbers": en_nums},
        "zh_tokens": {"tickets": zh_tids, "severities": zh_sevs, "numbers": zh_nums},
    }


def render_escalation_packet(
    severity: str,
    impact: str,
    tier: str = "standard",
    ticket_id: str = "INC-001",
    downtime_min: float = 0.0,
    status: str = "investigating",
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    notice = generate_escalation_notice(severity, impact, tier=tier, ticket_id=ticket_id, status=status)
    safety = check_promise_safety(notice["en_draft"] + "\n" + notice["zh_draft"])
    parity = check_bilingual_parity(notice["en_draft"], notice["zh_draft"])
    comp = evaluate_compensation_flag(tier, downtime_min)
    payload = {"notice": notice, "promise_safety": safety, "parity": parity, "compensation": comp}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        f"# Escalation Packet: {notice['ticket_id']} ({notice['severity'].upper()})",
        "",
        f"- **Promise Safe**: `{safety['safe']}` | **EN/ZH Parity**: `{parity['in_parity']}`",
        f"- **Credit Review Flag**: `{comp['credit_review_required']}` (downtime {comp['downtime_min']}m / budget {comp['monthly_sla_budget_min']}m)",
        "",
        "## English Draft",
        "",
        notice["en_draft"],
        "",
        "## 中文草稿",
        "",
        notice["zh_draft"],
    ]
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "generate_escalation_notice":
            res = generate_escalation_notice(
                params.get("severity", ""), params.get("impact", ""),
                params.get("tier", "standard"), params.get("ticket_id", "INC-001"),
                params.get("status", "investigating"),
            )
        elif name == "check_promise_safety":
            res = check_promise_safety(params.get("draft_text", ""))
        elif name == "evaluate_compensation_flag":
            res = evaluate_compensation_flag(params.get("tier", "standard"), float(params.get("downtime_min", 0.0)))
        elif name == "check_bilingual_parity":
            res = check_bilingual_parity(params.get("en_text", ""), params.get("zh_text", ""))
        elif name == "render_escalation_packet":
            res = render_escalation_packet(
                params.get("severity", ""), params.get("impact", ""),
                params.get("tier", "standard"), params.get("ticket_id", "INC-001"),
                float(params.get("downtime_min", 0.0)), params.get("status", "investigating"),
                params.get("format", "markdown"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Support SLA Macro CLI")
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
