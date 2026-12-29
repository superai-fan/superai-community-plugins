"""Pure-stdlib executive summary faithfulness, number/date, and omission auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-summary-bullet-qa"

_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b")
_ZH_DATE_RE = re.compile(r"\d{1,2}月\d{1,2}[日号]")
_PCT_RE = re.compile(r"\b\d+(?:\.\d+)?%")
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_DECISION_CUES = ("decided", "agreed", "approved", "confirmed", "adopted", "决定", "同意", "确认", "拍板", "达成一致")
_ACTION_CUES = ("will ", "action item", "todo", "need to", "needs to", "must ", "follow up", "负责", "跟进", "待办", "完成", "提交")
_BLOCKER_CUES = ("blocked by", "blocker", "waiting on", "cannot proceed", "阻塞", "卡住", "依赖", "等待")
_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "was",
    "were", "be", "with", "at", "by", "from", "that", "this", "it", "as", "we", "team",
}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_summary_bullets",
        "description": "Audit summary bullets for faithfulness, unsupported numbers/dates, and omitted key items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "summary_bullets": {"type": "array", "items": {"type": "string"}},
                "min_overlap": {"type": "number"},
            },
            "required": ["source", "summary_bullets"],
        },
    },
    {
        "name": "verify_numbers_and_dates",
        "description": "Check whether numbers, percentages, and dates in summary bullets exist in the source text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "summary_bullets": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source", "summary_bullets"],
        },
    },
    {
        "name": "detect_omitted_items",
        "description": "Find decisions, blockers, and action items from the source missing in the summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "summary_bullets": {"type": "array", "items": {"type": "string"}},
                "coverage_threshold": {"type": "number"},
            },
            "required": ["source", "summary_bullets"],
        },
    },
    {
        "name": "check_bullet_redundancy",
        "description": "Detect near-duplicate summary bullets using bilingual Jaccard similarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary_bullets": {"type": "array", "items": {"type": "string"}},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["summary_bullets"],
        },
    },
    {
        "name": "render_summary_qa_report",
        "description": "Render an audit_summary_bullets result as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "audit": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["audit"],
        },
    },
]


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.add(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.add(run)
        else:
            for i in range(len(run) - 1):
                out.add(run[i : i + 2])
    return out


def _overlap(needle: set[str], haystack: set[str]) -> float:
    if not needle:
        return 0.0
    return len(needle & haystack) / len(needle)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _validate_inputs(source: str, bullets: list[str]) -> tuple[str, list[str]]:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source must be a non-empty string")
    if not isinstance(bullets, list) or not bullets:
        raise ValueError("summary_bullets must be a non-empty list of strings")
    cleaned = [re.sub(r"^[-*•]\s+", "", str(b).strip()) for b in bullets if str(b).strip()]
    if not cleaned:
        raise ValueError("summary_bullets contained no non-empty bullets")
    return source.strip(), cleaned


def _extract_facts(text: str) -> dict[str, set[str]]:
    dates = set(_ISO_DATE_RE.findall(text)) | set(_ZH_DATE_RE.findall(text))
    pcts = set(_PCT_RE.findall(text))
    scrubbed = _ISO_DATE_RE.sub(" ", _ZH_DATE_RE.sub(" ", _PCT_RE.sub(" ", text)))
    nums = {n for n in _NUM_RE.findall(scrubbed) if len(n) >= 2 or "." in n}
    return {"dates": dates, "percentages": pcts, "numbers": nums}


def verify_numbers_and_dates(source: str, summary_bullets: list[str]) -> dict[str, Any]:
    """Check summary numbers, percentages, and dates against the source text."""
    src, bullets = _validate_inputs(source, summary_bullets)
    src_facts = _extract_facts(src)
    mismatches: list[dict[str, Any]] = []
    checked_count = 0

    for idx, bullet in enumerate(bullets, start=1):
        bf = _extract_facts(bullet)
        for kind in ("dates", "percentages", "numbers"):
            for val in sorted(bf[kind]):
                checked_count += 1
                if val not in src_facts[kind]:
                    mismatches.append({
                        "bullet_index": idx,
                        "kind": kind,
                        "value": val,
                        "bullet": bullet[:120],
                    })

    return {
        "checked_count": checked_count,
        "mismatch_count": len(mismatches),
        "all_verified": len(mismatches) == 0,
        "mismatches": mismatches,
    }


def detect_omitted_items(
    source: str,
    summary_bullets: list[str],
    coverage_threshold: float = 0.4,
) -> dict[str, Any]:
    """Identify key decisions, blockers, and action items in source absent from summary."""
    src, bullets = _validate_inputs(source, summary_bullets)
    if not (0.1 <= coverage_threshold <= 1.0):
        raise ValueError("coverage_threshold must be between 0.1 and 1.0")
    summary_tokens = _tokens(" ".join(bullets))
    key_items: list[dict[str, Any]] = []
    omitted: list[dict[str, Any]] = []

    for line_no, raw in enumerate(src.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        kind = None
        if any(c in low or c in line for c in _DECISION_CUES):
            kind = "decision"
        elif any(c in low or c in line for c in _BLOCKER_CUES):
            kind = "blocker"
        elif any(c in low or c in line for c in _ACTION_CUES):
            kind = "action"
        if kind is None:
            continue
        body = line.split(":", 1)[1].strip() if ":" in line[:30] else (line.split("：", 1)[1].strip() if "：" in line[:30] else line)
        cov = round(_overlap(_tokens(body), summary_tokens), 3)
        rec = {"line": line_no, "kind": kind, "coverage": cov, "text": body[:140]}
        key_items.append(rec)
        if cov < coverage_threshold:
            omitted.append(rec)

    coverage_ratio = round((len(key_items) - len(omitted)) / len(key_items), 3) if key_items else 1.0
    return {
        "key_item_count": len(key_items),
        "omitted_count": len(omitted),
        "coverage_score": round(coverage_ratio * 100.0, 1),
        "omitted_items": omitted,
    }


def check_bullet_redundancy(
    summary_bullets: list[str],
    similarity_threshold: float = 0.65,
) -> dict[str, Any]:
    """Detect near-duplicate bullets within a summary."""
    if not isinstance(summary_bullets, list) or not summary_bullets:
        raise ValueError("summary_bullets must be a non-empty list of strings")
    if not (0.2 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.2 and 1.0")
    cleaned = [re.sub(r"^[-*•]\s+", "", str(b).strip()) for b in summary_bullets if str(b).strip()]
    toks = [_tokens(b) for b in cleaned]
    pairs: list[dict[str, Any]] = []
    for i in range(len(cleaned)):
        for j in range(i + 1, len(cleaned)):
            sim = _jaccard(toks[i], toks[j])
            if sim >= similarity_threshold:
                pairs.append({
                    "bullet_a": i + 1,
                    "bullet_b": j + 1,
                    "similarity": round(sim, 3),
                })
    return {
        "bullet_count": len(cleaned),
        "redundant_pair_count": len(pairs),
        "pairs": pairs,
    }


def audit_summary_bullets(
    source: str,
    summary_bullets: list[str],
    min_overlap: float = 0.45,
) -> dict[str, Any]:
    """Run full faithfulness, numeric/date, omission, and redundancy audit."""
    src, bullets = _validate_inputs(source, summary_bullets)
    if not (0.1 <= min_overlap <= 1.0):
        raise ValueError("min_overlap must be between 0.1 and 1.0")
    src_tokens = _tokens(src)
    fact_check = verify_numbers_and_dates(src, bullets)
    bad_bullet_indices = {m["bullet_index"] for m in fact_check["mismatches"]}

    bullet_results: list[dict[str, Any]] = []
    supported_count = 0
    for idx, bullet in enumerate(bullets, start=1):
        ov = round(_overlap(_tokens(bullet), src_tokens), 3)
        has_bad_fact = idx in bad_bullet_indices
        status = "fact_mismatch" if has_bad_fact else ("supported" if ov >= min_overlap else "unsupported")
        if status == "supported":
            supported_count += 1
        bullet_results.append({
            "bullet_index": idx,
            "status": status,
            "overlap": ov,
            "text": bullet[:140],
        })

    omission = detect_omitted_items(src, bullets)
    redundancy = check_bullet_redundancy(bullets)

    precision = round((supported_count / len(bullets)) * 100.0, 1)
    coverage = omission["coverage_score"]
    f1 = round((2 * precision * coverage) / (precision + coverage), 1) if (precision + coverage) > 0 else 0.0
    grade = "A" if f1 >= 90 else "B" if f1 >= 80 else "C" if f1 >= 70 else "D" if f1 >= 55 else "F"

    return {
        "bullet_count": len(bullets),
        "supported_bullets": supported_count,
        "precision_score": precision,
        "coverage_score": coverage,
        "f1_score": f1,
        "grade": grade,
        "passed": f1 >= 75.0 and fact_check["all_verified"],
        "bullet_results": bullet_results,
        "fact_check": fact_check,
        "omissions": omission,
        "redundancy": redundancy,
    }


def render_summary_qa_report(
    audit: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Summary QA Audit Report",
) -> dict[str, Any]:
    """Render an audit_summary_bullets result as Markdown or JSON."""
    if not isinstance(audit, dict):
        raise ValueError("audit must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **audit}, ensure_ascii=False, indent=2)}

    lines = [
        f"# {title}",
        f"- **Precision**: {audit.get('precision_score', 0)}% | **Coverage**: {audit.get('coverage_score', 0)}% | **F1**: {audit.get('f1_score', 0)} (Grade **{audit.get('grade', 'N/A')}**)",
        f"- **Passed**: {'Yes' if audit.get('passed') else 'No'}",
        "",
        "## Bullet Faithfulness",
    ]
    for br in audit.get("bullet_results", []):
        lines.append(f"- `[#{br['bullet_index']}]` **{br['status']}** (overlap {br['overlap']}): {br['text']}")
    mismatches = audit.get("fact_check", {}).get("mismatches", [])
    if mismatches:
        lines.append("")
        lines.append("## Number / Date Mismatches")
        for m in mismatches:
            lines.append(f"- Bullet #{m['bullet_index']} `{m['kind']}`: `{m['value']}` not found in source")
    omitted = audit.get("omissions", {}).get("omitted_items", [])
    if omitted:
        lines.append("")
        lines.append("## Omitted Key Items")
        for om in omitted:
            lines.append(f"- ({om['kind']}, line {om['line']}) {om['text']}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "audit_summary_bullets":
            result = audit_summary_bullets(
                payload["source"],
                payload["summary_bullets"],
                float(payload.get("min_overlap", 0.45)),
            )
        elif name == "verify_numbers_and_dates":
            result = verify_numbers_and_dates(payload["source"], payload["summary_bullets"])
        elif name == "detect_omitted_items":
            result = detect_omitted_items(
                payload["source"],
                payload["summary_bullets"],
                float(payload.get("coverage_threshold", 0.4)),
            )
        elif name == "check_bullet_redundancy":
            result = check_bullet_redundancy(
                payload["summary_bullets"],
                float(payload.get("similarity_threshold", 0.65)),
            )
        elif name == "render_summary_qa_report":
            result = render_summary_qa_report(
                payload["audit"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Summary QA Audit Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Executive summary faithfulness and omission auditor")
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
