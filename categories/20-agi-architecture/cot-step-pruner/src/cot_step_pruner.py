"""Chain-of-thought reasoning trace redundancy detector, step pruner, and minimal skeleton extractor."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cot-step-pruner"

FILLER_PATTERNS = (
    r"^\s*(?:let me|let's|hmm|wait|okay|alright|well|now let me|first let me)\s+(?:think|check|review|double[- ]check|re[- ]read|consider|pause)",
    r"^\s*(?:让我|先让我|我再|嗯|好的|等一下)(?:想一想|思考|检查|确认|回顾)",
)
CONCLUSION_MARKERS = ("therefore", "thus", "hence", "so the answer", "final answer", "in conclusion", "result is", "因此", "所以", "最终答案", "结论是")
STOPWORDS = frozenset({"the", "a", "an", "and", "or", "is", "are", "was", "to", "of", "in", "on", "for", "with", "that", "this", "it"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "prune_trace",
        "description": "Prune filler, duplicate, and circular recheck steps from a reasoning trace while preserving conclusions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "string"}},
                "dup_threshold": {"type": "number", "default": 0.72},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "extract_skeleton",
        "description": "Extract a minimal numbered reasoning skeleton from a verbose chain-of-thought trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "string"}},
                "dup_threshold": {"type": "number", "default": 0.72},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "analyze_redundancy",
        "description": "Compute repetition ratio, filler count, and compressibility score for reasoning steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "string"}},
                "dup_threshold": {"type": "number", "default": 0.72},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "compare_traces",
        "description": "Compare two reasoning traces for token efficiency, step count, and numeric conclusion parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_steps": {"type": "array", "items": {"type": "string"}},
                "candidate_steps": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["baseline_steps", "candidate_steps"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4))) if text.strip() else 0


def _tokenize(text: str) -> set[str]:
    ascii_t = {w for w in re.findall(r"[a-z0-9_]+", text.lower()) if w not in STOPWORDS and len(w) > 0}
    cjk_t: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.add(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.add(run[i : i + 2])
    return ascii_t | cjk_t


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def _is_conclusion(text: str) -> bool:
    low = text.lower()
    return any(m in low for m in CONCLUSION_MARKERS)


def _is_filler(text: str) -> bool:
    if re.search(r"\d", text) or "=" in text or _is_conclusion(text):
        return False
    return any(re.search(pat, text, re.IGNORECASE) is not None for pat in FILLER_PATTERNS)


def _extract_numeric_tokens(text: str) -> set[str]:
    return set(re.findall(r"-?\d+(?:\.\d+)?", text))


def _check_numeric_preservation(orig_steps: list[str], kept_steps: list[dict[str, Any]]) -> dict[str, Any]:
    orig_nums: set[str] = set()
    for s in orig_steps:
        orig_nums.update(_extract_numeric_tokens(str(s)))
    kept_nums: set[str] = set()
    for k in kept_steps:
        kept_nums.update(_extract_numeric_tokens(str(k.get("text", ""))))
    dropped = sorted(orig_nums - kept_nums)
    return {
        "original_number_count": len(orig_nums),
        "preserved_number_count": len(orig_nums) - len(dropped),
        "dropped_numbers": dropped,
        "all_numbers_preserved": len(dropped) == 0,
    }


def prune_trace(steps: list[str], dup_threshold: float = 0.72) -> dict[str, Any]:
    """Classify and prune redundant steps from a chain-of-thought trace."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    kept = []
    pruned = []
    kept_toks: list[tuple[int, set[str]]] = []

    for idx, raw_step in enumerate(steps, start=1):
        text = str(raw_step).strip()
        if not text:
            pruned.append({"step": idx, "kind": "empty", "text": text})
            continue
        is_last = idx == len(steps)
        if not is_last and not _is_conclusion(text) and _is_filler(text):
            pruned.append({"step": idx, "kind": "filler", "text": text})
            continue

        toks = _tokenize(text)
        dup_of = None
        best_sim = 0.0
        for k_idx, k_toks in kept_toks:
            sim = _jaccard(toks, k_toks)
            if sim >= dup_threshold:
                dup_of = k_idx
                best_sim = sim
                break

        if dup_of is not None and not is_last and not _is_conclusion(text):
            kind = "circular_recheck" if (idx - dup_of) >= 2 else "duplicate"
            pruned.append({"step": idx, "kind": kind, "duplicate_of": dup_of, "similarity": round(best_sim, 4), "text": text})
            continue

        kept.append({"step": idx, "kind": "conclusion" if (_is_conclusion(text) or is_last) else "essential", "tokens": _estimate_tokens(text), "text": text})
        kept_toks.append((idx, toks))

    orig_toks = sum(_estimate_tokens(str(s)) for s in steps)
    kept_tok_sum = sum(k["tokens"] for k in kept)
    saved = max(0, orig_toks - kept_tok_sum)
    return {
        "plugin_id": PLUGIN_ID,
        "original_step_count": len(steps),
        "kept_step_count": len(kept),
        "pruned_step_count": len(pruned),
        "original_tokens": orig_toks,
        "kept_tokens": kept_tok_sum,
        "tokens_saved": saved,
        "savings_ratio": round(saved / max(1, orig_toks), 4),
        "numeric_preservation": _check_numeric_preservation(steps, kept),
        "kept": kept,
        "pruned": pruned,
    }


def extract_skeleton(steps: list[str], dup_threshold: float = 0.72) -> dict[str, Any]:
    """Extract a minimal numbered reasoning skeleton from verbose steps."""
    res = prune_trace(steps, dup_threshold=dup_threshold)
    lines = [f"{i}. {item['text']}" for i, item in enumerate(res["kept"], start=1)]
    return {
        "plugin_id": PLUGIN_ID,
        "skeleton_step_count": len(lines),
        "savings_ratio": res["savings_ratio"],
        "skeleton_text": "\n".join(lines),
    }


def analyze_redundancy(steps: list[str], dup_threshold: float = 0.72) -> dict[str, Any]:
    """Compute redundancy breakdown and compressibility score for a trace."""
    res = prune_trace(steps, dup_threshold=dup_threshold)
    kind_counts: dict[str, int] = {}
    for p in res["pruned"]:
        k = p["kind"]
        kind_counts[k] = kind_counts.get(k, 0) + 1
    ratio = round(res["pruned_step_count"] / max(1, res["original_step_count"]), 4)
    return {
        "plugin_id": PLUGIN_ID,
        "step_count": res["original_step_count"],
        "redundant_step_count": res["pruned_step_count"],
        "redundancy_ratio": ratio,
        "token_savings_ratio": res["savings_ratio"],
        "pruned_by_kind": kind_counts,
        "efficiency_score": round(100.0 * (1.0 - ratio), 2),
    }


def compare_traces(baseline_steps: list[str], candidate_steps: list[str]) -> dict[str, Any]:
    """Compare two reasoning traces on step/token efficiency and final numeric parity."""
    b_stats = analyze_redundancy(baseline_steps)
    c_stats = analyze_redundancy(candidate_steps)
    b_toks = sum(_estimate_tokens(str(s)) for s in baseline_steps)
    c_toks = sum(_estimate_tokens(str(s)) for s in candidate_steps)
    b_nums = set(re.findall(r"-?\d+(?:\.\d+)?", str(baseline_steps[-1]))) if baseline_steps else set()
    c_nums = set(re.findall(r"-?\d+(?:\.\d+)?", str(candidate_steps[-1]))) if candidate_steps else set()
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_tokens": b_toks,
        "candidate_tokens": c_toks,
        "token_delta": c_toks - b_toks,
        "step_delta": len(candidate_steps) - len(baseline_steps),
        "efficiency_delta": round(c_stats["efficiency_score"] - b_stats["efficiency_score"], 2),
        "conclusion_numbers_match": b_nums == c_nums,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "prune_trace":
        return prune_trace(steps=args["steps"], dup_threshold=float(args.get("dup_threshold", 0.72)))
    if name == "extract_skeleton":
        return extract_skeleton(steps=args["steps"], dup_threshold=float(args.get("dup_threshold", 0.72)))
    if name == "analyze_redundancy":
        return analyze_redundancy(steps=args["steps"], dup_threshold=float(args.get("dup_threshold", 0.72)))
    if name == "compare_traces":
        return compare_traces(baseline_steps=args["baseline_steps"], candidate_steps=args["candidate_steps"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Reasoning Trace Redundancy & Step Pruner CLI")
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
