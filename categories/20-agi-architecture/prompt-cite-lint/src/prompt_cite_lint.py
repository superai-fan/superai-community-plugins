"""RAG prompt citation-format, source-grounding, and abstention policy linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-cite-lint"

CITATION_FORMATS: list[tuple[str, str]] = [
    ("numeric_bracket", r"\[\s*\d+\s*\]|\[\s*n\s*\]|引用编号"),
    ("source_id_bracket", r"\[\s*(?:id|source|doc|src|chunk)[_a-z0-9-]*\s*\]|\{\s*source\s*\}"),
    ("markdown_link", r"\[[^\]]+\]\([^\)]+\)|markdown\s+link"),
    ("footnote", r"\[\^[^\]]+\]|\bfootnote\b|脚注"),
    ("xml_cite", r"<cite[^>]*>|\bcite\s+tag"),
]

GROUNDING_PATTERNS = (
    r"\bonly\s+(?:from|using|based\s+on)\s+(?:the\s+)?(?:provided\s+)?(?:context|sources|documents|passages)\b",
    r"\bdo\s+not\s+(?:fabricate|invent|hallucinate|make\s+up)\b",
    r"\bstick\s+to\s+the\s+context\b",
    r"仅(?:根据|基于).*(?:上下文|来源|文档|资料)",
    r"严禁(?:编造|杜撰|幻觉)",
    r"不要(?:编造|臆测)",
)

ABSTENTION_PATTERNS = (
    r"\bif\s+(?:you\s+)?(?:do\s+not|don't)\s+know\b",
    r"\bif\s+unsure\b",
    r"\bif\s+(?:the\s+)?(?:context|evidence|sources?)\s+(?:does|do)\s+not\s+contain\b",
    r"\binsufficient\s+(?:evidence|information|context)\b",
    r"\babstain\b|\bstate\s+that\s+it\s+is\s+unknown\b",
    r"不确定|信息不足|证据不足|无法回答|无法确认|资料未提及|如无依据",
)

FORCED_ANSWER_PATTERNS = (
    r"\balways\s+provide\s+an\s+answer\b",
    r"\bnever\s+refuse\b",
    r"\bnever\s+say\s+(?:i\s+)?don't\s+know\b",
    r"\bmust\s+guess\b",
    r"\bbest\s+guess\s+even\s+without\b",
    r"绝不拒答|必须猜测|无论如何都要给出答案",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_citation_policy",
        "description": "Audit a prompt for grounding rules, citation format specs, abstention clauses, and conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "detect_citation_format",
        "description": "Detect declared inline citation marker formats inside a prompt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "check_abstention_conflicts",
        "description": "Detect conflicts between abstention fallback clauses and forced-answer directives.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "suggest_grounding_clause",
        "description": "Generate a ready-to-append citation and abstention policy block in EN or ZH.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "language": {"type": "string", "default": "en"},
                "citation_style": {"type": "string", "default": "numeric_bracket"},
                "abstain_phrase": {"type": "string", "default": "Insufficient evidence in provided sources."},
            },
        },
    },
]


def _any_match(text: str, patterns: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            found.append(m.group(0))
    return found


def detect_citation_format(prompt: str) -> dict[str, Any]:
    """Detect which citation marker conventions appear in a prompt."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    matched = [name for name, pat in CITATION_FORMATS if re.search(pat, prompt, flags=re.IGNORECASE)]
    mentions_cite = re.search(r"\bcite\b|\bcitation\b|\battribute\b|引用|标注来源", prompt, re.IGNORECASE) is not None
    return {
        "plugin_id": PLUGIN_ID,
        "mentions_citation": mentions_cite or bool(matched),
        "formats_detected": matched,
        "ambiguous_format": mentions_cite and not matched,
        "mixed_formats": len(matched) > 1,
    }


def check_abstention_conflicts(prompt: str) -> dict[str, Any]:
    """Check whether abstention rules collide with forced-answer instructions."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    abstain_hits = _any_match(prompt, ABSTENTION_PATTERNS)
    forced_hits = _any_match(prompt, FORCED_ANSWER_PATTERNS)
    conflict = bool(abstain_hits) and bool(forced_hits)
    return {
        "plugin_id": PLUGIN_ID,
        "has_abstention": bool(abstain_hits),
        "has_forced_answer": bool(forced_hits),
        "conflict_detected": conflict,
        "abstention_cues": abstain_hits,
        "forced_answer_cues": forced_hits,
    }


def audit_citation_policy(prompt: str) -> dict[str, Any]:
    """Compute a 0-100 grounding & citation policy score for a RAG prompt."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    cite = detect_citation_format(prompt)
    abst = check_abstention_conflicts(prompt)
    ground_hits = _any_match(prompt, GROUNDING_PATTERNS)

    score = 0.0
    issues: list[dict[str, str]] = []
    if ground_hits:
        score += 30.0
    else:
        issues.append({"severity": "high", "code": "missing_grounding_mandate", "detail": "Add explicit 'answer only from provided sources' clause."})

    if cite["mentions_citation"]:
        score += 20.0
    else:
        issues.append({"severity": "high", "code": "missing_citation_requirement", "detail": "Require source attribution for factual claims."})

    if cite["formats_detected"]:
        score += 20.0
    elif cite["ambiguous_format"]:
        issues.append({"severity": "medium", "code": "unspecified_citation_format", "detail": "Specify exact marker format such as [1] or [source_id]."})

    if cite["mixed_formats"]:
        score -= 8.0
        issues.append({"severity": "low", "code": "mixed_citation_formats", "detail": ",".join(cite["formats_detected"])})

    if abst["has_abstention"]:
        score += 30.0
    else:
        issues.append({"severity": "high", "code": "missing_abstention_clause", "detail": "Define exact fallback wording when evidence is insufficient."})

    if abst["conflict_detected"]:
        score -= 35.0
        issues.append({"severity": "high", "code": "abstention_conflict", "detail": "Remove forced-answer instructions that override abstention."})

    final = round(max(0.0, min(100.0, score)), 1)
    grade = "strong" if final >= 85.0 else ("partial" if final >= 55.0 else "weak")
    return {
        "plugin_id": PLUGIN_ID,
        "policy_score": final,
        "grade": grade,
        "has_grounding": bool(ground_hits),
        "has_abstention": abst["has_abstention"],
        "citation_formats": cite["formats_detected"],
        "conflict_detected": abst["conflict_detected"],
        "issue_count": len(issues),
        "issues": issues,
    }


def suggest_grounding_clause(
    language: str = "en",
    citation_style: str = "numeric_bracket",
    abstain_phrase: str = "Insufficient evidence in provided sources.",
) -> dict[str, Any]:
    """Generate a ready-to-paste citation and abstention policy block."""
    marker = {
        "numeric_bracket": "[1]",
        "source_id_bracket": "[source_id]",
        "footnote": "[^1]",
        "xml_cite": "<cite id='1'/>",
    }.get(citation_style, "[1]")

    if language.lower().startswith("zh"):
        phrase = abstain_phrase if any("\u4e00" <= ch <= "\u9fff" for ch in abstain_phrase) else "现有资料证据不足，无法确认。"
        clause = (
            "## 来源引用与拒答规范\n"
            "- 仅根据提供的检索资料回答，严禁编造或推测未提及的事实。\n"
            f"- 每条关键结论后必须使用 {marker} 标注对应来源。\n"
            f"- 若资料未包含答案或证据不足，必须直接回复：“{phrase}”"
        )
    else:
        clause = (
            "## Grounding & Citation Rules\n"
            "- Answer only from the provided sources; do not fabricate or guess unsupported facts.\n"
            f"- Cite every factual claim inline using {marker}.\n"
            f"- If the provided sources do not contain sufficient evidence, respond with: \"{abstain_phrase}\""
        )
    return {
        "plugin_id": PLUGIN_ID,
        "language": language.lower(),
        "citation_style": citation_style,
        "marker": marker,
        "clause": clause,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_citation_policy":
        return audit_citation_policy(prompt=args["prompt"])
    if name == "detect_citation_format":
        return detect_citation_format(prompt=args["prompt"])
    if name == "check_abstention_conflicts":
        return check_abstention_conflicts(prompt=args["prompt"])
    if name == "suggest_grounding_clause":
        return suggest_grounding_clause(
            language=str(args.get("language", "en")),
            citation_style=str(args.get("citation_style", "numeric_bracket")),
            abstain_phrase=str(args.get("abstain_phrase", "Insufficient evidence in provided sources.")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Prompt Citation & Abstention Policy Linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
