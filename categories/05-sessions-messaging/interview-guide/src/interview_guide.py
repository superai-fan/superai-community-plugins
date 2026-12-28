"""Interview Guide: structured competency planning, time budgets, rubric coverage, and anti-bias checks."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-interview-guide"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "screen_question_bias",
        "description": "Screen interview questions for prohibited personal topics, leading phrasing, or cultural-fit vagueness.",
        "parameters": {
            "type": "object",
            "properties": {"questions": {"type": "array", "description": "List of question strings or dicts with text."}},
            "required": ["questions"],
        },
    },
    {
        "name": "check_signal_coverage",
        "description": "Verify competency coverage, rubric completeness, and balance across a question set.",
        "parameters": {
            "type": "object",
            "properties": {
                "questions": {"type": "array", "description": "List of question dicts (competency, text, minutes, rubric)."},
                "required_competencies": {"type": "array", "description": "Target competencies to cover."},
            },
            "required": ["questions", "required_competencies"],
        },
    },
    {
        "name": "plan_interview_budget",
        "description": "Pack interview questions into a total time budget with reserved intro and candidate Q&A buffers.",
        "parameters": {
            "type": "object",
            "properties": {
                "questions": {"type": "array", "description": "Question dicts with text, competency, minutes."},
                "total_min": {"type": "integer", "description": "Total interview duration in minutes (default 60)."},
                "intro_min": {"type": "integer", "description": "Reserved intro minutes (default 5)."},
                "candidate_qa_min": {"type": "integer", "description": "Reserved candidate Q&A minutes (default 8)."},
            },
            "required": ["questions"],
        },
    },
    {
        "name": "build_interview_guide",
        "description": "Assemble a structured interview guide combining time budgeting, coverage checks, and bias screening.",
        "parameters": {
            "type": "object",
            "properties": {
                "role": {"type": "string", "description": "Target role title."},
                "questions": {"type": "array", "description": "Candidate question list."},
                "required_competencies": {"type": "array", "description": "Required competency keys."},
                "total_min": {"type": "integer", "description": "Total duration minutes (default 60)."},
            },
            "required": ["questions", "required_competencies"],
        },
    },
    {
        "name": "render_interview_guide",
        "description": "Render structured interview guide as Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "role": {"type": "string", "description": "Role title."},
                "questions": {"type": "array", "description": "Question dicts."},
                "required_competencies": {"type": "array", "description": "Required competencies."},
                "total_min": {"type": "integer", "description": "Total duration minutes (default 60)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["questions", "required_competencies"],
        },
    },
]

_BIAS_RULES: list[tuple[str, re.Pattern[str], str, str]] = [
    (
        "protected_personal",
        re.compile(r"(?:\b(?:how\s+old|your\s+age|married|marital\s+status|have\s+children|pregnant|religion|political\s+views|medical\s+condition|disability|where\s+were\s+you\s+born|nationality)\b|结婚|生育|打算要孩子|多大年纪|宗教信仰|政治倾向|婚育)", re.IGNORECASE),
        "high",
        "Remove protected/personal questions; evaluate job-relevant competencies only.",
    ),
    (
        "salary_history",
        re.compile(r"(?:\b(?:current\s+salary|previous\s+salary|last\s+compensation|how\s+much\s+do\s+you\s+make)\b|目前薪资|上一份工资)", re.IGNORECASE),
        "high",
        "Avoid salary-history questions; ask about target compensation expectations if permitted.",
    ),
    (
        "leading_question",
        re.compile(r"(?:\b(?:wouldn't\s+you\s+agree|don't\s+you\s+think|you\s+always\s+test|obviously\s+you'd)\b|是不是应该|难道你不觉得)", re.IGNORECASE),
        "medium",
        "Reframe as an open-ended behavioral prompt ('Tell me about a time when...').",
    ),
    (
        "vague_culture_fit",
        re.compile(r"(?:\b(?:beer\s+test|culture\s+fit\s+vibe|hang\s+out\s+with|personality\s+type|zodiac)\b|气场是否合|星座|酒桌)", re.IGNORECASE),
        "medium",
        "Replace subjective vibe checks with observable collaboration or value-aligned behaviors.",
    ),
]


def _q_text(entry: Any) -> str:
    return str(entry.get("text") or entry.get("question") or "").strip() if isinstance(entry, dict) else str(entry).strip()


def screen_question_bias(questions: list[Any]) -> dict[str, Any]:
    if not isinstance(questions, list) or not questions:
        raise ValueError("questions must be a non-empty list.")
    flags: list[dict[str, Any]] = []
    for idx, entry in enumerate(questions, start=1):
        text = _q_text(entry)
        for code, pat, sev, hint in _BIAS_RULES:
            m = pat.search(text)
            if m:
                flags.append({"index": idx, "code": code, "severity": sev, "matched": m.group(0), "suggestion": hint, "question": text[:100]})
    return {
        "question_count": len(questions),
        "flagged_count": len(flags),
        "has_high_risk": any(f["severity"] == "high" for f in flags),
        "clean": len(flags) == 0,
        "flags": flags,
    }


def check_signal_coverage(questions: list[dict[str, Any]], required_competencies: list[str]) -> dict[str, Any]:
    if not isinstance(questions, list) or not questions:
        raise ValueError("questions must be a non-empty list.")
    if not isinstance(required_competencies, list) or not required_competencies:
        raise ValueError("required_competencies must be a non-empty list.")

    req_norm = [str(c).strip().lower() for c in required_competencies if str(c).strip()]
    comp_counts: Counter[str] = Counter()
    with_rubric = 0
    for q in questions:
        if not isinstance(q, dict):
            continue
        comp = str(q.get("competency") or "general").strip().lower()
        comp_counts[comp] += 1
        if str(q.get("rubric") or "").strip():
            with_rubric += 1

    covered = [c for c in req_norm if comp_counts[c] > 0]
    missing = [c for c in req_norm if comp_counts[c] == 0]
    cov_ratio = round(len(covered) / max(1, len(req_norm)), 3)
    rubric_ratio = round(with_rubric / len(questions), 3)
    return {
        "required_count": len(req_norm),
        "covered": covered,
        "missing": missing,
        "coverage_ratio": cov_ratio,
        "rubric_coverage_ratio": rubric_ratio,
        "distribution": dict(comp_counts),
        "balanced": len(missing) == 0 and rubric_ratio >= 0.8,
    }


def plan_interview_budget(
    questions: list[dict[str, Any]],
    total_min: int = 60,
    intro_min: int = 5,
    candidate_qa_min: int = 8,
) -> dict[str, Any]:
    if not isinstance(questions, list) or not questions:
        raise ValueError("questions must be a non-empty list.")
    total = max(15, int(total_min))
    intro = max(0, int(intro_min))
    qa = max(0, int(candidate_qa_min))
    avail = total - intro - qa
    if avail <= 0:
        raise ValueError("total_min must exceed intro_min + candidate_qa_min.")

    scheduled: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    used = 0
    for idx, raw in enumerate(questions, start=1):
        if not isinstance(raw, dict):
            continue
        mins = max(2, int(raw.get("minutes") or 10))
        entry = {
            "order": len(scheduled) + 1,
            "competency": str(raw.get("competency") or "general").strip(),
            "minutes": mins,
            "text": _q_text(raw),
            "rubric": str(raw.get("rubric") or "").strip(),
        }
        if used + mins <= avail:
            scheduled.append(entry)
            used += mins
        else:
            deferred.append({"index": idx, "competency": entry["competency"], "minutes": mins, "text": entry["text"]})

    return {
        "total_min": total,
        "intro_min": intro,
        "candidate_qa_min": qa,
        "question_budget_min": avail,
        "allocated_min": used,
        "remaining_min": avail - used,
        "scheduled": scheduled,
        "deferred": deferred,
    }


def build_interview_guide(
    questions: list[dict[str, Any]],
    required_competencies: list[str],
    role: str = "Candidate",
    total_min: int = 60,
) -> dict[str, Any]:
    bias = screen_question_bias(questions)
    cov = check_signal_coverage(questions, required_competencies)
    budget = plan_interview_budget(questions, total_min=total_min)
    ready = (not bias["has_high_risk"]) and (len(cov["missing"]) == 0)
    return {
        "role": str(role or "Candidate").strip(),
        "ready": ready,
        "coverage": cov,
        "bias": bias,
        "budget": budget,
    }


def render_interview_guide(
    questions: list[dict[str, Any]],
    required_competencies: list[str],
    role: str = "Candidate",
    total_min: int = 60,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    guide = build_interview_guide(questions, required_competencies, role=role, total_min=total_min)
    if fmt == "json":
        return {"format": "json", "report": guide}
    lines = [
        f"# Structured Interview Guide: {guide['role']}",
        "",
        f"- **Ready**: `{guide['ready']}` | **Total**: {guide['budget']['total_min']}m (questions {guide['budget']['allocated_min']}m, remaining {guide['budget']['remaining_min']}m)",
        f"- **Competency Coverage**: {round(guide['coverage']['coverage_ratio'] * 100, 1)}% (rubric {round(guide['coverage']['rubric_coverage_ratio'] * 100, 1)}%)",
        f"- **Bias Flags**: {guide['bias']['flagged_count']}",
        "",
        "## Run of Show",
        "",
        f"1. Intro & role context ({guide['budget']['intro_min']}m)",
    ]
    for s in guide["budget"]["scheduled"]:
        lines.append(f"- [{s['minutes']}m] `{s['competency']}`: {s['text']}")
    lines.append(f"- [{guide['budget']['candidate_qa_min']}m] Candidate Q&A")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": guide}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "screen_question_bias":
            res = screen_question_bias(params.get("questions", []))
        elif name == "check_signal_coverage":
            res = check_signal_coverage(params.get("questions", []), params.get("required_competencies", []))
        elif name == "plan_interview_budget":
            res = plan_interview_budget(
                params.get("questions", []), int(params.get("total_min", 60)),
                int(params.get("intro_min", 5)), int(params.get("candidate_qa_min", 8)),
            )
        elif name == "build_interview_guide":
            res = build_interview_guide(
                params.get("questions", []), params.get("required_competencies", []),
                params.get("role", "Candidate"), int(params.get("total_min", 60)),
            )
        elif name == "render_interview_guide":
            res = render_interview_guide(
                params.get("questions", []), params.get("required_competencies", []),
                params.get("role", "Candidate"), int(params.get("total_min", 60)),
                params.get("format", "markdown"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interview Guide CLI")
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
