"""Pure-stdlib SMTP DSN and RFC 3463 bounce status code classifier and triage kit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-smtp-bounce-triage"

_ENHANCED_RE = re.compile(r"\b([245])\.(\d{1,3})\.(\d{1,3})\b")
_BASIC_RE = re.compile(r"\b([245]\d{2})\b")

_ACTION_GUIDE: dict[str, str] = {
    "hard_user_unknown": "Suppress recipient permanently and remove invalid address from mailing list.",
    "dns_domain_error": "Verify recipient domain spelling and MX records; suppress after confirmation.",
    "mailbox_full": "Treat as soft bounce, back off retries, and suppress only after repeated failures.",
    "rate_limited": "Throttle sending rate per recipient domain and retry with exponential jitter.",
    "auth_block": "Audit SPF, DKIM, and DMARC alignment records before resuming delivery.",
    "policy_block": "Review sender reputation, blocklist status, and recipient policy requirements.",
    "content_rejected": "Inspect message formatting, attachment types, and link hygiene.",
    "network_transient": "Retry later with exponential backoff; monitor relay availability.",
    "success": "No action required.",
    "unknown": "Inspect full remote diagnostic message and relay logs manually.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_smtp_code",
        "description": "Classify an SMTP basic (4xx/5xx) or RFC 3463 enhanced (4.x.x/5.x.x) status code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "diagnostic": {"type": "string"},
            },
            "required": ["code"],
        },
    },
    {
        "name": "parse_dsn_message",
        "description": "Parse a plain-text RFC 3464 DSN message and classify every recipient bounce entry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dsn_text": {"type": "string"},
            },
            "required": ["dsn_text"],
        },
    },
    {
        "name": "evaluate_suppression",
        "description": "Evaluate recipient suppression decision from bounce history and soft-bounce threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "recipient": {"type": "string"},
                "events": {"type": "array", "items": {"type": "object"}},
                "soft_bounce_limit": {"type": "integer"},
            },
            "required": ["recipient", "events"],
        },
    },
    {
        "name": "compute_bounce_metrics",
        "description": "Compute hard/soft bounce rates, category counts, and deliverability health verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_sent": {"type": "integer"},
                "bounces": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["total_sent", "bounces"],
        },
    },
    {
        "name": "recommend_sender_actions",
        "description": "Generate prioritized remediation actions from a batch of SMTP bounce events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bounces": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["bounces"],
        },
    },
]


def _extract_codes(raw_code: str, diagnostic: str) -> tuple[str | None, str | None]:
    combined = f"{raw_code} {diagnostic}".strip()
    enh_match = _ENHANCED_RE.search(combined)
    basic_match = _BASIC_RE.search(combined)
    enhanced = enh_match.group(0) if enh_match else None
    basic = basic_match.group(1) if basic_match else None
    return basic, enhanced


def classify_smtp_code(code: str, diagnostic: str = "") -> dict[str, Any]:
    """Classify an SMTP basic or enhanced RFC 3463 code with diagnostic context."""
    raw = str(code or "").strip()
    diag = str(diagnostic or "").strip()
    if not raw and not diag:
        raise ValueError("Provide a non-empty SMTP code or diagnostic string")

    basic, enhanced = _extract_codes(raw, diag)
    if not basic and not enhanced:
        raise ValueError(f"Could not parse an SMTP status code from {raw!r}")

    diag_l = diag.lower()
    cls = enhanced[0] if enhanced else (basic[0] if basic else "")
    subj = int(enhanced.split(".")[1]) if enhanced else None
    detail = int(enhanced.split(".")[2]) if enhanced else None

    if cls == "2":
        category, bounce_type, suppress, retry = "success", "none", False, False
    elif enhanced in ("5.7.26", "5.7.27", "5.7.23", "5.7.25") or any(k in diag_l for k in ("dmarc", "dkim", "spf", "unauthenticated")):
        category = "auth_block"
        bounce_type = "hard" if cls == "5" else "soft"
        suppress = False
        retry = cls == "4"
    elif enhanced in ("4.7.0", "4.7.1", "4.2.1", "4.4.5") and any(k in diag_l for k in ("rate", "throttl", "too many", "limit", "try again")):
        category, bounce_type, suppress, retry = "rate_limited", "soft", False, True
    elif any(k in diag_l for k in ("rate limit", "too many connections", "throttl", "exceeded rate")):
        category, bounce_type, suppress, retry = "rate_limited", "soft", False, cls == "4"
    elif (subj == 2 and detail == 2) or "mailbox full" in diag_l or "over quota" in diag_l or "quota exceeded" in diag_l:
        category, bounce_type, suppress, retry = "mailbox_full", "soft", False, True
    elif enhanced in ("5.1.1", "5.1.10", "5.1.6", "5.1.0", "5.2.1") or any(k in diag_l for k in ("user unknown", "no such user", "does not exist", "recipient rejected", "mailbox unavailable")):
        category = "hard_user_unknown"
        bounce_type = "hard" if cls == "5" else "soft"
        suppress = cls == "5"
        retry = cls == "4"
    elif enhanced in ("5.1.2", "5.1.3", "5.4.4", "4.4.4") or any(k in diag_l for k in ("bad destination host", "domain not found", "no mx", "host not found")):
        category = "dns_domain_error"
        bounce_type = "hard" if cls == "5" else "soft"
        suppress = cls == "5"
        retry = cls == "4"
    elif subj == 6 or any(k in diag_l for k in ("spam", "content rejected", "blocked content", "attachment", "message size")):
        category = "content_rejected"
        bounce_type = "hard" if cls == "5" else "soft"
        suppress = False
        retry = cls == "4"
    elif subj == 7 or any(k in diag_l for k in ("policy", "blocklist", "blacklist", "denied", "relay access")):
        category = "policy_block"
        bounce_type = "hard" if cls == "5" else "soft"
        suppress = False
        retry = cls == "4"
    elif subj == 4 or cls == "4":
        category, bounce_type, suppress, retry = "network_transient", "soft", False, True
    elif cls == "5":
        category, bounce_type, suppress, retry = "unknown", "hard", True, False
    else:
        category, bounce_type, suppress, retry = "unknown", "soft", False, False

    return {
        "basic_code": basic,
        "enhanced_code": enhanced,
        "smtp_class": cls,
        "category": category,
        "bounce_type": bounce_type,
        "suppress_immediately": suppress,
        "retry_recommended": retry,
        "recommended_action": _ACTION_GUIDE[category],
        "diagnostic": diag,
    }


def parse_dsn_message(dsn_text: str) -> dict[str, Any]:
    """Parse RFC 3464 Delivery Status Notification plain-text blocks."""
    if not isinstance(dsn_text, str) or not dsn_text.strip():
        raise ValueError("dsn_text must be a non-empty string")
    blocks = re.split(r"\r?\n\s*\r?\n", dsn_text.strip())
    global_meta: dict[str, str] = {}
    recipients: list[dict[str, Any]] = []

    for block in blocks:
        fields: dict[str, str] = {}
        last_key: str | None = None
        for line in block.splitlines():
            if line.startswith((" ", "\t")) and last_key:
                fields[last_key] += " " + line.strip()
                continue
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            key = k.strip().lower()
            fields[key] = v.strip()
            last_key = key

        if "reporting-mta" in fields and "final-recipient" not in fields:
            global_meta["reporting_mta"] = fields["reporting-mta"]
            if "arrival-date" in fields:
                global_meta["arrival_date"] = fields["arrival-date"]
            continue

        if "final-recipient" in fields or "status" in fields:
            raw_recip = fields.get("final-recipient", fields.get("original-recipient", ""))
            recip_addr = raw_recip.split(";", 1)[-1].strip().lower() if ";" in raw_recip else raw_recip.strip().lower()
            status_val = fields.get("status", "")
            diag_val = fields.get("diagnostic-code", "")
            if ";" in diag_val:
                diag_val = diag_val.split(";", 1)[-1].strip()
            classified = classify_smtp_code(status_val or diag_val, diag_val) if (status_val or diag_val) else {
                "category": "unknown",
                "bounce_type": "soft",
                "suppress_immediately": False,
            }
            recipients.append({
                "recipient": recip_addr,
                "action": fields.get("action", "failed").lower(),
                "status": status_val,
                "remote_mta": fields.get("remote-mta", ""),
                "diagnostic": diag_val,
                "classification": classified,
            })

    return {
        "metadata": global_meta,
        "recipient_count": len(recipients),
        "recipients": recipients,
    }


def evaluate_suppression(
    recipient: str,
    events: list[dict[str, Any]],
    soft_bounce_limit: int = 3,
) -> dict[str, Any]:
    """Decide whether a recipient should stay active, be deferred, or be suppressed."""
    addr = str(recipient or "").strip().lower()
    if not addr:
        raise ValueError("recipient must be a non-empty address")
    if not isinstance(events, list):
        raise ValueError("events must be a list of bounce objects")
    if soft_bounce_limit < 1:
        raise ValueError("soft_bounce_limit must be >= 1")

    hard_count = 0
    soft_count = 0
    immediate_suppress = False
    reasons: list[str] = []
    categories: list[str] = []

    for ev in events:
        if not isinstance(ev, dict):
            continue
        cls = classify_smtp_code(str(ev.get("code", "")), str(ev.get("diagnostic", "")))
        categories.append(cls["category"])
        if cls["bounce_type"] == "hard":
            hard_count += 1
            if cls["suppress_immediately"]:
                immediate_suppress = True
                reasons.append(f"Hard bounce ({cls['enhanced_code'] or cls['basic_code']}: {cls['category']})")
        elif cls["bounce_type"] == "soft":
            soft_count += 1

    if immediate_suppress:
        decision = "suppress_permanently"
    elif soft_count >= soft_bounce_limit:
        decision = "suppress_permanently"
        reasons.append(f"Soft bounce count {soft_count} reached limit {soft_bounce_limit}")
    elif hard_count > 0:
        decision = "temp_defer"
        reasons.append("Sender-side hard rejection (auth/policy/content); fix sender config before suppressing recipient")
    elif soft_count > 0:
        decision = "temp_defer"
        reasons.append(f"{soft_count}/{soft_bounce_limit} soft bounces recorded; retry with backoff")
    else:
        decision = "keep_active"
        reasons.append("No actionable bounces recorded")

    return {
        "recipient": addr,
        "decision": decision,
        "hard_bounces": hard_count,
        "soft_bounces": soft_count,
        "categories": sorted(set(categories)),
        "reasons": reasons,
    }


def compute_bounce_metrics(total_sent: int, bounces: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute bounce rates, category distribution, and deliverability health verdict."""
    if int(total_sent) < 0:
        raise ValueError("total_sent cannot be negative")
    if not isinstance(bounces, list):
        raise ValueError("bounces must be a list of bounce objects")

    hard = soft = 0
    categories: dict[str, int] = {}
    for ev in bounces:
        if not isinstance(ev, dict):
            continue
        cls = classify_smtp_code(str(ev.get("code", "")), str(ev.get("diagnostic", "")))
        if cls["bounce_type"] == "hard":
            hard += 1
        elif cls["bounce_type"] == "soft":
            soft += 1
        cat = cls["category"]
        categories[cat] = categories.get(cat, 0) + 1

    total_bounces = hard + soft
    denom = max(1, int(total_sent))
    total_rate = round((total_bounces / denom) * 100.0, 2) if total_sent > 0 else 0.0
    hard_rate = round((hard / denom) * 100.0, 2) if total_sent > 0 else 0.0
    soft_rate = round((soft / denom) * 100.0, 2) if total_sent > 0 else 0.0

    if hard_rate >= 2.0 or total_rate >= 5.0:
        health = "critical"
    elif hard_rate >= 1.0 or total_rate >= 2.0:
        health = "warn"
    else:
        health = "healthy"

    return {
        "total_sent": int(total_sent),
        "total_bounces": total_bounces,
        "hard_bounces": hard,
        "soft_bounces": soft,
        "total_bounce_rate_pct": total_rate,
        "hard_bounce_rate_pct": hard_rate,
        "soft_bounce_rate_pct": soft_rate,
        "category_counts": dict(sorted(categories.items(), key=lambda kv: (-kv[1], kv[0]))),
        "deliverability_health": health,
    }


def recommend_sender_actions(bounces: list[dict[str, Any]]) -> dict[str, Any]:
    """Produce prioritized operator remediation actions from classified bounces."""
    if not isinstance(bounces, list):
        raise ValueError("bounces must be a list of bounce objects")
    counts: dict[str, int] = {}
    for ev in bounces:
        if not isinstance(ev, dict):
            continue
        cls = classify_smtp_code(str(ev.get("code", "")), str(ev.get("diagnostic", "")))
        cat = cls["category"]
        if cat != "success":
            counts[cat] = counts.get(cat, 0) + 1

    priority_rank = {
        "auth_block": 1,
        "policy_block": 2,
        "hard_user_unknown": 3,
        "dns_domain_error": 4,
        "content_rejected": 5,
        "rate_limited": 6,
        "mailbox_full": 7,
        "network_transient": 8,
        "unknown": 9,
    }
    actions = [
        {
            "priority": idx + 1,
            "category": cat,
            "count": cnt,
            "action": _ACTION_GUIDE.get(cat, _ACTION_GUIDE["unknown"]),
        }
        for idx, (cat, cnt) in enumerate(sorted(counts.items(), key=lambda kv: (priority_rank.get(kv[0], 9), -kv[1])))
    ]
    return {"total_analyzed": len(bounces), "action_count": len(actions), "actions": actions}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "classify_smtp_code":
            res = classify_smtp_code(args["code"], str(args.get("diagnostic", "")))
        elif tool_name == "parse_dsn_message":
            res = parse_dsn_message(args["dsn_text"])
        elif tool_name == "evaluate_suppression":
            res = evaluate_suppression(args["recipient"], args["events"], int(args.get("soft_bounce_limit", 3)))
        elif tool_name == "compute_bounce_metrics":
            res = compute_bounce_metrics(int(args["total_sent"]), args["bounces"])
        elif tool_name == "recommend_sender_actions":
            res = recommend_sender_actions(args["bounces"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SMTP bounce and DSN status code triage")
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
