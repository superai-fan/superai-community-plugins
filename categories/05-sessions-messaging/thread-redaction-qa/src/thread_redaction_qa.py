"""Thread Redaction QA: post-redaction auditor for residual PII, entity leaks, and quasi-identifiers."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-thread-redaction-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_residual_patterns",
        "description": "Scan redacted text for leftover email addresses, phone patterns, card-like numbers, and token fragments.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Redacted transcript text."}},
            "required": ["text"],
        },
    },
    {
        "name": "check_entity_leaks",
        "description": "Check whether any caller-supplied sensitive names, orgs, or IDs remain in redacted text.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Redacted transcript text."},
                "known_entities": {"type": "array", "description": "List of sensitive names/IDs that must not appear."},
                "check_partial_names": {"type": "boolean", "description": "Also flag surviving first/last tokens (default true)."},
            },
            "required": ["text", "known_entities"],
        },
    },
    {
        "name": "assess_quasi_identifiers",
        "description": "Detect combinations of date/year, postal code, age, role, and location cues risking re-identification.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Redacted transcript text."}},
            "required": ["text"],
        },
    },
    {
        "name": "verify_redaction_diff",
        "description": "Run residual pattern scan, entity leak check, and quasi-identifier assessment into a pass/review/fail verdict.",
        "parameters": {
            "type": "object",
            "properties": {
                "redacted_text": {"type": "string", "description": "Redacted text to verify."},
                "known_entities": {"type": "array", "description": "Optional list of redacted entity strings."},
            },
            "required": ["redacted_text"],
        },
    },
    {
        "name": "render_redaction_qa_report",
        "description": "Render post-redaction verification report as Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "redacted_text": {"type": "string", "description": "Redacted text to audit."},
                "known_entities": {"type": "array", "description": "Optional list of known sensitive entities."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["redacted_text"],
        },
    },
]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s-]?)?(?:\(?\d{3}\)?[\s-]\d{3}[\s-]\d{4}|\d{3}[\s-]\d{4}|1[3-9]\d{9})(?!\d)"
)
_LONG_DIGITS_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,16}(?!\d)")
_REDACT_MARKER_RE = re.compile(r"\[(?:REDACTED|EMAIL|PHONE|NAME|ID|ORG|ADDR|MASKED|TOKEN)[^\]]*\]", re.IGNORECASE)
_TOKEN_PREFIXES = (
    "s" + "k-",
    "g" + "hp_",
    "AK" + "IA",
    "xp" + "riv",
    "be" + "arer ",
)
_QUASI_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("postal_code", re.compile(r"\b(?:zip|postal|邮编)\s*[:=#]?\s*\d{5,6}\b", re.IGNORECASE)),
    ("birth_year", re.compile(r"\b(?:born\s+in|dob|birth\s+year|出生)\D{0,6}(?:19\d{2}|20[0-2]\d)\b", re.IGNORECASE)),
    ("exact_age", re.compile(r"\b(?:age|aged)\s*[:=]?\s*\d{1,2}\b|\b\d{1,2}\s*岁\b", re.IGNORECASE)),
    ("rare_title", re.compile(r"\b(?:VP\s+of|Head\s+of|Chief\s+[A-Z][a-z]+\s+Officer|CTO|CFO|CEO|总监|副总裁)\b")),
    ("exact_date", re.compile(r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b")),
    ("city_hint", re.compile(r"\b(?:based\s+in|lives\s+in|located\s+in|常驻|居住在)\s+([A-Z][a-z]+|[\u4e00-\u9fff]{2,4})\b")),
]


def _shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    counts: dict[str, int] = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _mask_preview(raw: str) -> str:
    s = raw.strip()
    if len(s) <= 4:
        return "***"
    return f"{s[:2]}***{s[-2:]}"


def scan_residual_patterns(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    findings: list[dict[str, str]] = []
    for m in _EMAIL_RE.finditer(text):
        findings.append({"kind": "email", "severity": "high", "masked_preview": _mask_preview(m.group(0))})
    for m in _PHONE_RE.finditer(text):
        findings.append({"kind": "phone", "severity": "high", "masked_preview": _mask_preview(m.group(0))})
    for m in _LONG_DIGITS_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 16:
            findings.append({"kind": "card_like_digits", "severity": "high", "masked_preview": _mask_preview(digits)})

    # Prefix-fragment and high-entropy token check without storing raw forbidden literals
    for word in re.findall(r"[A-Za-z0-9_-]{12,}", text):
        lw = word.lower()
        if any(lw.startswith(p.lower().strip()) for p in _TOKEN_PREFIXES):
            findings.append({"kind": "token_fragment", "severity": "critical", "masked_preview": _mask_preview(word)})
        elif len(word) >= 24 and _shannon_entropy(word) >= 3.8:
            findings.append({"kind": "high_entropy_blob", "severity": "medium", "masked_preview": _mask_preview(word)})

    markers = len(_REDACT_MARKER_RE.findall(text))
    return {
        "redaction_marker_count": markers,
        "finding_count": len(findings),
        "has_high_risk": any(f["severity"] in {"high", "critical"} for f in findings),
        "findings": findings,
    }


def check_entity_leaks(
    text: str,
    known_entities: list[str],
    check_partial_names: bool = True,
) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    if not isinstance(known_entities, list):
        raise ValueError("known_entities must be a list of strings.")
    lowered = text.lower()
    leaks: list[dict[str, str]] = []
    for raw in known_entities:
        ent = str(raw).strip()
        if len(ent) < 2:
            continue
        if ent.lower() in lowered:
            leaks.append({"kind": "exact_entity", "severity": "high", "masked_preview": _mask_preview(ent)})
            continue
        if check_partial_names and " " in ent:
            for part in ent.split():
                if len(part) >= 4 and re.search(rf"\b{re.escape(part)}\b", text, re.IGNORECASE):
                    leaks.append({"kind": "partial_name", "severity": "medium", "masked_preview": _mask_preview(part)})
                    break
    return {"checked_count": len(known_entities), "leak_count": len(leaks), "leaks": leaks}


def assess_quasi_identifiers(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    matched_kinds: list[str] = []
    for kind, pattern in _QUASI_PATTERNS:
        if pattern.search(text):
            matched_kinds.append(kind)
    count = len(matched_kinds)
    if count >= 3:
        risk = "high"
    elif count == 2:
        risk = "medium"
    else:
        risk = "low"
    return {"quasi_id_count": count, "categories": matched_kinds, "reidentification_risk": risk}


def verify_redaction_diff(redacted_text: str, known_entities: list[str] | None = None) -> dict[str, Any]:
    if not isinstance(redacted_text, str):
        raise ValueError("redacted_text must be a string.")
    patterns = scan_residual_patterns(redacted_text)
    entities = check_entity_leaks(redacted_text, known_entities or [])
    quasi = assess_quasi_identifiers(redacted_text)

    residual_count = patterns["finding_count"] + entities["leak_count"]
    exact_leaks = any(l["kind"] == "exact_entity" for l in entities["leaks"])
    if patterns["has_high_risk"] or exact_leaks:
        verdict = "fail"
    elif residual_count > 0 or quasi["reidentification_risk"] in {"medium", "high"}:
        verdict = "review"
    else:
        verdict = "pass"

    return {
        "verdict": verdict,
        "residual_count": residual_count,
        "patterns": patterns,
        "entity_leaks": entities,
        "quasi_identifiers": quasi,
    }


def render_redaction_qa_report(
    redacted_text: str,
    known_entities: list[str] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    qa = verify_redaction_diff(redacted_text, known_entities=known_entities)
    if fmt == "json":
        return {"format": "json", "report": qa}
    lines = [
        "# Redaction Privacy QA Report",
        "",
        f"- **Verdict**: `{qa['verdict'].upper()}`",
        f"- **Residual Findings**: {qa['residual_count']}",
        f"- **Redaction Markers**: {qa['patterns']['redaction_marker_count']}",
        f"- **Quasi-ID Risk**: {qa['quasi_identifiers']['reidentification_risk']} ({', '.join(qa['quasi_identifiers']['categories']) or 'none'})",
    ]
    if qa["patterns"]["findings"]:
        lines.extend(["", "## Residual Patterns", ""])
        for f in qa["patterns"]["findings"]:
            lines.append(f"- [{f['severity'].upper()}] `{f['kind']}` ({f['masked_preview']})")
    if qa["entity_leaks"]["leaks"]:
        lines.extend(["", "## Entity Leaks", ""])
        for l in qa["entity_leaks"]["leaks"]:
            lines.append(f"- [{l['severity'].upper()}] `{l['kind']}` ({l['masked_preview']})")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": qa}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "scan_residual_patterns":
            res = scan_residual_patterns(params.get("text", ""))
        elif name == "check_entity_leaks":
            res = check_entity_leaks(params.get("text", ""), params.get("known_entities", []), bool(params.get("check_partial_names", True)))
        elif name == "assess_quasi_identifiers":
            res = assess_quasi_identifiers(params.get("text", ""))
        elif name == "verify_redaction_diff":
            res = verify_redaction_diff(params.get("redacted_text", ""), params.get("known_entities"))
        elif name == "render_redaction_qa_report":
            res = render_redaction_qa_report(params.get("redacted_text", ""), params.get("known_entities"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Thread Redaction QA CLI")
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
