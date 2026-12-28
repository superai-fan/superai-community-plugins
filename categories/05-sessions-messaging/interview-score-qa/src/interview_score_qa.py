"""Pure-stdlib structured interview rubric scorer, question-bias linter, and panel calibration checker."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-interview-score-qa"

_LEADING_RE = re.compile(
    r"\b(?:don't you (?:agree|think)|dont you (?:agree|think)|wouldn't you say|isn't it true|you probably|obviously|surely you|right\?)\b|你不觉得.*吗|难道不是|应该很|对吧[？?]?$",
    re.IGNORECASE,
)
_BIASED_RE = re.compile(
    r"\b(?:how old are you|what is your age|are you married|plan(?:ning)? to have (?:kids|children)|pregnant|religion|political (?:view|party)|disability|nationality|medical condition)\b|多大年纪|结婚了吗|生孩子|怀孕|宗教信仰|政治立场|民族",
    re.IGNORECASE,
)
_CLOSED_RE = re.compile(
    r"^\s*(?:do|did|does|is|are|was|were|have|has|can|could|will|would)\s+(?:you|it|they|this)\b",
    re.IGNORECASE,
)
_DOUBLE_RE = re.compile(
    r"\b(?:and\s+(?:also\s+)?(?:how|what|why|when|where)|and\s+would\s+you)\b|以及.*(?:如何|怎么|为什么)",
    re.IGNORECASE,
)
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]{2}")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_interview_questions",
        "description": "Flag leading, biased, double-barreled, or closed yes/no interviewer questions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "questions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["questions"],
        },
    },
    {
        "name": "map_competency_evidence",
        "description": "Map transcript quotes to rubric competency keywords and highlight uncovered criteria.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "array", "items": {"type": "object"}},
                "competencies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["transcript", "competencies"],
        },
    },
    {
        "name": "compute_panel_calibration",
        "description": "Compute mean, std dev, range, and disagreement flags across panel interviewer ratings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ratings": {"type": "array", "items": {"type": "object"}},
                "max_spread": {"type": "number"},
            },
            "required": ["ratings"],
        },
    },
    {
        "name": "score_interview_rubric",
        "description": "Calculate weighted overall rubric score and hiring/research recommendation band.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "competencies": {"type": "array", "items": {"type": "object"}},
                "scores": {"type": "object"},
                "max_score": {"type": "number"},
            },
            "required": ["competencies", "scores"],
        },
    },
    {
        "name": "render_interview_qa_report",
        "description": "Render an interview question audit, calibration check, or rubric scorecard as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["payload"],
        },
    },
]


def audit_interview_questions(questions: list[str]) -> dict[str, Any]:
    """Lint interviewer questions for leading, biased, double-barreled, or closed phrasing."""
    if not isinstance(questions, list) or not questions:
        raise ValueError("questions must be a non-empty list of strings")
    findings: list[dict[str, Any]] = []
    flagged_count = 0

    for idx, raw_q in enumerate(questions, start=1):
        q = str(raw_q).strip()
        if not q:
            continue
        issues: list[str] = []
        if _BIASED_RE.search(q):
            issues.append("prohibited_bias_probe")
        if _LEADING_RE.search(q):
            issues.append("leading_question")
        if _DOUBLE_RE.search(q):
            issues.append("double_barreled")
        if _CLOSED_RE.search(q) and not re.search(r"\b(?:why|how|tell me|describe)\b", q, re.IGNORECASE):
            issues.append("closed_yes_no")
        if issues:
            flagged_count += 1
        findings.append({
            "index": idx,
            "question": q[:160],
            "clean": len(issues) == 0,
            "issues": issues,
        })

    clean_pct = round(((len(findings) - flagged_count) / len(findings)) * 100.0, 1) if findings else 0.0
    return {
        "question_count": len(findings),
        "flagged_count": flagged_count,
        "clean_rate_pct": clean_pct,
        "has_bias_risk": any("prohibited_bias_probe" in f["issues"] for f in findings),
        "findings": findings,
    }


def map_competency_evidence(
    transcript: list[dict[str, Any]],
    competencies: list[dict[str, Any]],
) -> dict[str, Any]:
    """Map transcript quotes to rubric competencies using keyword matching."""
    if not isinstance(transcript, list) or not transcript:
        raise ValueError("transcript must be a non-empty list of objects")
    if not isinstance(competencies, list) or not competencies:
        raise ValueError("competencies must be a non-empty list of objects")

    mapped: list[dict[str, Any]] = []
    uncovered: list[str] = []

    for comp in competencies:
        if not isinstance(comp, dict) or not comp.get("name"):
            continue
        name = str(comp["name"]).strip()
        kws = [str(k).strip().lower() for k in comp.get("keywords", []) if str(k).strip()]
        if not kws:
            kws = _TOKEN_RE.findall(name.lower())
        quotes: list[dict[str, Any]] = []
        for idx, turn in enumerate(transcript):
            if not isinstance(turn, dict):
                continue
            role = str(turn.get("role", "candidate")).strip().lower()
            if role in ("interviewer", "host", "moderator"):
                continue
            text = str(turn.get("content", "")).strip()
            low = text.lower()
            hits = [k for k in kws if k in low or k in text]
            if hits:
                quotes.append({
                    "turn_index": idx,
                    "speaker": str(turn.get("speaker") or role),
                    "matched_keywords": hits,
                    "quote": text[:160],
                })
        if not quotes:
            uncovered.append(name)
        mapped.append({
            "competency": name,
            "evidence_count": len(quotes),
            "covered": len(quotes) > 0,
            "quotes": quotes[:5],
        })

    cov_pct = round(((len(mapped) - len(uncovered)) / len(mapped)) * 100.0, 1) if mapped else 0.0
    return {
        "competency_count": len(mapped),
        "evidence_coverage_pct": cov_pct,
        "uncovered_competencies": uncovered,
        "mapping": mapped,
    }


def compute_panel_calibration(
    ratings: list[dict[str, Any]],
    max_spread: float = 1.5,
) -> dict[str, Any]:
    """Compute per-competency mean, range, std dev, and disagreement alerts across reviewers."""
    if not isinstance(ratings, list) or len(ratings) < 2:
        raise ValueError("ratings must contain at least 2 interviewer rating objects")
    if max_spread <= 0:
        raise ValueError("max_spread must be positive")

    buckets: dict[str, list[float]] = {}
    for entry in ratings:
        if not isinstance(entry, dict) or not isinstance(entry.get("scores"), dict):
            continue
        for comp, val in entry["scores"].items():
            buckets.setdefault(str(comp), []).append(float(val))

    stats: list[dict[str, Any]] = []
    flagged: list[str] = []
    for comp, vals in sorted(buckets.items()):
        mean = sum(vals) / len(vals)
        var = sum((x - mean) ** 2 for x in vals) / len(vals) if len(vals) > 1 else 0.0
        spread = max(vals) - min(vals)
        needs_debrief = spread >= max_spread
        if needs_debrief:
            flagged.append(comp)
        stats.append({
            "competency": comp,
            "count": len(vals),
            "mean": round(mean, 2),
            "min": min(vals),
            "max": max(vals),
            "spread": round(spread, 2),
            "std_dev": round(math.sqrt(var), 2),
            "needs_calibration": needs_debrief,
        })

    avg_std = round(sum(s["std_dev"] for s in stats) / len(stats), 2) if stats else 0.0
    return {
        "panel_size": len(ratings),
        "competency_count": len(stats),
        "avg_std_dev": avg_std,
        "calibrated": len(flagged) == 0,
        "flagged_competencies": flagged,
        "competencies": stats,
    }


def score_interview_rubric(
    competencies: list[dict[str, Any]],
    scores: dict[str, float],
    max_score: float = 5.0,
) -> dict[str, Any]:
    """Compute weighted overall rubric score and decision recommendation band."""
    if not isinstance(competencies, list) or not competencies:
        raise ValueError("competencies must be a non-empty list of objects")
    if not isinstance(scores, dict):
        raise ValueError("scores must be an object")
    if max_score <= 0:
        raise ValueError("max_score must be positive")

    weighted_sum = 0.0
    total_weight = 0.0
    missing: list[str] = []
    breakdown: list[dict[str, Any]] = []

    for comp in competencies:
        if not isinstance(comp, dict) or not comp.get("name"):
            continue
        name = str(comp["name"]).strip()
        weight = float(comp.get("weight", 1.0))
        if name not in scores:
            missing.append(name)
            continue
        raw_val = float(scores[name])
        if raw_val < 0 or raw_val > max_score:
            raise ValueError(f"Score for '{name}' must be within [0, {max_score}]")
        norm = raw_val / max_score
        weighted_sum += norm * weight
        total_weight += weight
        breakdown.append({"competency": name, "score": raw_val, "weight": weight, "normalized_pct": round(norm * 100.0, 1)})

    overall_pct = round((weighted_sum / total_weight) * 100.0, 1) if total_weight > 0 else 0.0
    band = (
        "strong_yes" if overall_pct >= 85
        else "yes" if overall_pct >= 70
        else "lean_no" if overall_pct >= 55
        else "no"
    )
    return {
        "overall_pct": overall_pct,
        "recommendation": band,
        "missing_scores": missing,
        "complete": len(missing) == 0,
        "breakdown": breakdown,
    }


def render_interview_qa_report(
    payload: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Interview QA Report",
) -> dict[str, Any]:
    """Render an interview QA output dict as Markdown or JSON."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **payload}, ensure_ascii=False, indent=2)}

    lines = [f"# {title}", ""]
    if "findings" in payload:
        lines.append(f"- **Clean Rate**: {payload.get('clean_rate_pct', 0)}% | **Flagged**: {payload.get('flagged_count', 0)}/{payload.get('question_count', 0)}")
        for f in payload["findings"]:
            if not f["clean"]:
                lines.append(f"- Q{f['index']} `{', '.join(f['issues'])}`: {f['question']}")
    elif "flagged_competencies" in payload:
        lines.append(f"- **Panel Size**: {payload.get('panel_size', 0)} | **Calibrated**: {payload.get('calibrated', True)} | **Avg StdDev**: {payload.get('avg_std_dev', 0)}")
        for c in payload.get("competencies", []):
            lines.append(f"- **{c['competency']}**: mean {c['mean']}, spread {c['spread']} (calibration: {c['needs_calibration']})")
    else:
        lines.append(f"- **Overall**: {payload.get('overall_pct', 0)}% | **Recommendation**: `{payload.get('recommendation', '')}`")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "audit_interview_questions":
            result = audit_interview_questions(payload["questions"])
        elif name == "map_competency_evidence":
            result = map_competency_evidence(payload["transcript"], payload["competencies"])
        elif name == "compute_panel_calibration":
            result = compute_panel_calibration(payload["ratings"], float(payload.get("max_spread", 1.5)))
        elif name == "score_interview_rubric":
            result = score_interview_rubric(
                payload["competencies"],
                payload["scores"],
                float(payload.get("max_score", 5.0)),
            )
        elif name == "render_interview_qa_report":
            result = render_interview_qa_report(
                payload["payload"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Interview QA Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Structured interview rubric scorer and bias linter")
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
