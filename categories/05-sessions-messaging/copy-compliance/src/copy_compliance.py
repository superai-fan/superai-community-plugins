"""Copy Compliance: accessibility copy, inclusive language, link clarity, and disclaimer auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-copy-compliance"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_accessibility_copy",
        "description": "Audit Markdown/text copy for ambiguous link labels, missing image alt text, and excessive ALL-CAPS.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Documentation or marketing copy text."}},
            "required": ["text"],
        },
    },
    {
        "name": "audit_inclusive_language",
        "description": "Detect legacy or non-inclusive wording and suggest clear neutral replacements.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Copy text to check."}},
            "required": ["text"],
        },
    },
    {
        "name": "check_required_disclaimers",
        "description": "Detect sensitive domains (finance, health, legal, AI, beta) and verify required disclaimers appear.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Copy text."}},
            "required": ["text"],
        },
    },
    {
        "name": "score_copy_compliance",
        "description": "Compute combined compliance score (0-100) and pass/review/block verdict.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Copy text."}},
            "required": ["text"],
        },
    },
    {
        "name": "render_compliance_report",
        "description": "Render combined Markdown or JSON copy compliance and accessibility report.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Copy text."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["text"],
        },
    },
]

_MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\([^)]+\)")
_MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\([^)]+\)")
_VAGUE_LINK_LABELS = {"click here", "here", "read more", "learn more", "more", "link", "this", "点击这里", "这里", "更多", "链接"}
_ALL_CAPS_PHRASE_RE = re.compile(r"\b(?:[A-Z]{3,}\s+){2,}[A-Z]{3,}\b")

_INCLUSIVE_MAP: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bwhitelist\b", re.IGNORECASE), "allowlist", "clearer technical terminology"),
    (re.compile(r"\bblacklist\b", re.IGNORECASE), "denylist", "clearer technical terminology"),
    (re.compile(r"\bmaster\b", re.IGNORECASE), "primary / main", "clearer hierarchy terminology"),
    (re.compile(r"\bslave\b", re.IGNORECASE), "replica / secondary", "clearer hierarchy terminology"),
    (re.compile(r"\bsanity\s+check\b", re.IGNORECASE), "quick check / smoke check", "inclusive phrasing"),
    (re.compile(r"\bdummy\s+(?:data|value)\b", re.IGNORECASE), "placeholder / sample data", "inclusive phrasing"),
    (re.compile(r"\bguys\b", re.IGNORECASE), "team / everyone / folks", "gender-neutral addressing"),
    (re.compile(r"\bblind\s+spot\b", re.IGNORECASE), "coverage gap / oversight", "inclusive phrasing"),
]

_DISCLAIMER_DOMAINS: list[tuple[str, re.Pattern[str], re.Pattern[str], str]] = [
    (
        "finance",
        re.compile(r"(?:\b(?:investment|stock\s+return|guaranteed\s+profit|apr|yield|financial\s+advice)\b|投资回报|收益率|理财建议)", re.IGNORECASE),
        re.compile(r"(?:\b(?:not\s+financial\s+advice|past\s+performance|informational\s+purposes)\b|不构成投资建议|过往业绩不代表)", re.IGNORECASE),
        "Add a 'Not financial advice' / past-performance disclaimer.",
    ),
    (
        "health",
        re.compile(r"(?:\b(?:diagnos\w*|treat(?:ment)?|cure\w*|clinical\s+outcome|medical\s+advice|dosage)\b|治愈|疗效|医疗建议|诊断)", re.IGNORECASE),
        re.compile(r"(?:\b(?:not\s+medical\s+advice|consult\s+a\s+(?:doctor|physician|healthcare))\b|不构成医疗建议|请咨询医生)", re.IGNORECASE),
        "Add a 'Not medical advice; consult a clinician' disclaimer.",
    ),
    (
        "legal",
        re.compile(r"(?:\b(?:legal\s+advice|attorney|compliance\s+guarantee|lawsuit\s+proof)\b|法律意见|合规担保)", re.IGNORECASE),
        re.compile(r"(?:\b(?:not\s+legal\s+advice|consult\s+(?:qualified\s+)?counsel)\b|不构成法律意见|请咨询律师)", re.IGNORECASE),
        "Add a 'Not legal advice' disclaimer.",
    ),
    (
        "ai_generated",
        re.compile(r"(?:\b(?:ai[\s-]?generated|llm\s+output|assistant\s+prediction|autonomous\s+summary)\b|AI生成|大模型输出)", re.IGNORECASE),
        re.compile(r"(?:\b(?:may\s+(?:contain\s+errors|make\s+mistakes)|verify\s+important|review\s+before)\b|仅供参考|可能存在误差|请核实)", re.IGNORECASE),
        "Add an AI-accuracy reminder encouraging human verification.",
    ),
    (
        "beta_preview",
        re.compile(r"(?:\b(?:public\s+beta|early\s+preview|experimental\s+feature|alpha\s+release)\b|公测版|实验性功能|内测版)", re.IGNORECASE),
        re.compile(r"(?:\b(?:subject\s+to\s+change|no\s+sla|without\s+warranty|not\s+for\s+production)\b|可能会变更|不含SLA|慎用于生产)", re.IGNORECASE),
        "Add a preview disclaimer noting API/behavior may change without SLA.",
    ),
]


def audit_accessibility_copy(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    issues: list[dict[str, str]] = []
    for m in _MD_LINK_RE.finditer(text):
        label = m.group(1).strip().lower()
        if not label or label in _VAGUE_LINK_LABELS:
            issues.append({"kind": "ambiguous_link_text", "detail": f"Replace '{m.group(1) or '(empty)'}' with descriptive destination text."})
    for m in _MD_IMG_RE.finditer(text):
        alt = m.group(1).strip()
        if not alt:
            issues.append({"kind": "missing_image_alt", "detail": "Add descriptive alt text to Markdown image."})
    for m in _ALL_CAPS_PHRASE_RE.finditer(text):
        issues.append({"kind": "all_caps_phrase", "detail": f"Avoid long ALL-CAPS phrase: '{m.group(0)[:40]}'."})
    return {"issue_count": len(issues), "issues": issues}


def audit_inclusive_language(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    suggestions: list[dict[str, str]] = []
    for pat, repl, reason in _INCLUSIVE_MAP:
        m = pat.search(text)
        if m:
            suggestions.append({"term": m.group(0), "replacement": repl, "reason": reason})
    return {"finding_count": len(suggestions), "suggestions": suggestions}


def check_required_disclaimers(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    detected: list[str] = []
    present: list[str] = []
    missing: list[dict[str, str]] = []
    for domain, trigger_re, disc_re, hint in _DISCLAIMER_DOMAINS:
        if trigger_re.search(text):
            detected.append(domain)
            if disc_re.search(text):
                present.append(domain)
            else:
                missing.append({"domain": domain, "recommendation": hint})
    return {
        "detected_domains": detected,
        "disclaimers_present": present,
        "missing_count": len(missing),
        "missing": missing,
    }


def score_copy_compliance(text: str) -> dict[str, Any]:
    a11y = audit_accessibility_copy(text)
    incl = audit_inclusive_language(text)
    disc = check_required_disclaimers(text)
    penalty = a11y["issue_count"] * 12.0 + incl["finding_count"] * 10.0 + disc["missing_count"] * 25.0
    score = round(max(0.0, min(100.0, 100.0 - penalty)), 1)
    if disc["missing_count"] > 0:
        verdict = "block"
    elif a11y["issue_count"] > 0 or incl["finding_count"] > 0:
        verdict = "review"
    else:
        verdict = "pass"
    return {
        "compliance_score": score,
        "verdict": verdict,
        "accessibility": a11y,
        "inclusive_language": incl,
        "disclaimers": disc,
    }


def render_compliance_report(text: str, output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    res = score_copy_compliance(text)
    if fmt == "json":
        return {"format": "json", "report": res}
    lines = [
        "# Copy Compliance & Accessibility Report",
        "",
        f"- **Verdict**: `{res['verdict'].upper()}` (score {res['compliance_score']})",
        f"- **Accessibility Issues**: {res['accessibility']['issue_count']}",
        f"- **Inclusive Language Suggestions**: {res['inclusive_language']['finding_count']}",
        f"- **Missing Disclaimers**: {res['disclaimers']['missing_count']}",
    ]
    if res["disclaimers"]["missing"]:
        lines.extend(["", "## Required Disclaimers Missing", ""])
        for m in res["disclaimers"]["missing"]:
            lines.append(f"- `{m['domain']}`: {m['recommendation']}")
    if res["inclusive_language"]["suggestions"]:
        lines.extend(["", "## Inclusive Language Suggestions", ""])
        for s in res["inclusive_language"]["suggestions"]:
            lines.append(f"- `{s['term']}` -> `{s['replacement']}` ({s['reason']})")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": res}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "audit_accessibility_copy":
            res = audit_accessibility_copy(params.get("text", ""))
        elif name == "audit_inclusive_language":
            res = audit_inclusive_language(params.get("text", ""))
        elif name == "check_required_disclaimers":
            res = check_required_disclaimers(params.get("text", ""))
        elif name == "score_copy_compliance":
            res = score_copy_compliance(params.get("text", ""))
        elif name == "render_compliance_report":
            res = render_compliance_report(params.get("text", ""), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Copy Compliance CLI")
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
