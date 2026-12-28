"""Prompt compression fidelity auditor checking negations, numbers, variables, and constraint retention."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-compress-qa"

NEGATION_WORDS = ("not", "never", "no", "forbid", "forbidden", "avoid", "without", "ban", "禁止", "不得", "不要", "严禁", "避免")
CONSTRAINT_WORDS = ("must", "always", "only", "strictly", "require", "required", "json", "schema", "必须", "仅限", "严格")
FILLER_PHRASES = (
    r"\bplease\s+",
    r"\bkindly\s+",
    r"\bin order to\b",
    r"\bit is important that you\s+",
    r"\bmake sure that you\s+",
    r"\bvery\s+",
    r"\bbasically\s+",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_compression",
        "description": "Audit a compressed prompt against the original for token savings and preservation of critical elements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original": {"type": "string"},
                "compressed": {"type": "string"},
                "min_fidelity": {"type": "number", "default": 0.85},
            },
            "required": ["original", "compressed"],
        },
    },
    {
        "name": "check_critical_invariants",
        "description": "Verify that explicit mandatory phrases, keys, or tokens survived prompt compression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "compressed": {"type": "string"},
                "invariants": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["compressed", "invariants"],
        },
    },
    {
        "name": "compare_variants",
        "description": "Compare multiple compressed candidates against the original prompt and pick the best Pareto choice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original": {"type": "string"},
                "variants": {"type": "array", "items": {"type": "object"}, "description": "List of {id, text}."},
                "min_fidelity": {"type": "number", "default": 0.85},
            },
            "required": ["original", "variants"],
        },
    },
    {
        "name": "suggest_safe_compress",
        "description": "Apply deterministic safe filler/whitespace compression and return its fidelity audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original": {"type": "string"},
            },
            "required": ["original"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(0, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _extract_vars(text: str) -> set[str]:
    dbl = re.findall(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}", text)
    sgl = re.findall(r"(?<!\{)\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}(?!\})", text)
    return set(dbl + sgl)


def _extract_numbers(text: str) -> set[str]:
    return set(re.findall(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?%?(?![A-Za-z0-9_])", text))


def _extract_negations(text: str) -> set[str]:
    low = text.lower()
    found = set()
    for word in NEGATION_WORDS:
        if word.isascii():
            if re.search(rf"\b{re.escape(word)}\b", low):
                found.add(word)
        elif word in text:
            found.add(word)
    return found


def _extract_constraints(text: str) -> set[str]:
    low = text.lower()
    found = set()
    for word in CONSTRAINT_WORDS:
        if word.isascii():
            if re.search(rf"\b{re.escape(word)}\b", low):
                found.add(word)
        elif word in text:
            found.add(word)
    return found


def _extract_quoted_keys(text: str) -> set[str]:
    return set(re.findall(r'"([A-Za-z_][A-Za-z0-9_-]*)"', text))


def _retention(orig_set: set[str], comp_set: set[str]) -> tuple[float, list[str]]:
    if not orig_set:
        return 1.0, []
    missing = sorted(orig_set - comp_set)
    return round((len(orig_set) - len(missing)) / len(orig_set), 4), missing


def audit_compression(original: str, compressed: str, min_fidelity: float = 0.85) -> dict[str, Any]:
    """Compare original and compressed prompts for savings and semantic invariant retention."""
    if not isinstance(original, str) or not isinstance(compressed, str):
        raise ValueError("original and compressed must be strings")
    if not original.strip():
        raise ValueError("original prompt must be non-empty")

    orig_toks = max(1, _estimate_tokens(original))
    comp_toks = _estimate_tokens(compressed)
    savings_ratio = round(max(-1.0, (orig_toks - comp_toks) / orig_toks), 4)

    var_ret, missing_vars = _retention(_extract_vars(original), _extract_vars(compressed))
    num_ret, missing_nums = _retention(_extract_numbers(original), _extract_numbers(compressed))
    neg_ret, missing_negs = _retention(_extract_negations(original), _extract_negations(compressed))
    con_ret, missing_cons = _retention(_extract_constraints(original), _extract_constraints(compressed))
    key_ret, missing_keys = _retention(_extract_quoted_keys(original), _extract_quoted_keys(compressed))

    fidelity = round(0.28 * var_ret + 0.25 * neg_ret + 0.22 * num_ret + 0.15 * key_ret + 0.10 * con_ret, 4)
    critical_drop = bool(missing_vars or missing_negs or missing_nums)
    safe = fidelity >= min_fidelity and not critical_drop

    return {
        "plugin_id": PLUGIN_ID,
        "original_tokens": orig_toks,
        "compressed_tokens": comp_toks,
        "tokens_saved": orig_toks - comp_toks,
        "savings_ratio": savings_ratio,
        "fidelity_score": fidelity,
        "safe_to_ship": safe,
        "retention": {
            "variables": var_ret,
            "negations": neg_ret,
            "numbers": num_ret,
            "quoted_keys": key_ret,
            "constraints": con_ret,
        },
        "missing": {
            "variables": missing_vars,
            "negations": missing_negs,
            "numbers": missing_nums,
            "quoted_keys": missing_keys,
            "constraints": missing_cons,
        },
    }


def check_critical_invariants(compressed: str, invariants: list[str]) -> dict[str, Any]:
    """Verify explicit invariant strings exist in compressed text."""
    if not isinstance(invariants, list) or not invariants:
        raise ValueError("invariants must be a non-empty list")
    missing = [str(inv) for inv in invariants if str(inv).lower() not in compressed.lower()]
    return {
        "plugin_id": PLUGIN_ID,
        "total_invariants": len(invariants),
        "preserved_count": len(invariants) - len(missing),
        "missing_invariants": missing,
        "all_preserved": len(missing) == 0,
    }


def compare_variants(original: str, variants: list[dict[str, Any]], min_fidelity: float = 0.85) -> dict[str, Any]:
    """Rank multiple compressed prompt candidates balancing savings and fidelity."""
    if not isinstance(variants, list) or not variants:
        raise ValueError("variants must be a non-empty list")
    rows = []
    for idx, v in enumerate(variants):
        vid = str(v.get("id", f"var_{idx + 1}"))
        rep = audit_compression(original, str(v["text"]), min_fidelity=min_fidelity)
        score = round(0.65 * rep["fidelity_score"] + 0.35 * max(0.0, rep["savings_ratio"]), 4)
        rows.append(
            {
                "id": vid,
                "safe_to_ship": rep["safe_to_ship"],
                "fidelity_score": rep["fidelity_score"],
                "savings_ratio": rep["savings_ratio"],
                "compressed_tokens": rep["compressed_tokens"],
                "composite_score": score,
            }
        )
    rows.sort(key=lambda r: (not r["safe_to_ship"], -r["composite_score"], r["id"]))
    return {"plugin_id": PLUGIN_ID, "recommended": rows[0]["id"], "comparison": rows}


def suggest_safe_compress(original: str) -> dict[str, Any]:
    """Apply safe whitespace and filler compaction and report fidelity."""
    if not isinstance(original, str) or not original.strip():
        raise ValueError("original must be a non-empty string")
    work = original
    for pat in FILLER_PHRASES:
        work = re.sub(pat, "", work, flags=re.IGNORECASE)
    work = re.sub(r"[ \t]{2,}", " ", work)
    work = re.sub(r"\n{3,}", "\n\n", work).strip()
    audit = audit_compression(original, work)
    return {"plugin_id": PLUGIN_ID, "compressed": work, "audit": audit}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_compression":
        return audit_compression(original=args["original"], compressed=args["compressed"], min_fidelity=float(args.get("min_fidelity", 0.85)))
    if name == "check_critical_invariants":
        return check_critical_invariants(compressed=args["compressed"], invariants=args["invariants"])
    if name == "compare_variants":
        return compare_variants(original=args["original"], variants=args["variants"], min_fidelity=float(args.get("min_fidelity", 0.85)))
    if name == "suggest_safe_compress":
        return suggest_safe_compress(original=args["original"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Prompt Compression Fidelity & Info-Loss QA CLI")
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
