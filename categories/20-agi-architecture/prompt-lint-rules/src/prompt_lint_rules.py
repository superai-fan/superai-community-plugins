"""Static prompt linter detecting contradictory directives, duplicate sentences, vagueness, and bloat."""

from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-lint-rules"

CONTRADICTION_PAIRS: list[dict[str, Any]] = [
    {
        "code": "brevity_vs_exhaustive",
        "side_a": (r"\bconcise\b", r"\bbrief\b", r"\bshort\b", r"简短", r"简洁"),
        "side_b": (r"\bexhaustive\b", r"\bcomprehensive\b", r"\bdeep[- ]dive\b", r"详尽", r"越详细越好"),
        "message": "Prompt asks for both brevity and exhaustive detail.",
    },
    {
        "code": "json_only_vs_prose",
        "side_a": (r"\bjson\s+only\b", r"\bonly\s+json\b", r"\bno\s+prose\b", r"仅返回\s*json"),
        "side_b": (r"\bexplain\s+your\s+reasoning\b", r"\bconversational\b", r"\bwrite\s+an\s+essay\b", r"详细解释过程"),
        "message": "Strict JSON-only rule conflicts with prose explanation instructions.",
    },
    {
        "code": "cite_vs_no_refs",
        "side_a": (r"\bcite\s+sources\b", r"\balways\s+cite\b", r"必须引用"),
        "side_b": (r"\bno\s+citations\b", r"\bdo\s+not\s+cite\b", r"不要引用"),
        "message": "Conflicting citation requirements detected.",
    },
    {
        "code": "creative_vs_deterministic",
        "side_a": (r"\bbe\s+creative\b", r"\bbrainstorm\s+wildly\b", r"发挥想象"),
        "side_b": (r"\bstrictly\s+literal\b", r"\bverbatim\s+only\b", r"逐字照搬"),
        "message": "Creative/brainstorming instruction conflicts with strictly literal requirement.",
    },
    {
        "code": "no_guess_vs_always_answer",
        "side_a": (r"\bif\s+unsure\b.*\bsay\s+i\s+don't\s+know\b", r"\bdo\s+not\s+guess\b", r"不确定.*拒答"),
        "side_b": (r"\balways\s+give\s+a\s+definitive\s+answer\b", r"\bnever\s+say\s+you\s+don't\s+know\b", r"必须给出确定答案"),
        "message": "Abstention policy conflicts with mandatory definitive-answer demand.",
    },
]

VAGUE_PHRASES = (
    "be nice", "do a good job", "as appropriate", "etc.", "stuff",
    "high quality", "be smart", "make it awesome", "properly", "better",
    "尽可能好", "高质量", "酌情处理", "等等",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_prompt",
        "description": "Run all static prompt checks (contradictions, duplicates, vagueness, output spec, bloat).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "max_tokens": {"type": "integer", "default": 1500},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "detect_contradictions",
        "description": "Detect conflicting directive pairs inside a system or task prompt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "find_duplicate_sentences",
        "description": "Identify exact and near-duplicate sentences causing redundant token bloat.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "similarity_threshold": {"type": "number", "default": 0.72},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "check_output_spec",
        "description": "Verify whether a prompt clearly specifies role, output format, and key constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.2 + punct * 0.35)))


def _split_sentences(prompt: str) -> list[str]:
    parts = re.split(r"(?<=[.!?。！？])\s+|\n+", prompt.strip())
    return [p.strip() for p in parts if len(p.strip()) >= 6]


def _sent_tokens(text: str) -> set[str]:
    low = text.lower()
    return set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", low))


def detect_contradictions(prompt: str) -> dict[str, Any]:
    """Scan prompt text for known conflicting directive pairs."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    hits: list[dict[str, str]] = []
    for pair in CONTRADICTION_PAIRS:
        m_a = next((p for p in pair["side_a"] if re.search(p, prompt, flags=re.IGNORECASE)), None)
        m_b = next((p for p in pair["side_b"] if re.search(p, prompt, flags=re.IGNORECASE)), None)
        if m_a and m_b:
            hits.append({"code": pair["code"], "severity": "high", "message": pair["message"]})
    return {
        "plugin_id": PLUGIN_ID,
        "contradiction_count": len(hits),
        "contradictions": hits,
    }


def find_duplicate_sentences(
    prompt: str,
    similarity_threshold: float = 0.72,
) -> dict[str, Any]:
    """Find exact and near-duplicate sentences within a prompt."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    sents = _split_sentences(prompt)
    thresh = max(0.3, min(1.0, float(similarity_threshold)))
    toks = [_sent_tokens(s) for s in sents]
    dups: list[dict[str, Any]] = []
    wasted_tokens = 0

    for i, j in itertools.combinations(range(len(sents)), 2):
        sa, sb = toks[i], toks[j]
        if not sa or not sb:
            continue
        exact = sents[i].lower() == sents[j].lower()
        sim = 1.0 if exact else (len(sa & sb) / len(sa | sb))
        if sim >= thresh:
            wasted_tokens += _estimate_tokens(sents[j])
            dups.append({
                "kind": "exact" if exact else "near_duplicate",
                "similarity": round(sim, 4),
                "sentence_a": sents[i][:80],
                "sentence_b": sents[j][:80],
            })

    return {
        "plugin_id": PLUGIN_ID,
        "sentence_count": len(sents),
        "duplicate_pair_count": len(dups),
        "estimated_wasted_tokens": wasted_tokens,
        "duplicates": dups,
    }


def check_output_spec(prompt: str) -> dict[str, Any]:
    """Check whether prompt specifies role, output format, and constraint boundaries."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    has_role = re.search(r"\b(you are|act as|role)\b|你是|作为", prompt, re.IGNORECASE) is not None
    has_format = re.search(r"\b(json|markdown|table|bullet|list|xml|yaml|format|return|output)\b|格式|输出", prompt, re.IGNORECASE) is not None
    has_constraints = re.search(r"\b(must|never|do not|limit|max|at most|only)\b|必须|禁止|不要|最多", prompt, re.IGNORECASE) is not None
    missing = []
    if not has_role:
        missing.append("role_definition")
    if not has_format:
        missing.append("output_format")
    if not has_constraints:
        missing.append("constraints")
    return {
        "plugin_id": PLUGIN_ID,
        "has_role": has_role,
        "has_output_format": has_format,
        "has_constraints": has_constraints,
        "missing_elements": missing,
        "complete": len(missing) == 0,
    }


def lint_prompt(prompt: str, max_tokens: int = 1500) -> dict[str, Any]:
    """Run full static prompt lint and emit a 0-100 quality score."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    tokens = _estimate_tokens(prompt)
    contra = detect_contradictions(prompt)
    dups = find_duplicate_sentences(prompt)
    spec = check_output_spec(prompt)

    low = prompt.lower()
    vague_hits = [p for p in VAGUE_PHRASES if p in low]
    bloat = tokens > int(max_tokens)

    score = 100.0
    score -= contra["contradiction_count"] * 22.0
    score -= min(24.0, dups["duplicate_pair_count"] * 10.0)
    score -= min(18.0, len(vague_hits) * 6.0)
    score -= len(spec["missing_elements"]) * 8.0
    if bloat:
        score -= 12.0

    final = round(max(0.0, score), 1)
    grade = "clean" if final >= 85.0 else ("warn" if final >= 65.0 else "needs_rewrite")
    return {
        "plugin_id": PLUGIN_ID,
        "estimated_tokens": tokens,
        "max_tokens": int(max_tokens),
        "token_bloat": bloat,
        "clarity_score": final,
        "grade": grade,
        "contradictions": contra["contradictions"],
        "duplicate_pair_count": dups["duplicate_pair_count"],
        "vague_phrases": vague_hits,
        "missing_spec_elements": spec["missing_elements"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "lint_prompt":
        return lint_prompt(prompt=args["prompt"], max_tokens=int(args.get("max_tokens", 1500)))
    if name == "detect_contradictions":
        return detect_contradictions(prompt=args["prompt"])
    if name == "find_duplicate_sentences":
        return find_duplicate_sentences(
            prompt=args["prompt"],
            similarity_threshold=float(args.get("similarity_threshold", 0.72)),
        )
    if name == "check_output_spec":
        return check_output_spec(prompt=args["prompt"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Prompt Clarity, Contradiction & Bloat QA CLI")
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
