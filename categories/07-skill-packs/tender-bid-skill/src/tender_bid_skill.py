"""Pure-Python stdlib engine for the SuperAI Tender & Bid Proposal Skill."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tender-bid-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_requirements",
        "description": "Extract categorized tender/RFP requirements with IDs and mandatory risk flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "build_scoring_matrix",
        "description": "Build a weighted scoring-matrix checklist and validate total points against target_total.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "criteria": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "weight": {"type": "number"},
                            "category": {"type": "string"},
                            "evidence": {"type": "string"},
                        },
                        "required": ["name", "weight"],
                    },
                },
                "target_total": {"type": "number"},
            },
            "required": ["criteria"],
        },
    },
    {
        "name": "draft_bid_outline",
        "description": "Draft a structured bid response outline mapped to requirement IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_title": {"type": "string"},
                "requirements": {"type": "array", "items": {"type": "object"}},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["project_title"],
        },
    },
    {
        "name": "check_responsiveness",
        "description": "Evaluate bid response text coverage against extracted or provided requirements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requirements": {"type": "array", "items": {"type": "object"}},
                "response_text": {"type": "string"},
            },
            "required": ["requirements", "response_text"],
        },
    },
]

_MANDATORY_RE = re.compile(
    r"★|☆?\s*实质性|必须|须提供|废标|否决投标|\b(?:must|shall|mandatory|required|disqualif\w*)\b",
    re.IGNORECASE,
)
_QUAL_RE = re.compile(
    r"资质|证书|营业执照|等保|许可|ISO|\b(?:certif\w*|license|accredit\w*|qualification|iso\s*\d{4,5})\b",
    re.IGNORECASE,
)
_SCORED_RE = re.compile(
    r"评分|加分|分值|满分|得分|权重|\b(?:score|scoring|points?|weight|evaluat\w*|preferred)\b",
    re.IGNORECASE,
)
_TIME_RE = re.compile(
    r"截止|交货期|工期|交付时间|开标|\b(?:deadline|due\s+date|timeline|delivery|milestone|submit\s+by)\b",
    re.IGNORECASE,
)
_BUDGET_RE = re.compile(
    r"预算|最高限价|报价|万元|人民币|保证金|\b(?:budget|ceiling|price\s+cap|bond|usd|rmb|cny)\b",
    re.IGNORECASE,
)
_TOKEN_RE = re.compile(r"[A-Za-z0-9]{2,}|[\u4e00-\u9fff]{2,}")
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "from", "this", "will", "must", "shall",
    "have", "are", "been", "all", "any", "not", "can", "per", "into", "their",
    "投标人", "招标人", "项目", "要求", "提供", "应当", "以及", "相关", "满足",
})
_SPLIT_RE = re.compile(r"[\r\n;；]+")


def _extract_keywords(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for raw in _TOKEN_RE.findall(text):
        tok = raw.lower()
        if tok in _STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        found.append(raw)
        if len(found) >= 8:
            break
    return found


def extract_requirements(text: str) -> dict[str, Any]:
    """Extract categorized requirements with stable IDs from RFP/tender text."""
    raw = str(text)
    if not raw.strip():
        raise ValueError("text must be a non-empty string")

    requirements: list[dict[str, Any]] = []
    counts: dict[str, int] = {
        "mandatory": 0,
        "qualification": 0,
        "scored": 0,
        "timeline": 0,
        "budget": 0,
        "general": 0,
    }
    for chunk in _SPLIT_RE.split(raw):
        line = re.sub(r"^\s*(?:\d+[.)、]|[-*•])\s*", "", chunk).strip()
        if len(line) < 6:
            continue
        mandatory = bool(_MANDATORY_RE.search(line))
        if mandatory:
            category = "mandatory"
        elif _QUAL_RE.search(line):
            category = "qualification"
        elif _SCORED_RE.search(line):
            category = "scored"
        elif _TIME_RE.search(line):
            category = "timeline"
        elif _BUDGET_RE.search(line):
            category = "budget"
        else:
            category = "general"

        counts[category] += 1
        req_id = f"REQ-{len(requirements) + 1:03d}"
        requirements.append({
            "id": req_id,
            "category": category,
            "mandatory": mandatory,
            "text": line,
            "keywords": _extract_keywords(line),
        })

    return {
        "total": len(requirements),
        "mandatory_count": counts["mandatory"],
        "category_counts": counts,
        "requirements": requirements,
    }


def build_scoring_matrix(
    criteria: list[dict[str, Any]],
    target_total: float = 100.0,
) -> dict[str, Any]:
    """Build a weighted scoring-matrix checklist and validate total points."""
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("criteria must be a non-empty list")
    target = float(target_total)
    if target <= 0:
        raise ValueError("target_total must be positive")

    rows: list[dict[str, Any]] = []
    total_weight = 0.0
    for idx, item in enumerate(criteria, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"criteria[{idx - 1}] must be an object")
        name = str(item.get("name", "")).strip()
        if not name:
            raise ValueError(f"criteria[{idx - 1}].name must be non-empty")
        weight = float(item.get("weight", 0))
        if weight < 0:
            raise ValueError(f"criteria[{idx - 1}].weight cannot be negative")
        total_weight += weight
        category = str(item.get("category", "technical")).strip() or "technical"
        evidence = str(item.get("evidence", "")).strip() or (
            f"Attach verifiable proof, metrics, or signed references for '{name}'."
        )
        rows.append({
            "id": f"SCORE-{idx:02d}",
            "name": name,
            "category": category,
            "weight": round(weight, 2),
            "share_pct": round((weight / target) * 100.0, 2),
            "evidence_prompt": evidence,
            "priority": "high" if weight >= target * 0.2 else "medium" if weight >= target * 0.1 else "standard",
            "status": "pending",
        })

    balanced = abs(total_weight - target) < 0.01
    warnings: list[str] = []
    if not balanced:
        diff = round(total_weight - target, 2)
        warnings.append(f"Total weight {round(total_weight, 2)} differs from target {target} by {diff:+}.")
    rows.sort(key=lambda r: r["weight"], reverse=True)
    return {
        "target_total": target,
        "total_weight": round(total_weight, 2),
        "weights_balanced": balanced,
        "warnings": warnings,
        "matrix": rows,
    }


def draft_bid_outline(
    project_title: str,
    requirements: list[dict[str, Any]] | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Draft a structured bid response outline mapped to requirement IDs."""
    title = str(project_title).strip()
    if not title:
        raise ValueError("project_title must be a non-empty string")
    lang = str(language).strip().lower()
    if lang not in {"en", "zh"}:
        raise ValueError("language must be 'en' or 'zh'")
    reqs = requirements if isinstance(requirements, list) else []

    grouped: dict[str, list[str]] = {}
    for req in reqs:
        if isinstance(req, dict):
            cat = str(req.get("category", "general"))
            rid = str(req.get("id", ""))
            if rid:
                grouped.setdefault(cat, []).append(rid)

    if lang == "zh":
        sections = [
            {"no": "1", "title": "投标函与商务响应", "refs": grouped.get("budget", []) + grouped.get("timeline", [])},
            {"no": "2", "title": "资格证明与合规声明", "refs": grouped.get("qualification", []) + grouped.get("mandatory", [])},
            {"no": "3", "title": "项目理解与总体技术方案", "refs": grouped.get("scored", []) + grouped.get("general", [])},
            {"no": "4", "title": "实施计划、质量保障与售后服务", "refs": grouped.get("timeline", [])},
            {"no": "5", "title": "点对点偏离表与佐证附件", "refs": [r.get("id", "") for r in reqs if isinstance(r, dict) and r.get("id")]},
        ]
    else:
        sections = [
            {"no": "1", "title": "Executive Summary & Commercial Terms", "refs": grouped.get("budget", []) + grouped.get("timeline", [])},
            {"no": "2", "title": "Qualifications & Mandatory Compliance", "refs": grouped.get("qualification", []) + grouped.get("mandatory", [])},
            {"no": "3", "title": "Technical Solution & Architecture", "refs": grouped.get("scored", []) + grouped.get("general", [])},
            {"no": "4", "title": "Delivery Plan, QA & Support SLA", "refs": grouped.get("timeline", [])},
            {"no": "5", "title": "Compliance Matrix & Evidence Annex", "refs": [r.get("id", "") for r in reqs if isinstance(r, dict) and r.get("id")]},
        ]

    lines = [f"# {title}", ""]
    for sec in sections:
        unique_refs = sorted(set(sec["refs"]))
        sec["refs"] = unique_refs
        suffix = f" ({', '.join(unique_refs)})" if unique_refs else ""
        lines.append(f"## {sec['no']}. {sec['title']}{suffix}")
    return {
        "project_title": title,
        "language": lang,
        "section_count": len(sections),
        "sections": sections,
        "markdown": "\n".join(lines),
    }


def check_responsiveness(
    requirements: list[dict[str, Any]],
    response_text: str,
) -> dict[str, Any]:
    """Check how thoroughly bid response text covers provided requirements."""
    if not isinstance(requirements, list) or not requirements:
        raise ValueError("requirements must be a non-empty list")
    body = str(response_text)
    if not body.strip():
        raise ValueError("response_text must be a non-empty string")
    body_lower = body.lower()

    results: list[dict[str, Any]] = []
    met = 0
    partial = 0
    missing = 0
    mandatory_risks: list[str] = []

    for idx, req in enumerate(requirements, start=1):
        if not isinstance(req, dict):
            raise ValueError(f"requirements[{idx - 1}] must be an object")
        rid = str(req.get("id") or f"REQ-{idx:03d}")
        rtext = str(req.get("text", "")).strip()
        mandatory = bool(req.get("mandatory", False))
        kws = req.get("keywords")
        if not isinstance(kws, list) or not kws:
            kws = _extract_keywords(rtext)
        kws_clean = [str(k).strip() for k in kws if str(k).strip()]

        if rid.lower() in body_lower:
            matched = list(kws_clean)
            status = "met"
        elif kws_clean:
            matched = [k for k in kws_clean if k.lower() in body_lower]
            ratio = len(matched) / len(kws_clean)
            status = "met" if ratio >= 0.6 else "partial" if ratio >= 0.25 else "missing"
        else:
            matched = []
            status = "missing"

        if status == "met":
            met += 1
        elif status == "partial":
            partial += 1
        else:
            missing += 1

        if mandatory and status != "met":
            mandatory_risks.append(rid)

        results.append({
            "id": rid,
            "mandatory": mandatory,
            "status": status,
            "matched_keywords": matched,
            "missing_keywords": [k for k in kws_clean if k not in matched],
        })

    coverage_pct = round(((met + 0.5 * partial) / len(requirements)) * 100.0, 2)
    verdict = "DISQUALIFICATION_RISK" if mandatory_risks else "READY" if missing == 0 and partial == 0 else "NEEDS_REVISION"
    return {
        "verdict": verdict,
        "total": len(requirements),
        "met": met,
        "partial": partial,
        "missing": missing,
        "coverage_pct": coverage_pct,
        "mandatory_risks": mandatory_risks,
        "details": results,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH tool calls with a uniform response envelope."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "extract_requirements":
            return {"ok": True, "result": extract_requirements(text=args["text"])}
        if tool_name == "build_scoring_matrix":
            return {
                "ok": True,
                "result": build_scoring_matrix(
                    criteria=args["criteria"],
                    target_total=args.get("target_total", 100.0),
                ),
            }
        if tool_name == "draft_bid_outline":
            return {
                "ok": True,
                "result": draft_bid_outline(
                    project_title=args["project_title"],
                    requirements=args.get("requirements"),
                    language=args.get("language", "en"),
                ),
            }
        if tool_name == "check_responsiveness":
            return {
                "ok": True,
                "result": check_responsiveness(
                    requirements=args["requirements"],
                    response_text=args["response_text"],
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI Tender & Bid Proposal Skill CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1

    response = handle_tool(parsed.tool, arguments)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
