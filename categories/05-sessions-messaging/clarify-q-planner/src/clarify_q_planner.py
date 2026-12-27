"""Pure-stdlib request ambiguity detector and ranked clarifying-question planner."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-clarify-q-planner"

_VAGUE_TERMS_EN: tuple[str, ...] = (
    "fast", "faster", "soon", "asap", "better", "improve", "optimize", "some",
    "several", "many", "few", "reasonable", "appropriate", "simple", "easy",
    "scalable", "clean", "modern", "robust", "efficient", "flexible", "good enough",
)
_VAGUE_TERMS_ZH: tuple[str, ...] = (
    "尽快", "更好", "优化", "快一点", "合理", "适当", "一些", "若干", "简单",
    "稳定", "高效", "灵活", "完善", "差不多", "美观", "智能",
)

_DIMENSIONS: dict[str, dict[str, Any]] = {
    "scope": {
        "weight": 20,
        "patterns": (
            r"\b(?:only|exclude|excluding|include|including|in scope|out of scope|specifically|for the \w+ page|endpoint|module|service|component|api)\b",
            r"仅限于|不包含|包括|范围|模块|接口|页面",
        ),
        "q_en": "Which exact components, users, or workflows are in scope (and what is explicitly out of scope)?",
        "q_zh": "本次需求的具体范围包含哪些模块、页面或用户群体，哪些明确不包含？",
    },
    "constraints": {
        "weight": 18,
        "patterns": (
            r"\b(?:must not|cannot|can't|constraint|limit|budget|max|min|read-only|no downtime|without|compatible with|using)\b",
            r"不能|必须|限制|预算|兼容|无停机|只读|上限|下限|约束",
        ),
        "q_en": "What hard constraints apply (budget, compatibility, security rules, or prohibited changes)?",
        "q_zh": "有哪些硬性约束（例如预算、兼容性、安全要求或不可改动项）？",
    },
    "metrics": {
        "weight": 18,
        "patterns": (
            r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|sec|seconds|min|minutes|mb|gb|kb|rps|qps|users|rows|x)\b|\b(?:under|below|above|at least|less than|kpi|target|sla|slo|metric)\b",
            r"低于|高于|至少|不超过|指标|目标值|成功率|延迟|吞吐",
        ),
        "q_en": "How will success be measured (numeric target, latency/accuracy threshold, or acceptance criteria)?",
        "q_zh": "验收标准或量化指标是什么（例如延迟阈值、准确率、成功率等）？",
    },
    "format": {
        "weight": 14,
        "patterns": (
            r"\b(?:json|csv|markdown|md|html|pdf|svg|yaml|xml|table|chart|report|email|slack|pr|patch|diff|summary|list|bullet)\b",
            r"格式|表格|图表|报告|清单|摘要|文档|文件",
        ),
        "q_en": "What output format or deliverable structure do you need (JSON, Markdown table, report, patch)?",
        "q_zh": "期望的输出格式或交付物形态是什么（例如 JSON、Markdown 表格、文档、补丁）？",
    },
    "deadline": {
        "weight": 12,
        "patterns": (
            r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b(?:by|before|deadline|due|today|tomorrow|eod|eow|this week|next week|monday|tuesday|wednesday|thursday|friday|sprint|q[1-4])\b",
            r"截止|今天|明天|本周|下周|月底|\d+月\d+日|周[一二三四五日天]",
        ),
        "q_en": "What is the target deadline or milestone date for this deliverable?",
        "q_zh": "这个需求的目标截止日期或里程碑时间是什么？",
    },
    "audience": {
        "weight": 9,
        "patterns": (
            r"\b(?:for (?:finance|engineering|support|ops|exec|executives|customers|users|legal|sales|team|developers|beginners)|audience|stakeholder)\b",
            r"面向|给(?:财务|研发|客服|运维|老板|客户|用户|销售|法务)|受众",
        ),
        "q_en": "Who is the primary audience (end users, engineers, support team, or executives)?",
        "q_zh": "主要受众是谁（例如终端用户、研发工程师、客服团队或管理层）？",
    },
    "edge_cases": {
        "weight": 9,
        "patterns": (
            r"\b(?:edge case|fallback|empty|null|error|invalid|timeout|retry|missing|duplicate|overflow|failure|exception)\b",
            r"边界|异常|空值|失败|重试|兜底|超时|重复|报错",
        ),
        "q_en": "How should edge cases be handled (empty input, errors, timeouts, or conflicting records)?",
        "q_zh": "异常与边界情况该如何处理（如空输入、超时、错误或重复数据）？",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_request_ambiguity",
        "description": "Score request ambiguity across 7 specification dimensions and flag vague terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "string"},
            },
            "required": ["request"],
        },
    },
    {
        "name": "plan_clarifying_questions",
        "description": "Return top-K ranked clarifying questions for an underspecified request.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "string"},
                "top_k": {"type": "integer"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["request"],
        },
    },
    {
        "name": "check_clarification_resolution",
        "description": "Evaluate whether user follow-up answers resolve previously identified ambiguity gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "string"},
                "answers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["request", "answers"],
        },
    },
    {
        "name": "detect_vague_terms",
        "description": "Extract unquantified or subjective words from a request or ticket.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "render_intake_checklist",
        "description": "Render ambiguity scorecard and ranked clarifying questions as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "string"},
                "top_k": {"type": "integer"},
                "language": {"type": "string", "enum": ["en", "zh"]},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
            },
            "required": ["request"],
        },
    },
]


def detect_vague_terms(text: str) -> dict[str, Any]:
    """Identify vague, subjective, or unquantified terms needing clarification."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    low = text.lower()
    hits: list[str] = []
    for term in _VAGUE_TERMS_EN:
        if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", low):
            hits.append(term)
    for term in _VAGUE_TERMS_ZH:
        if term in text:
            hits.append(term)
    return {
        "vague_count": len(hits),
        "terms": hits,
    }


def score_request_ambiguity(request: str) -> dict[str, Any]:
    """Score request ambiguity (0=clear, 100=very ambiguous) across 7 dimensions."""
    if not isinstance(request, str) or not request.strip():
        raise ValueError("request must be a non-empty string")
    text = request.strip()
    low = text.lower()

    specified: list[str] = []
    missing: list[str] = []
    clarity_points = 0
    for dim, spec in _DIMENSIONS.items():
        en_pat, zh_pat = spec["patterns"]
        if re.search(en_pat, low, re.IGNORECASE) or re.search(zh_pat, text):
            specified.append(dim)
            clarity_points += int(spec["weight"])
        else:
            missing.append(dim)

    vague = detect_vague_terms(text)
    vague_penalty = min(20, vague["vague_count"] * 5)
    word_count = len(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", text))
    short_penalty = 12 if word_count < 6 else 0

    clarity_score = max(0, min(100, clarity_points - vague_penalty - short_penalty))
    ambiguity_score = 100 - clarity_score
    grade = "A" if ambiguity_score <= 20 else "B" if ambiguity_score <= 40 else "C" if ambiguity_score <= 60 else "D" if ambiguity_score <= 80 else "F"
    return {
        "word_count": word_count,
        "clarity_score": clarity_score,
        "ambiguity_score": ambiguity_score,
        "readiness_grade": grade,
        "ready_to_execute": ambiguity_score <= 35,
        "specified_dimensions": specified,
        "missing_dimensions": missing,
        "vague_terms": vague["terms"],
    }


def plan_clarifying_questions(
    request: str,
    top_k: int = 4,
    language: str = "en",
) -> dict[str, Any]:
    """Generate top-K prioritized clarifying questions for missing dimensions and vague phrases."""
    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    if language not in ("en", "zh"):
        raise ValueError("language must be 'en' or 'zh'")
    scored = score_request_ambiguity(request)
    candidates: list[dict[str, Any]] = []

    for dim in scored["missing_dimensions"]:
        spec = _DIMENSIONS[dim]
        priority = "high" if spec["weight"] >= 18 else "medium" if spec["weight"] >= 12 else "low"
        candidates.append({
            "dimension": dim,
            "priority": priority,
            "impact_weight": spec["weight"],
            "question": spec["q_zh"] if language == "zh" else spec["q_en"],
        })

    if scored["vague_terms"]:
        joined = ", ".join(scored["vague_terms"][:4])
        q_txt = (
            f"请将以下模糊表述量化或明确：{joined}。"
            if language == "zh"
            else f"Could you quantify or define these vague terms: {joined}?"
        )
        candidates.append({
            "dimension": "vague_language",
            "priority": "high",
            "impact_weight": 17,
            "question": q_txt,
        })

    candidates.sort(key=lambda c: (-c["impact_weight"], c["dimension"]))
    selected = candidates[:top_k]
    return {
        "ambiguity_score": scored["ambiguity_score"],
        "readiness_grade": scored["readiness_grade"],
        "total_gaps": len(candidates),
        "question_count": len(selected),
        "questions": selected,
    }


def check_clarification_resolution(request: str, answers: list[str]) -> dict[str, Any]:
    """Measure how much follow-up user answers reduce request ambiguity."""
    if not isinstance(answers, list):
        raise ValueError("answers must be a list of strings")
    before = score_request_ambiguity(request)
    combined = request.strip() + "\n" + "\n".join(str(a).strip() for a in answers if str(a).strip())
    after = score_request_ambiguity(combined)
    resolved = [d for d in before["missing_dimensions"] if d in after["specified_dimensions"]]
    return {
        "ambiguity_before": before["ambiguity_score"],
        "ambiguity_after": after["ambiguity_score"],
        "ambiguity_reduction": before["ambiguity_score"] - after["ambiguity_score"],
        "resolved_dimensions": resolved,
        "remaining_missing": after["missing_dimensions"],
        "ready_to_execute": after["ready_to_execute"],
    }


def render_intake_checklist(
    request: str,
    top_k: int = 4,
    language: str = "en",
    fmt: str = "markdown",
) -> dict[str, Any]:
    """Render ambiguity report and ranked clarifying questions as Markdown or JSON."""
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    scored = score_request_ambiguity(request)
    plan = plan_clarifying_questions(request, top_k=top_k, language=language)
    if fmt == "json":
        obj = {"scorecard": scored, "questions": plan["questions"]}
        return {"format": "json", "rendered": json.dumps(obj, ensure_ascii=False, indent=2)}

    lines = [
        "# Clarifying Question Checklist",
        f"- **Ambiguity Score**: {scored['ambiguity_score']}/100 (Grade **{scored['readiness_grade']}**)",
        f"- **Specified**: {', '.join(scored['specified_dimensions']) or 'none'}",
        f"- **Missing**: {', '.join(scored['missing_dimensions']) or 'none'}",
    ]
    if scored["vague_terms"]:
        lines.append(f"- **Vague Terms**: {', '.join(scored['vague_terms'])}")
    lines.append("")
    lines.append("## Ranked Clarifying Questions")
    if not plan["questions"]:
        lines.append("- _Request is sufficiently clear; no questions needed._")
    else:
        for idx, q in enumerate(plan["questions"], start=1):
            lines.append(f"{idx}. **[{q['priority'].upper()}]** ({q['dimension']}) {q['question']}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "score_request_ambiguity":
            result = score_request_ambiguity(payload["request"])
        elif name == "plan_clarifying_questions":
            result = plan_clarifying_questions(
                payload["request"],
                int(payload.get("top_k", 4)),
                str(payload.get("language", "en")),
            )
        elif name == "check_clarification_resolution":
            result = check_clarification_resolution(payload["request"], payload["answers"])
        elif name == "detect_vague_terms":
            result = detect_vague_terms(payload["text"])
        elif name == "render_intake_checklist":
            result = render_intake_checklist(
                payload["request"],
                int(payload.get("top_k", 4)),
                str(payload.get("language", "en")),
                str(payload.get("fmt", "markdown")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Request ambiguity detector and clarifying-question planner")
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
