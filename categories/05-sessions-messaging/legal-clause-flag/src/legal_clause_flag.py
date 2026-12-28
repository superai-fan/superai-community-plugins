"""Legal Clause Flag: informational contract/TOS clause highlighter and reviewer checklist builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-legal-clause-flag"
DISCLAIMER = "Informational screening only; not legal advice. Consult qualified counsel before signing."

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "flag_contract_clauses",
        "description": "Highlight auto-renewal, indemnity, liability-cap, IP, arbitration, unilateral-change, privacy, and SLA cues.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Contract, TOS, or negotiation thread text."}},
            "required": ["text"],
        },
    },
    {
        "name": "extract_key_terms_and_windows",
        "description": "Extract notice windows (days/months), SLA uptime percentages, and monetary cap expressions.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Contract or discussion text."}},
            "required": ["text"],
        },
    },
    {
        "name": "score_review_attention",
        "description": "Compute informational review-attention score and flag elevated-risk clause patterns.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Contract or thread text."}},
            "required": ["text"],
        },
    },
    {
        "name": "build_review_checklist",
        "description": "Build a targeted reviewer checklist for each flagged clause category.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Contract or thread text."}},
            "required": ["text"],
        },
    },
    {
        "name": "render_clause_flag_report",
        "description": "Render combined Markdown or JSON informational clause-review report with disclaimer.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Contract or thread text."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["text"],
        },
    },
]

_CLAUSE_RULES: list[tuple[str, re.Pattern[str], int, str]] = [
    (
        "auto_renewal",
        re.compile(r"(?:\b(?:auto[\s-]?renew\w*|automatically\s+renew\w*|evergreen|renewal\s+notice)\b|自动续约|自动续期|自动顺延)", re.IGNORECASE),
        18,
        "Verify notice deadline, opt-out channel, and price-increase cap on renewal.",
    ),
    (
        "indemnity",
        re.compile(r"(?:\b(?:indemnif\w*|hold\s+harmless|defend\s+and\s+indemnify)\b|赔偿责任|免责辩护|补偿损失)", re.IGNORECASE),
        22,
        "Check whether indemnity is mutual, scoped to third-party claims, and subject to cap.",
    ),
    (
        "liability_cap",
        re.compile(r"(?:\b(?:limitation\s+of\s+liability|liability\s+(?:is\s+)?capped|aggregate\s+liability|unlimited\s+liability|uncapped|consequential\s+damages)\b|责任上限|有限责任|无限责任|间接损失)", re.IGNORECASE),
        24,
        "Confirm aggregate cap multiple (e.g. 12 months fees) and carve-outs for gross negligence.",
    ),
    (
        "ip_rights",
        re.compile(r"(?:\b(?:intellectual\s+property|work\s+for\s+hire|perpetual\s+(?:irrevocable\s+)?license|assigns?\s+all\s+right|training\s+on\s+customer\s+data)\b|知识产权|永久许可|版权归属|训练模型)", re.IGNORECASE),
        22,
        "Verify ownership of outputs/foreground IP and whether customer data may train models.",
    ),
    (
        "arbitration",
        re.compile(r"(?:\b(?:binding\s+arbitration|class\s+action\s+waiver|governing\s+law|exclusive\s+jurisdiction|venue)\b|仲裁|管辖法院|适用法律|集体诉讼放弃)", re.IGNORECASE),
        15,
        "Confirm governing law, venue neutrality, and fee-shifting language.",
    ),
    (
        "sla_remedy",
        re.compile(r"(?:\b(?:sla|service\s+level|uptime|service\s+credit|sole\s+and\s+exclusive\s+remedy)\b|服务等级|可用性|违约金|唯一补救)", re.IGNORECASE),
        14,
        "Check uptime calculation exclusions, credit caps, and chronic-failure termination rights.",
    ),
    (
        "unilateral_change",
        re.compile(r"(?:\b(?:modify\s+(?:these\s+)?terms\s+at\s+any\s+time|sole\s+discretion|unilateral\w*)\b|单方变更|随时修改条款|最终解释权)", re.IGNORECASE),
        18,
        "Request advance written notice and termination-for-convenience refund on material changes.",
    ),
    (
        "data_privacy",
        re.compile(r"(?:\b(?:data\s+processing\s+addendum|dpa|sub[\s-]?processor|cross[\s-]?border|data\s+retention|deletion\s+upon\s+termination)\b|数据处理协议|跨境传输|数据删除|子处理者)", re.IGNORECASE),
        16,
        "Verify DPA attachment, breach-notification timeline, and post-termination deletion SLA.",
    ),
]
_ELEVATED_RE = re.compile(r"(?:\b(?:unlimited\s+liability|uncapped|perpetual\s+(?:irrevocable\s+)?license|sole\s+and\s+exclusive\s+remedy|class\s+action\s+waiver|modify\s+(?:these\s+)?terms\s+at\s+any\s+time)\b|无限责任|永久不可撤销|单方变更)", re.IGNORECASE)
_WINDOW_RE = re.compile(r"\b(\d{1,3})\s*(days?|months?|years?)\b", re.IGNORECASE)
_PCT_RE = re.compile(r"\b(\d{2}(?:\.\d{1,3})?)\s*%")
_AMOUNT_RE = re.compile(r"(?:\$|USD\s*)\s*\d[\d,]*(?:\.\d{1,2})?(?:\s*(?:k|m|million))?", re.IGNORECASE)


def flag_contract_clauses(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    flags: list[dict[str, Any]] = []
    for category, pattern, weight, note in _CLAUSE_RULES:
        m = pattern.search(text)
        if not m:
            continue
        start = max(0, m.start() - 30)
        end = min(len(text), m.end() + 55)
        excerpt = text[start:end].replace("\n", " ").strip()
        flags.append({
            "category": category,
            "matched_cue": m.group(0),
            "weight": weight,
            "excerpt": excerpt,
            "review_note": note,
        })
    return {
        "disclaimer": DISCLAIMER,
        "flag_count": len(flags),
        "categories": [f["category"] for f in flags],
        "flags": flags,
    }


def extract_key_terms_and_windows(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    windows = [f"{num} {unit.lower()}" for num, unit in _WINDOW_RE.findall(text)]
    pcts = [f"{p}%" for p in _PCT_RE.findall(text)]
    amounts = [a.strip() for a in _AMOUNT_RE.findall(text)]
    return {
        "notice_and_term_windows": list(dict.fromkeys(windows)),
        "percentages_and_slas": list(dict.fromkeys(pcts)),
        "monetary_figures": list(dict.fromkeys(amounts)),
    }


def score_review_attention(text: str) -> dict[str, Any]:
    flagged = flag_contract_clauses(text)
    elevated = list(dict.fromkeys(m.group(0) for m in _ELEVATED_RE.finditer(text)))
    raw_score = sum(f["weight"] for f in flagged["flags"]) + len(elevated) * 14
    score = round(min(100.0, float(raw_score)), 1)
    if score >= 55 or len(elevated) >= 2:
        tier = "high"
    elif score >= 25 or elevated:
        tier = "medium"
    else:
        tier = "low"
    return {
        "disclaimer": DISCLAIMER,
        "attention_score": score,
        "attention_tier": tier,
        "flag_count": flagged["flag_count"],
        "elevated_flags": elevated,
    }


def build_review_checklist(text: str) -> dict[str, Any]:
    flagged = flag_contract_clauses(text)
    items = [
        {"category": f["category"], "check": f["review_note"], "excerpt": f["excerpt"]}
        for f in flagged["flags"]
    ]
    return {"disclaimer": DISCLAIMER, "item_count": len(items), "checklist": items}


def render_clause_flag_report(text: str, output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    flagged = flag_contract_clauses(text)
    terms = extract_key_terms_and_windows(text)
    score = score_review_attention(text)
    payload = {"disclaimer": DISCLAIMER, "attention": score, "flagged": flagged, "terms": terms}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Informational Clause Highlight Report",
        "",
        f"> *{DISCLAIMER}*",
        "",
        f"- **Attention Tier**: `{score['attention_tier'].upper()}` (score {score['attention_score']})",
        f"- **Clauses Flagged**: {flagged['flag_count']}",
    ]
    if score["elevated_flags"]:
        lines.append(f"- **Elevated Patterns**: {', '.join(score['elevated_flags'])}")
    if flagged["flags"]:
        lines.extend(["", "## Flagged Categories & Review Notes", ""])
        for f in flagged["flags"]:
            lines.append(f"- **`{f['category']}`**: {f['review_note']}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "flag_contract_clauses":
            res = flag_contract_clauses(params.get("text", ""))
        elif name == "extract_key_terms_and_windows":
            res = extract_key_terms_and_windows(params.get("text", ""))
        elif name == "score_review_attention":
            res = score_review_attention(params.get("text", ""))
        elif name == "build_review_checklist":
            res = build_review_checklist(params.get("text", ""))
        elif name == "render_clause_flag_report":
            res = render_clause_flag_report(params.get("text", ""), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Legal Clause Flag CLI")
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
