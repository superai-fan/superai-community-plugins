"""Customer Churn QA: churn-signal extractor, risk scorer, account ranker, and save-play planner."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-customer-churn-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_churn_signals",
        "description": "Extract competitor, budget, adoption, sponsor-change, reliability, and cancellation signals from transcripts.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Support or call transcript text."},
                "competitors": {"type": "array", "description": "Optional known competitor names to match."},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "score_account_churn_risk",
        "description": "Compute 0-100 churn risk score and tier incorporating positive retention/expansion offsets.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Account transcript text."},
                "competitors": {"type": "array", "description": "Optional competitor names."},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "recommend_save_plays",
        "description": "Generate prioritized retention save-play actions tailored to detected churn drivers.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Account transcript text."},
                "competitors": {"type": "array", "description": "Optional competitor names."},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "batch_rank_accounts",
        "description": "Score and rank multiple customer accounts by churn risk urgency.",
        "parameters": {
            "type": "object",
            "properties": {
                "accounts": {"type": "array", "description": "List of dicts with account_id and transcript."},
                "competitors": {"type": "array", "description": "Optional competitor names."},
            },
            "required": ["accounts"],
        },
    },
    {
        "name": "render_churn_report",
        "description": "Render Markdown or JSON churn-risk briefing with signals and recommended save plays.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Account transcript."},
                "account_id": {"type": "string", "description": "Optional account identifier."},
                "competitors": {"type": "array", "description": "Optional competitor names."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["transcript"],
        },
    },
]

_SIGNAL_RULES: list[tuple[str, re.Pattern[str], float, str, str]] = [
    (
        "explicit_cancel_intent",
        re.compile(r"(?:\b(?:not\s+renewing|cancel(?:ing|lation)?|non[\s-]?renewal|terminate\s+contract|sunset\s+the\s+tool|offboard)\b|不续约|打算退订|取消订阅|终止合同|准备下线)", re.IGNORECASE),
        38.0,
        "high",
        "Trigger executive outreach within 24h and propose a scoped renewal bridge or pause option.",
    ),
    (
        "competitor_evaluation",
        re.compile(r"(?:\b(?:evaluating\s+alternatives|looking\s+at\s+competitors|poc\s+with|migrat(?:e|ing)\s+to|switching\s+to|rfp)\b|评估竞品|看替代方案|考虑迁移|对比其他)", re.IGNORECASE),
        26.0,
        "high",
        "Run a side-by-side value and migration-cost review focusing on differentiators and TCO.",
    ),
    (
        "budget_cut",
        re.compile(r"(?:\b(?:budget\s+cut|budget\s+freeze|cost\s+cutting|tight\s+budget|too\s+expensive|downsize\s+seats|headcount\s+reduction)\b|预算削减|砍预算|降本|太贵|缩减席位|冻结采购)", re.IGNORECASE),
        22.0,
        "medium",
        "Offer right-sized tier, annual prepay discount, or usage-based plan aligned to realized ROI.",
    ),
    (
        "adoption_drop",
        re.compile(r"(?:\b(?:low\s+adoption|usage\s+dropped|hardly\s+use|nobody\s+logs\s+in|shelfware|team\s+stopped\s+using)\b|活跃度下降|没人用|使用率低|停用了|吃灰)", re.IGNORECASE),
        20.0,
        "medium",
        "Schedule a targeted re-onboarding workshop and activate 1-2 quick-win workflows.",
    ),
    (
        "sponsor_change",
        re.compile(r"(?:\b(?:champion\s+left|sponsor\s+left|new\s+vp|new\s+cto|reorg|acquired|leadership\s+change)\b|负责人离职|推动者换人|架构调整|新领导|被收购)", re.IGNORECASE),
        20.0,
        "medium",
        "Re-establish executive alignment with a 1-page ROI brief delivered to the incoming sponsor.",
    ),
    (
        "reliability_frustration",
        re.compile(r"(?:\b(?:repeated\s+outages|chronic\s+bugs|missing\s+sla|unacceptable\s+downtime|support\s+too\s+slow)\b|频繁宕机|反复出问题|响应太慢|未达SLA)", re.IGNORECASE),
        18.0,
        "medium",
        "Assign a technical escalation lead, share RCA remediation dates, and track SLA recovery weekly.",
    ),
]
_POSITIVE_RE = re.compile(r"(?:\b(?:expand(?:ing)?\s+seats|multi[\s-]?year|love\s+the\s+product|happy\s+to\s+renew|great\s+roi|refer\s+another)\b|增购席位|续签多年|准备续约|效果很好|愿意推荐)", re.IGNORECASE)


def extract_churn_signals(transcript: str, competitors: list[str] | None = None) -> dict[str, Any]:
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string.")
    signals: list[dict[str, Any]] = []
    for category, pattern, weight, priority, play in _SIGNAL_RULES:
        m = pattern.search(transcript)
        if not m:
            continue
        start = max(0, m.start() - 25)
        end = min(len(transcript), m.end() + 50)
        signals.append({
            "category": category,
            "cue": m.group(0),
            "weight": weight,
            "priority": priority,
            "excerpt": transcript[start:end].replace("\n", " ").strip(),
            "save_play": play,
        })

    comp_hits: list[str] = []
    low = transcript.lower()
    for raw in (competitors or []):
        name = str(raw).strip()
        if name and name.lower() in low:
            comp_hits.append(name)
    if comp_hits and not any(s["category"] == "competitor_evaluation" for s in signals):
        signals.append({
            "category": "competitor_mention",
            "cue": ", ".join(comp_hits),
            "weight": 18.0,
            "priority": "medium",
            "excerpt": f"Mentioned competitor(s): {', '.join(comp_hits)}",
            "save_play": "Brief CS owner on competitive battlecard and confirm evaluation criteria.",
        })

    pos_hits = _POSITIVE_RE.findall(transcript)
    return {
        "signal_count": len(signals),
        "categories": [s["category"] for s in signals],
        "competitor_hits": comp_hits,
        "positive_offset_hits": len(pos_hits),
        "signals": signals,
    }


def score_account_churn_risk(transcript: str, competitors: list[str] | None = None) -> dict[str, Any]:
    info = extract_churn_signals(transcript, competitors=competitors)
    raw = sum(s["weight"] for s in info["signals"]) - (info["positive_offset_hits"] * 12.0)
    score = round(max(0.0, min(100.0, raw)), 1)
    if score >= 65 or "explicit_cancel_intent" in info["categories"]:
        tier = "critical" if score >= 70 else "high"
    elif score >= 40:
        tier = "high"
    elif score >= 18:
        tier = "medium"
    else:
        tier = "low"
    return {
        "risk_score": score,
        "risk_tier": tier,
        "signal_count": info["signal_count"],
        "categories": info["categories"],
        "competitor_hits": info["competitor_hits"],
        "positive_offset_hits": info["positive_offset_hits"],
    }


def recommend_save_plays(transcript: str, competitors: list[str] | None = None) -> dict[str, Any]:
    info = extract_churn_signals(transcript, competitors=competitors)
    plays = [
        {"driver": s["category"], "priority": s["priority"], "action": s["save_play"]}
        for s in sorted(info["signals"], key=lambda x: -x["weight"])
    ]
    if not plays:
        plays.append({"driver": "healthy_account", "priority": "low", "action": "Continue standard QBR cadence and explore expansion opportunities."})
    return {"play_count": len(plays), "plays": plays}


def batch_rank_accounts(accounts: list[dict[str, Any]], competitors: list[str] | None = None) -> dict[str, Any]:
    if not isinstance(accounts, list) or not accounts:
        raise ValueError("accounts must be a non-empty list.")
    ranked: list[dict[str, Any]] = []
    for idx, raw in enumerate(accounts, start=1):
        if not isinstance(raw, dict):
            continue
        aid = str(raw.get("account_id") or raw.get("id") or f"ACC-{idx}").strip()
        text = str(raw.get("transcript") or raw.get("notes") or "")
        sc = score_account_churn_risk(text, competitors=competitors)
        ranked.append({"account_id": aid, **sc})
    ranked.sort(key=lambda a: (-a["risk_score"], a["account_id"]))
    at_risk = sum(1 for a in ranked if a["risk_tier"] in {"high", "critical"})
    return {"account_count": len(ranked), "at_risk_count": at_risk, "accounts": ranked}


def render_churn_report(
    transcript: str,
    account_id: str = "ACCOUNT",
    competitors: list[str] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    score = score_account_churn_risk(transcript, competitors=competitors)
    sigs = extract_churn_signals(transcript, competitors=competitors)
    plays = recommend_save_plays(transcript, competitors=competitors)
    payload = {"account_id": account_id, "risk": score, "signals": sigs, "plays": plays}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        f"# Churn Risk Briefing: {account_id}",
        "",
        f"- **Risk Tier**: `{score['risk_tier'].upper()}` (score {score['risk_score']})",
        f"- **Signals Detected**: {score['signal_count']}",
    ]
    if score["competitor_hits"]:
        lines.append(f"- **Competitors Mentioned**: {', '.join(score['competitor_hits'])}")
    lines.extend(["", "## Recommended Save Plays", ""])
    for p in plays["plays"]:
        lines.append(f"- [{p['priority'].upper()}] `{p['driver']}`: {p['action']}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_churn_signals":
            res = extract_churn_signals(params.get("transcript", ""), params.get("competitors"))
        elif name == "score_account_churn_risk":
            res = score_account_churn_risk(params.get("transcript", ""), params.get("competitors"))
        elif name == "recommend_save_plays":
            res = recommend_save_plays(params.get("transcript", ""), params.get("competitors"))
        elif name == "batch_rank_accounts":
            res = batch_rank_accounts(params.get("accounts", []), params.get("competitors"))
        elif name == "render_churn_report":
            res = render_churn_report(params.get("transcript", ""), params.get("account_id", "ACCOUNT"), params.get("competitors"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Customer Churn QA CLI")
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
