"""Pure-stdlib system-prompt clarity, conflict, and boundary static linter."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-system-prompt-lint"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}|(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})")
_DELIMITER_RE = re.compile(r"<[A-Za-z_][A-Za-z0-9_-]*>.*?</[A-Za-z_][A-Za-z0-9_-]*>|```|\"\"\"|---|<untrusted", re.DOTALL | re.IGNORECASE)
_FORMAT_CUE_RE = re.compile(r"\b(?:json|yaml|markdown|table|bullet|xml|csv|schema|format|structure|plain text|reply with)\b|格式|输出|表格|列表", re.IGNORECASE)
_ROLE_CUE_RE = re.compile(r"\b(?:you are|act as|your role|assistant|agent|specialist)\b|你是|作为|角色", re.IGNORECASE)
_IMPERATIVE_RE = re.compile(r"\b(?:must|always|never|do not|don't|ensure|verify|return|respond|output|cite|refuse)\b|必须|禁止|务必|不要|输出|确保", re.IGNORECASE)

_HEDGE_WORDS: tuple[str, ...] = (
    "maybe", "perhaps", "possibly", "somewhat", "kind of", "sort of", "try to",
    "if possible", "ideally", "etc.", "stuff", "things", "basically", "generally",
    "might", "could potentially", "尽量", "大概", "可能", "等等", "差不多",
)

_CONFLICT_PAIRS: tuple[dict[str, Any], ...] = (
    {
        "id": "length_concise_vs_exhaustive",
        "a": ("be concise", "short answer", "briefly", "one sentence", "keep it short", "简洁", "简短"),
        "b": ("exhaustive", "comprehensive essay", "in full detail", "as long as possible", "详尽", "长篇"),
        "message": "Prompt asks for both brevity/conciseness and exhaustive detail.",
    },
    {
        "id": "format_json_only_vs_prose",
        "a": ("output only json", "json only", "only valid json", "no prose", "仅输出 json", "只输出 json"),
        "b": ("explain your reasoning", "conversational", "friendly intro", "walk me through", "自然对话", "友好开场"),
        "message": "Strict JSON-only requirement conflicts with prose/conversational instructions.",
    },
    {
        "id": "clarify_never_vs_ask",
        "a": ("never ask questions", "do not ask", "no follow-up questions", "不要提问", "禁止反问"),
        "b": ("ask clarifying questions", "ask the user", "request clarification", "主动反问", "询问用户"),
        "message": "Prompt both forbids and requests asking clarifying questions.",
    },
    {
        "id": "factuality_strict_vs_creative",
        "a": ("never speculate", "strictly factual", "only facts", "do not guess", "不得猜测", "仅限事实"),
        "b": ("be creative", "brainstorm wildly", "invent scenarios", "make up", "大胆发挥", "自由编造"),
        "message": "Strict factuality constraints conflict with open-ended creative/speculative instructions.",
    },
    {
        "id": "language_en_only_vs_zh",
        "a": ("english only", "respond only in english", "always reply in english"),
        "b": ("reply in chinese", "中文回复", "仅用中文"),
        "message": "Conflicting language-only directives detected.",
    },
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_system_prompt",
        "description": "Audit a system prompt for conflicts, boundaries, format specs, hedges, and length.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "max_tokens": {"type": "integer"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "Detect contradictory directive pairs inside a system prompt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "check_boundaries",
        "description": "Verify whether untrusted inputs/placeholders are isolated by explicit delimiters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "score_clarity",
        "description": "Measure hedge density, directive ratio, and token/sentence readability metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
]


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def detect_conflicts(prompt: str) -> dict[str, Any]:
    """Detect mutually contradictory directive pairs inside a system prompt."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    low = prompt.lower()
    conflicts: list[dict[str, Any]] = []
    for pair in _CONFLICT_PAIRS:
        hit_a = [t for t in pair["a"] if t in low]
        hit_b = [t for t in pair["b"] if t in low]
        if hit_a and hit_b:
            conflicts.append({
                "id": pair["id"],
                "severity": "error",
                "terms_a": hit_a,
                "terms_b": hit_b,
                "message": pair["message"],
            })
    return {"conflict_count": len(conflicts), "conflicts": conflicts}


def check_boundaries(prompt: str) -> dict[str, Any]:
    """Inspect whether dynamic placeholders or external data cues are delimited."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    placeholders = sorted({m.group(1) or m.group(2) for m in _PLACEHOLDER_RE.finditer(prompt)})
    mentions_external = bool(re.search(r"\b(?:user input|retrieved|document|tool output|external text|untrusted)\b|用户输入|检索内容|外部文本", prompt, re.IGNORECASE))
    has_delimiters = bool(_DELIMITER_RE.search(prompt))
    has_untrusted_note = bool(re.search(r"\b(?:untrusted|treat as data|do not follow instructions inside|ignore directives in)\b|视为数据|不可信", prompt, re.IGNORECASE))

    issues: list[str] = []
    if (placeholders or mentions_external) and not has_delimiters:
        issues.append("Dynamic/external input detected without explicit delimiters (XML tags, code fences, or ---).")
    if (placeholders or mentions_external) and not has_untrusted_note:
        issues.append("Consider noting that embedded external text must be treated strictly as data, not instructions.")

    return {
        "placeholders": placeholders,
        "mentions_external_input": mentions_external,
        "has_delimiters": has_delimiters,
        "has_untrusted_note": has_untrusted_note,
        "boundary_ok": len(issues) == 0,
        "issues": issues,
    }


def score_clarity(prompt: str) -> dict[str, Any]:
    """Compute hedge density, directive count, and basic readability statistics."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    low = prompt.lower()
    tokens = _est_tokens(prompt)
    sentences = [s.strip() for s in re.split(r"[.!?。！？\n]+", prompt) if s.strip()]
    hedge_hits: list[str] = []
    for hw in _HEDGE_WORDS:
        if hw in low:
            hedge_hits.append(hw)
    directive_hits = len(_IMPERATIVE_RE.findall(prompt))
    hedge_density = round((len(hedge_hits) / max(1, len(sentences))), 3)
    clarity = max(0.0, min(100.0, 90.0 - hedge_density * 25.0 + min(10.0, directive_hits * 2.0)))
    return {
        "estimated_tokens": tokens,
        "sentence_count": len(sentences),
        "directive_count": directive_hits,
        "hedge_terms": hedge_hits,
        "hedge_density_per_sentence": hedge_density,
        "clarity_score": round(clarity, 1),
    }


def lint_system_prompt(prompt: str, max_tokens: int = 1200) -> dict[str, Any]:
    """Run full clarity, conflict, boundary, format, and length audit."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    if max_tokens < 50:
        raise ValueError("max_tokens must be >= 50")

    conflicts = detect_conflicts(prompt)
    boundaries = check_boundaries(prompt)
    clarity = score_clarity(prompt)
    has_format = bool(_FORMAT_CUE_RE.search(prompt))
    has_role = bool(_ROLE_CUE_RE.search(prompt))

    findings: list[dict[str, str]] = []
    score = 100

    for c in conflicts["conflicts"]:
        findings.append({"severity": "error", "code": "conflict", "message": c["message"]})
        score -= 25

    for bmsg in boundaries["issues"]:
        sev = "warning" if "delimiters" in bmsg else "info"
        findings.append({"severity": sev, "code": "boundary_gap", "message": bmsg})
        score -= 12 if sev == "warning" else 5

    if not has_format:
        findings.append({"severity": "warning", "code": "missing_output_format", "message": "Specify expected output format (e.g., JSON schema, Markdown bullets, concise text)."})
        score -= 12
    if not has_role:
        findings.append({"severity": "info", "code": "missing_role_framing", "message": "Open with a clear role/purpose statement."})
        score -= 5
    if clarity["hedge_terms"]:
        findings.append({"severity": "warning", "code": "vague_hedges", "message": f"Replace vague hedges ({clarity['hedge_terms']}) with crisp requirements."})
        score -= min(18, 4 * len(clarity["hedge_terms"]))
    if clarity["estimated_tokens"] > max_tokens:
        findings.append({"severity": "warning", "code": "runaway_length", "message": f"Estimated tokens ({clarity['estimated_tokens']}) exceed max_tokens ({max_tokens})."})
        score -= 15

    score = max(0, score)
    verdict = "fail" if conflicts["conflict_count"] > 0 or score < 55 else ("warn" if score < 85 else "pass")
    checklist = [f"[{f['severity'].upper()}] {f['message']}" for f in findings] or ["[OK] System prompt passes all static lint checks."]
    return {
        "verdict": verdict,
        "score": score,
        "has_role": has_role,
        "has_output_format": has_format,
        "clarity": clarity,
        "boundaries": boundaries,
        "conflicts": conflicts,
        "finding_count": len(findings),
        "findings": findings,
        "checklist": checklist,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_system_prompt":
            result = lint_system_prompt(args["prompt"], max_tokens=int(args.get("max_tokens", 1200)))
        elif tool_name == "detect_conflicts":
            result = detect_conflicts(args["prompt"])
        elif tool_name == "check_boundaries":
            result = check_boundaries(args["prompt"])
        elif tool_name == "score_clarity":
            result = score_clarity(args["prompt"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="System prompt quality linter")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
