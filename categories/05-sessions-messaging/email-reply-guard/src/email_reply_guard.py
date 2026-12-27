"""Email Reply Guard: pre-send checker for placeholders, attachments, tone, reply-all, and length."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-email-reply-guard"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_placeholders",
        "description": "Detect leftover template placeholders such as {{var}}, [INSERT ...], TBD, or FIXME tokens.",
        "parameters": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "Optional subject line."},
                "body": {"type": "string", "description": "Message body text."},
            },
            "required": ["body"],
        },
    },
    {
        "name": "check_attachments",
        "description": "Detect bilingual attachment cues when attachment_count is zero.",
        "parameters": {
            "type": "object",
            "properties": {
                "body": {"type": "string", "description": "Message body text."},
                "attachment_count": {"type": "integer", "description": "Number of attached files (default 0)."},
            },
            "required": ["body"],
        },
    },
    {
        "name": "check_tone_and_length",
        "description": "Audit outbound text for risky/hostile tone, shouting caps, exclamation bursts, and length limits.",
        "parameters": {
            "type": "object",
            "properties": {
                "body": {"type": "string", "description": "Message body text."},
                "max_chars": {"type": "integer", "description": "Maximum allowed character count (default 2500)."},
            },
            "required": ["body"],
        },
    },
    {
        "name": "check_recipient_safety",
        "description": "Flag large reply-all CC lists, external domain mixing, and missing email addresses.",
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "array", "description": "Primary recipients."},
                "cc": {"type": "array", "description": "CC recipients."},
                "internal_domains": {"type": "array", "description": "Optional list of internal domains."},
                "reply_all": {"type": "boolean", "description": "Whether the send is a reply-all."},
                "cc_warn_threshold": {"type": "integer", "description": "CC count warning threshold (default 5)."},
            },
        },
    },
    {
        "name": "run_preflight_guard",
        "description": "Run all pre-send checks and return send/review/block verdict with structured issues.",
        "parameters": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "Optional subject."},
                "body": {"type": "string", "description": "Message body."},
                "attachment_count": {"type": "integer", "description": "Attached file count (default 0)."},
                "to": {"type": "array", "description": "Primary recipients."},
                "cc": {"type": "array", "description": "CC recipients."},
                "internal_domains": {"type": "array", "description": "Internal domain list."},
                "reply_all": {"type": "boolean", "description": "Reply-all flag."},
                "max_chars": {"type": "integer", "description": "Max length limit (default 2500)."},
                "format": {"type": "string", "enum": ["json", "markdown"], "description": "Output format."},
            },
            "required": ["body"],
        },
    },
]

_PLACEHOLDER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("mustache_var", re.compile(r"\{\{[^}]{1,48}\}\}")),
    ("bracket_insert", re.compile(r"\[(?:INSERT|REPLACE|FILL|NAME|DATE|LINK|COMPANY|TBD|TODO)[^\]]*\]", re.IGNORECASE)),
    ("angle_placeholder", re.compile(r"<(?:TODO|TBD|NAME|INSERT|REPLACE)[^>]*>", re.IGNORECASE)),
    ("todo_marker", re.compile(r"\b(?:TBD|FIXME|XXX|LOREM\s+IPSUM)\b", re.IGNORECASE)),
)
_ATTACH_RE = re.compile(
    r"(?:\b(?:attached|attachment|attaching|see\s+attached|find\s+attached|enclosed|i(?:'ve|\s+have)\s+attached|sending\s+over\s+the\s+(?:pdf|deck|file|report|doc|spreadsheet))\b|附件|附上|随信附|详见附件|已附|见附件)",
    re.IGNORECASE,
)
_NO_ATTACH_RE = re.compile(r"(?:\b(?:no\s+attachment|without\s+attachment|forgot\s+no)\b|无附件|无需附件)", re.IGNORECASE)
_HOSTILE_RE = re.compile(
    r"(?:\b(?:ridiculous|incompetent|stupid|idiotic|pathetic|as\s+per\s+my\s+last\s+email|you\s+failed\s+to|completely\s+unacceptable|obviously\s+you|waste\s+of\s+time)\b|太离谱|愚蠢|无能|浪费时间|早就说过了|简直不可理喻)",
    re.IGNORECASE,
)
_URGENCY_RE = re.compile(r"(?:\b(?:ASAP|URGENT|IMMEDIATELY|RIGHT\s+NOW|CRITICAL\s+DEADLINE)\b|十万火急|立刻马上|立即回复)", re.IGNORECASE)
_ALL_CAPS_WORD_RE = re.compile(r"\b[A-Z]{4,}\b")
_IGNORE_CAPS = {"ASAP", "HTTP", "HTML", "JSON", "YAML", "REST", "GRPC", "TODO", "FIXME", "SLA", "SLO", "KPI", "PDF", "CSV"}


def check_placeholders(body: str, subject: str = "") -> dict[str, Any]:
    if not isinstance(body, str) or not isinstance(subject, str):
        raise ValueError("subject and body must be strings.")
    combined = f"{subject}\n{body}" if subject else body
    hits: list[dict[str, str]] = []
    for kind, pattern in _PLACEHOLDER_PATTERNS:
        for match in pattern.findall(combined):
            hits.append({"kind": kind, "token": match})
    return {"has_placeholders": bool(hits), "count": len(hits), "placeholders": hits}


def check_attachments(body: str, attachment_count: int = 0) -> dict[str, Any]:
    if not isinstance(body, str):
        raise ValueError("body must be a string.")
    count = max(0, int(attachment_count))
    cue_match = _ATTACH_RE.search(body)
    negated = bool(_NO_ATTACH_RE.search(body))
    missing = bool(cue_match and not negated and count == 0)
    return {
        "attachment_cue_found": bool(cue_match and not negated),
        "cue_phrase": cue_match.group(0) if cue_match else None,
        "attachment_count": count,
        "missing_attachment": missing,
    }


def check_tone_and_length(body: str, max_chars: int = 2500) -> dict[str, Any]:
    if not isinstance(body, str):
        raise ValueError("body must be a string.")
    char_len = len(body.strip())
    limit = max(20, int(max_chars))
    hostile = _HOSTILE_RE.findall(body)
    urgent = _URGENCY_RE.findall(body)
    caps_words = [w for w in _ALL_CAPS_WORD_RE.findall(body) if w not in _IGNORE_CAPS]
    exclam_count = body.count("!") + body.count("！")
    too_long = char_len > limit
    flags: list[str] = []
    if hostile:
        flags.append("risky_hostile_tone")
    if len(caps_words) >= 3:
        flags.append("excessive_all_caps")
    if exclam_count >= 4:
        flags.append("exclamation_burst")
    if urgent:
        flags.append("high_urgency_pressure")
    if too_long:
        flags.append("exceeds_max_length")
    return {
        "char_len": char_len,
        "max_chars": limit,
        "too_long": too_long,
        "hostile_phrases": hostile[:5],
        "urgency_phrases": urgent[:5],
        "caps_word_count": len(caps_words),
        "exclamation_count": exclam_count,
        "flags": flags,
    }


def _domain_of(addr: str) -> str:
    return addr.split("@", 1)[1].strip().lower() if "@" in addr else ""


def check_recipient_safety(
    to: list[str] | None = None,
    cc: list[str] | None = None,
    internal_domains: list[str] | None = None,
    reply_all: bool = False,
    cc_warn_threshold: int = 5,
) -> dict[str, Any]:
    to_list = [str(x).strip() for x in (to or []) if str(x).strip()]
    cc_list = [str(x).strip() for x in (cc or []) if str(x).strip()]
    internal = {str(d).strip().lower() for d in (internal_domains or []) if str(d).strip()}
    all_addrs = to_list + cc_list
    domains = sorted({d for a in all_addrs if (d := _domain_of(a))})
    external = [a for a in all_addrs if internal and _domain_of(a) not in internal]
    warnings: list[str] = []
    if reply_all and len(cc_list) >= max(1, int(cc_warn_threshold)):
        warnings.append("large_reply_all_audience")
    elif len(cc_list) >= max(1, int(cc_warn_threshold)):
        warnings.append("large_cc_list")
    if external and internal and len(external) < len(all_addrs):
        warnings.append("mixed_internal_external_domains")
    if reply_all and external:
        warnings.append("reply_all_includes_external")
    return {
        "to_count": len(to_list),
        "cc_count": len(cc_list),
        "domains": domains,
        "external_recipients": external,
        "reply_all": bool(reply_all),
        "warnings": warnings,
    }


def run_preflight_guard(
    body: str,
    subject: str = "",
    attachment_count: int = 0,
    to: list[str] | None = None,
    cc: list[str] | None = None,
    internal_domains: list[str] | None = None,
    reply_all: bool = False,
    max_chars: int = 2500,
    output_format: str = "json",
) -> dict[str, Any]:
    fmt = str(output_format or "json").strip().lower()
    if fmt not in {"json", "markdown"}:
        raise ValueError("format must be 'json' or 'markdown'.")

    ph = check_placeholders(body, subject=subject)
    att = check_attachments(body, attachment_count=attachment_count)
    tone = check_tone_and_length(body, max_chars=max_chars)
    recip = check_recipient_safety(to=to, cc=cc, internal_domains=internal_domains, reply_all=reply_all)

    issues: list[dict[str, str]] = []
    if ph["has_placeholders"]:
        issues.append({"severity": "block", "code": "leftover_placeholder", "detail": f"Found {ph['count']} placeholder token(s)."})
    if att["missing_attachment"]:
        issues.append({"severity": "block", "code": "missing_attachment", "detail": f"Body mentions '{att['cue_phrase']}' with 0 attachments."})
    if "risky_hostile_tone" in tone["flags"]:
        issues.append({"severity": "block", "code": "risky_hostile_tone", "detail": "Hostile phrasing detected."})
    for flag in tone["flags"]:
        if flag != "risky_hostile_tone":
            issues.append({"severity": "warn", "code": flag, "detail": f"Tone/length check flagged {flag}."})
    for warn in recip["warnings"]:
        issues.append({"severity": "warn", "code": warn, "detail": f"Recipient safety flagged {warn}."})

    if any(i["severity"] == "block" for i in issues):
        verdict = "block"
    elif issues:
        verdict = "review"
    else:
        verdict = "send"

    result = {
        "verdict": verdict,
        "issue_count": len(issues),
        "issues": issues,
        "checks": {"placeholders": ph, "attachments": att, "tone": tone, "recipients": recip},
    }
    if fmt == "json":
        return result
    lines = ["# Outbound Reply Preflight Report", "", f"- **Verdict**: `{verdict.upper()}`", f"- **Issues**: {len(issues)}", ""]
    for i in issues:
        lines.append(f"- [{i['severity'].upper()}] `{i['code']}`: {i['detail']}")
    return {"format": "markdown", "verdict": verdict, "markdown": "\n".join(lines), "summary": result}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "check_placeholders":
            res = check_placeholders(params.get("body", ""), params.get("subject", ""))
        elif name == "check_attachments":
            res = check_attachments(params.get("body", ""), int(params.get("attachment_count", 0)))
        elif name == "check_tone_and_length":
            res = check_tone_and_length(params.get("body", ""), int(params.get("max_chars", 2500)))
        elif name == "check_recipient_safety":
            res = check_recipient_safety(
                params.get("to"), params.get("cc"), params.get("internal_domains"),
                bool(params.get("reply_all", False)), int(params.get("cc_warn_threshold", 5)),
            )
        elif name == "run_preflight_guard":
            res = run_preflight_guard(
                body=params.get("body", ""), subject=params.get("subject", ""),
                attachment_count=int(params.get("attachment_count", 0)),
                to=params.get("to"), cc=params.get("cc"), internal_domains=params.get("internal_domains"),
                reply_all=bool(params.get("reply_all", False)), max_chars=int(params.get("max_chars", 2500)),
                output_format=params.get("format", "json"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Email Reply Guard CLI")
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
