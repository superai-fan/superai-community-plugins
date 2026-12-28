"""Multilingual prompt parity auditor for placeholders, numbers, JSON keys, bullets, and constraints."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-lang-check"

CONSTRAINT_PATTERNS: dict[str, list[str]] = {
    "must": [
        r"\bmust\b",
        r"\bshall\b",
        r"\balways\b",
        r"\brequired\b",
        r"必须",
        r"务必",
        r"一定要",
        r"必ず",
        r"必須",
    ],
    "forbid": [
        r"\bnever\b",
        r"\bdo\s+not\b",
        r"\bdon't\b",
        r"\bmust\s+not\b",
        r"\bforbidden\b",
        r"禁止",
        r"不要",
        r"不得",
        r"切勿",
        r"不可",
        r"しない",
        r"禁止",
    ],
    "json_format": [
        r"\bjson\b",
        r"\bschema\b",
        r"\bstrictly\s+valid\b",
        r"JSON",
        r"格式",
        r"フィールド",
    ],
    "concise": [
        r"\bconcise\b",
        r"\bbrief\b",
        r"\bshort\b",
        r"\bat\s+most\b",
        r"简短",
        r"简洁",
        r"最多",
        r"不超过",
        r"簡潔",
        r"以内",
    ],
    "cite": [
        r"\bcite\b",
        r"\bsource\b",
        r"\breference\b",
        r"引用",
        r"来源",
        r"出处",
        r"出典",
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_prompt_signature",
        "description": "Extract structural parity features (placeholders, numbers, JSON keys, bullets, constraints) from a prompt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "locale": {"type": "string", "default": "auto"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compare_prompt_pair",
        "description": "Compare a source prompt against a target translation and score structural alignment parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_text": {"type": "string"},
                "target_text": {"type": "string"},
                "source_locale": {"type": "string", "default": "en"},
                "target_locale": {"type": "string", "default": "zh"},
                "max_expansion_ratio": {"type": "number", "default": 2.4},
            },
            "required": ["source_text", "target_text"],
        },
    },
    {
        "name": "audit_multilingual_bundle",
        "description": "Audit a dictionary of localized prompt variants against a chosen reference locale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "variants": {"type": "object"},
                "reference_locale": {"type": "string", "default": "en"},
                "max_expansion_ratio": {"type": "number", "default": 2.4},
            },
            "required": ["variants"],
        },
    },
    {
        "name": "check_constraint_parity",
        "description": "Compare obligation, prohibition, JSON-format, conciseness, and citation cues across locales.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "variants": {"type": "object"},
                "reference_locale": {"type": "string", "default": "en"},
            },
            "required": ["variants"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff\u3040-\u30ff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff\u3040-\u30ff]", text))
    return max(1, int(math.ceil(cjk * 1.15 + words * 1.25 + punct * 0.4)))


def _detect_placeholders(text: str) -> list[str]:
    found: set[str] = set()
    for pat in (
        r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}",
        r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_.-]*)\}(?!\})",
        r"%\(([A-Za-z_][A-Za-z0-9_]*)\)s",
        r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}",
    ):
        for match in re.findall(pat, text):
            found.add(match)
    return sorted(found)


def _detect_json_keys(text: str) -> list[str]:
    keys: set[str] = set()
    for match in re.findall(r'"([A-Za-z_][A-Za-z0-9_.-]*)"\s*[:]', text):
        keys.add(match)
    return sorted(keys)


def _detect_numbers(text: str) -> list[str]:
    # Strip placeholders so identifiers like {item_1} do not pollute numeric parity.
    cleaned = re.sub(r"\{\{[^{}]+\}\}|\{[A-Za-z_][A-Za-z0-9_.-]*\}|\$\{[^{}]+\}", " ", text)
    nums = re.findall(r"\b\d+(?:\.\d+)?%?\b", cleaned)
    return sorted(set(nums))


def _count_bullets(text: str) -> int:
    count = 0
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"^(?:[-*+]|\d+[.)、])\s*", s) and len(s) > 1:
            if s[0] in "-*+" and (len(s) == 1 or s[1].isspace()):
                count += 1
            elif s[0].isdigit():
                count += 1
    return count


def _count_constraints(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for bucket, patterns in CONSTRAINT_PATTERNS.items():
        hits = 0
        for pat in patterns:
            hits += len(re.findall(pat, text, flags=re.IGNORECASE))
        counts[bucket] = hits
    return counts


def extract_prompt_signature(text: str, locale: str = "auto") -> dict[str, Any]:
    """Extract structural signature from a single prompt string."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    placeholders = _detect_placeholders(text)
    json_keys = _detect_json_keys(text)
    numbers = _detect_numbers(text)
    bullets = _count_bullets(text)
    constraints = _count_constraints(text)
    est_tokens = _estimate_tokens(text)
    return {
        "plugin_id": PLUGIN_ID,
        "locale": locale,
        "char_length": len(text),
        "line_count": len(text.splitlines()) if text else 0,
        "estimated_tokens": est_tokens,
        "placeholders": placeholders,
        "json_keys": json_keys,
        "numbers": numbers,
        "bullet_count": bullets,
        "constraints": constraints,
        "has_code_fence": "```" in text,
    }


def _set_diff(src: list[str], tgt: list[str]) -> dict[str, list[str]]:
    s_set, t_set = set(src), set(tgt)
    return {
        "missing_in_target": sorted(s_set - t_set),
        "extra_in_target": sorted(t_set - s_set),
    }


def compare_prompt_pair(
    source_text: str,
    target_text: str,
    source_locale: str = "en",
    target_locale: str = "zh",
    max_expansion_ratio: float = 2.4,
) -> dict[str, Any]:
    """Compare source and target prompt strings for structural and constraint parity."""
    if not isinstance(source_text, str) or not isinstance(target_text, str):
        raise ValueError("source_text and target_text must be strings")
    src = extract_prompt_signature(source_text, source_locale)
    tgt = extract_prompt_signature(target_text, target_locale)

    ph_diff = _set_diff(src["placeholders"], tgt["placeholders"])
    jk_diff = _set_diff(src["json_keys"], tgt["json_keys"])
    num_diff = _set_diff(src["numbers"], tgt["numbers"])
    bullet_delta = tgt["bullet_count"] - src["bullet_count"]
    token_ratio = round(tgt["estimated_tokens"] / max(1, src["estimated_tokens"]), 3)
    char_ratio = round(tgt["char_length"] / max(1, src["char_length"]), 3)

    issues: list[dict[str, str]] = []
    score = 100.0

    if ph_diff["missing_in_target"] or ph_diff["extra_in_target"]:
        issues.append({"severity": "high", "code": "placeholder_mismatch", "detail": str(ph_diff)})
        score -= 30.0
    if jk_diff["missing_in_target"] or jk_diff["extra_in_target"]:
        issues.append({"severity": "high", "code": "json_key_mismatch", "detail": str(jk_diff)})
        score -= 25.0
    if num_diff["missing_in_target"] or num_diff["extra_in_target"]:
        issues.append({"severity": "medium", "code": "number_mismatch", "detail": str(num_diff)})
        score -= 15.0
    if bullet_delta != 0:
        issues.append({"severity": "medium", "code": "bullet_count_drift", "detail": f"delta={bullet_delta}"})
        score -= min(15.0, abs(bullet_delta) * 5.0)
    if src["has_code_fence"] != tgt["has_code_fence"]:
        issues.append({"severity": "low", "code": "code_fence_mismatch", "detail": "fence parity broken"})
        score -= 5.0
    if token_ratio > max_expansion_ratio:
        issues.append({"severity": "low", "code": "token_expansion_high", "detail": f"ratio={token_ratio}"})
        score -= 10.0

    missing_constraints = [
        k for k, v in src["constraints"].items() if v > 0 and tgt["constraints"].get(k, 0) == 0
    ]
    if missing_constraints:
        issues.append({"severity": "medium", "code": "constraint_cue_missing", "detail": ",".join(missing_constraints)})
        score -= min(20.0, len(missing_constraints) * 8.0)

    final_score = round(max(0.0, score), 1)
    verdict = "aligned" if final_score >= 90.0 else ("warn" if final_score >= 65.0 else "drift_detected")
    return {
        "plugin_id": PLUGIN_ID,
        "source_locale": source_locale,
        "target_locale": target_locale,
        "parity_score": final_score,
        "verdict": verdict,
        "token_expansion_ratio": token_ratio,
        "char_expansion_ratio": char_ratio,
        "placeholder_diff": ph_diff,
        "json_key_diff": jk_diff,
        "number_diff": num_diff,
        "bullet_delta": bullet_delta,
        "missing_constraints": missing_constraints,
        "issues": issues,
    }


def audit_multilingual_bundle(
    variants: dict[str, str],
    reference_locale: str = "en",
    max_expansion_ratio: float = 2.4,
) -> dict[str, Any]:
    """Audit all localized prompt variants against a reference locale."""
    if not isinstance(variants, dict) or reference_locale not in variants:
        raise ValueError(f"variants must be a dict containing reference_locale '{reference_locale}'")
    ref_text = variants[reference_locale]
    results: dict[str, dict[str, Any]] = {}
    scores: list[float] = []
    for loc, txt in sorted(variants.items()):
        if loc == reference_locale:
            continue
        pair = compare_prompt_pair(ref_text, txt, reference_locale, loc, max_expansion_ratio=max_expansion_ratio)
        results[loc] = pair
        scores.append(pair["parity_score"])

    worst_locale = min(results, key=lambda k: results[k]["parity_score"]) if results else None
    avg_score = round(sum(scores) / len(scores), 1) if scores else 100.0
    return {
        "plugin_id": PLUGIN_ID,
        "reference_locale": reference_locale,
        "target_count": len(results),
        "average_parity_score": avg_score,
        "worst_locale": worst_locale,
        "all_aligned": all(r["verdict"] == "aligned" for r in results.values()),
        "comparisons": results,
    }


def check_constraint_parity(
    variants: dict[str, str],
    reference_locale: str = "en",
) -> dict[str, Any]:
    """Build a constraint-cue presence matrix across all prompt locales."""
    if not isinstance(variants, dict) or reference_locale not in variants:
        raise ValueError(f"variants must be a dict containing reference_locale '{reference_locale}'")
    matrix: dict[str, dict[str, int]] = {
        loc: _count_constraints(txt) for loc, txt in sorted(variants.items())
    }
    ref = matrix[reference_locale]
    gaps: dict[str, list[str]] = {}
    for loc, counts in matrix.items():
        if loc == reference_locale:
            continue
        missing = [k for k, v in ref.items() if v > 0 and counts.get(k, 0) == 0]
        if missing:
            gaps[loc] = missing
    return {
        "plugin_id": PLUGIN_ID,
        "reference_locale": reference_locale,
        "constraint_matrix": matrix,
        "locale_gaps": gaps,
        "parity_ok": len(gaps) == 0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "extract_prompt_signature":
        return extract_prompt_signature(text=args["text"], locale=str(args.get("locale", "auto")))
    if name == "compare_prompt_pair":
        return compare_prompt_pair(
            source_text=args["source_text"],
            target_text=args["target_text"],
            source_locale=str(args.get("source_locale", "en")),
            target_locale=str(args.get("target_locale", "zh")),
            max_expansion_ratio=float(args.get("max_expansion_ratio", 2.4)),
        )
    if name == "audit_multilingual_bundle":
        return audit_multilingual_bundle(
            variants=args["variants"],
            reference_locale=str(args.get("reference_locale", "en")),
            max_expansion_ratio=float(args.get("max_expansion_ratio", 2.4)),
        )
    if name == "check_constraint_parity":
        return check_constraint_parity(
            variants=args["variants"],
            reference_locale=str(args.get("reference_locale", "en")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multilingual Prompt Parity & Alignment QA CLI")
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
