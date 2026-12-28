"""Few-shot prompt example auditor for label skew, recency bias, format drift, and token balance."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-fewshot-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_label_balance",
        "description": "Audit few-shot examples for label skew, class imbalance, and recency-order streak bias.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "examples": {"type": "array", "items": {"type": "object"}},
                "expected_labels": {"type": "array", "items": {"type": "string"}},
                "max_skew_ratio": {"type": "number", "default": 2.0},
            },
            "required": ["examples"],
        },
    },
    {
        "name": "check_example_formats",
        "description": "Check duplicate inputs, JSON parse consistency, and output key parity across few-shot examples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "examples": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["examples"],
        },
    },
    {
        "name": "analyze_shot_tokens",
        "description": "Measure token footprint, outlier length ratios, and budget share per few-shot example.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "examples": {"type": "array", "items": {"type": "object"}},
                "outlier_multiplier": {"type": "number", "default": 2.5},
            },
            "required": ["examples"],
        },
    },
    {
        "name": "reorder_balanced_shots",
        "description": "Interleave few-shot examples round-robin by label to reduce recency and streak bias.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "examples": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["examples"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _infer_label(ex: dict[str, Any]) -> str:
    if ex.get("label") is not None:
        return str(ex["label"])
    out = ex.get("output", "")
    if isinstance(out, dict):
        for k in ("label", "category", "verdict", "status"):
            if k in out:
                return str(out[k])
    if isinstance(out, str):
        s = out.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    for k in ("label", "category", "verdict", "status"):
                        if k in parsed:
                            return str(parsed[k])
            except ValueError:
                return s[:24]
        return s[:24]
    return str(out)[:24]


def _normalize_examples(examples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(examples, list) or not examples:
        raise ValueError("examples must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(examples):
        if not isinstance(raw, dict):
            raise ValueError(f"example at index {idx} must be an object")
        inp = str(raw.get("input", ""))
        out_raw = raw.get("output", "")
        out_text = json.dumps(out_raw, sort_keys=True, ensure_ascii=False) if isinstance(out_raw, (dict, list)) else str(out_raw)
        out.append({
            "index": idx + 1,
            "input": inp,
            "output_raw": out_raw,
            "output_text": out_text,
            "label": _infer_label(raw),
        })
    return out


def audit_label_balance(
    examples: list[dict[str, Any]],
    expected_labels: list[str] | None = None,
    max_skew_ratio: float = 2.0,
) -> dict[str, Any]:
    """Check class skew, missing expected labels, and trailing recency streak."""
    norm = _normalize_examples(examples)
    counts = Counter(e["label"] for e in norm)
    min_cnt = min(counts.values())
    max_cnt = max(counts.values())
    skew_ratio = round(max_cnt / max(1, min_cnt), 3)

    expected = [str(lbl) for lbl in (expected_labels or [])]
    missing_labels = sorted(set(expected) - set(counts.keys()))

    # Trailing streak detects recency bias when last shots share one label.
    tail_label = norm[-1]["label"]
    tail_streak = 0
    for item in reversed(norm):
        if item["label"] == tail_label:
            tail_streak += 1
        else:
            break

    max_run = 1
    cur_run = 1
    for i in range(1, len(norm)):
        if norm[i]["label"] == norm[i - 1]["label"]:
            cur_run += 1
            max_run = max(max_run, cur_run)
        else:
            cur_run = 1

    issues: list[str] = []
    if skew_ratio > float(max_skew_ratio):
        issues.append("label_skew_exceeded")
    if missing_labels:
        issues.append("missing_expected_labels")
    if len(counts) > 1 and tail_streak >= 2:
        issues.append("recency_tail_streak")
    if len(counts) > 1 and max_run >= 3:
        issues.append("consecutive_label_cluster")

    return {
        "plugin_id": PLUGIN_ID,
        "shot_count": len(norm),
        "label_counts": dict(sorted(counts.items())),
        "skew_ratio": skew_ratio,
        "missing_expected_labels": missing_labels,
        "tail_label": tail_label,
        "tail_streak": tail_streak,
        "max_consecutive_run": max_run,
        "balanced": len(issues) == 0,
        "issues": issues,
    }


def _extract_output_keys(output_raw: Any, output_text: str) -> tuple[bool, set[str]]:
    if isinstance(output_raw, dict):
        return True, {str(k) for k in output_raw.keys()}
    s = output_text.strip()
    if s.startswith("{") and s.endswith("}"):
        try:
            parsed = json.loads(s)
            if isinstance(parsed, dict):
                return True, {str(k) for k in parsed.keys()}
        except ValueError:
            return False, set()
    return False, set()


def check_example_formats(examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit duplicate inputs and output JSON schema consistency across shots."""
    norm = _normalize_examples(examples)
    seen_inputs: Counter[str] = Counter(e["input"].strip().lower() for e in norm if e["input"].strip())
    duplicates = sorted(k for k, v in seen_inputs.items() if v > 1)

    json_flags: list[bool] = []
    key_sets: list[set[str]] = []
    for item in norm:
        is_j, keys = _extract_output_keys(item["output_raw"], item["output_text"])
        json_flags.append(is_j)
        key_sets.append(keys)

    mixed_json = any(json_flags) and not all(json_flags)
    union_keys: set[str] = set().union(*key_sets) if key_sets else set()
    key_drift: list[dict[str, Any]] = []
    for item, is_j, keys in zip(norm, json_flags, key_sets):
        if any(json_flags) and is_j and keys != union_keys:
            key_drift.append({
                "index": item["index"],
                "missing_keys": sorted(union_keys - keys),
            })

    consistent = (not duplicates) and (not mixed_json) and (not key_drift)
    return {
        "plugin_id": PLUGIN_ID,
        "shot_count": len(norm),
        "duplicate_inputs": duplicates,
        "all_json_outputs": all(json_flags),
        "mixed_json_and_text": mixed_json,
        "canonical_keys": sorted(union_keys),
        "key_drift_examples": key_drift,
        "format_consistent": consistent,
    }


def analyze_shot_tokens(
    examples: list[dict[str, Any]],
    outlier_multiplier: float = 2.5,
) -> dict[str, Any]:
    """Measure token counts and length outliers across few-shot examples."""
    norm = _normalize_examples(examples)
    rows: list[dict[str, Any]] = []
    totals: list[int] = []
    for item in norm:
        itok = _estimate_tokens(item["input"])
        otok = _estimate_tokens(item["output_text"])
        tot = itok + otok
        totals.append(tot)
        rows.append({"index": item["index"], "label": item["label"], "input_tokens": itok, "output_tokens": otok, "total_tokens": tot})

    ordered = sorted(totals)
    median = ordered[len(ordered) // 2]
    total_all = sum(totals)
    mult = max(1.2, float(outlier_multiplier))
    outliers = [r["index"] for r in rows if median > 0 and r["total_tokens"] > median * mult]
    return {
        "plugin_id": PLUGIN_ID,
        "shot_count": len(rows),
        "total_tokens": total_all,
        "median_shot_tokens": median,
        "max_shot_tokens": max(totals),
        "min_shot_tokens": min(totals),
        "outlier_indices": outliers,
        "shots": rows,
    }


def reorder_balanced_shots(examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Interleave examples round-robin by label to break clusters and recency bias."""
    norm = _normalize_examples(examples)
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for orig, item in zip(examples, norm):
        buckets[item["label"]].append(orig)

    labels = sorted(buckets.keys())
    reordered: list[dict[str, Any]] = []
    while any(buckets[lbl] for lbl in labels):
        for lbl in labels:
            if buckets[lbl]:
                reordered.append(buckets[lbl].pop(0))

    after_balance = audit_label_balance(reordered)
    return {
        "plugin_id": PLUGIN_ID,
        "shot_count": len(reordered),
        "label_order_after": [_infer_label(x) for x in reordered],
        "tail_streak_after": after_balance["tail_streak"],
        "max_run_after": after_balance["max_consecutive_run"],
        "reordered_examples": reordered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_label_balance":
        return audit_label_balance(
            examples=args["examples"],
            expected_labels=args.get("expected_labels"),
            max_skew_ratio=float(args.get("max_skew_ratio", 2.0)),
        )
    if name == "check_example_formats":
        return check_example_formats(examples=args["examples"])
    if name == "analyze_shot_tokens":
        return analyze_shot_tokens(
            examples=args["examples"],
            outlier_multiplier=float(args.get("outlier_multiplier", 2.5)),
        )
    if name == "reorder_balanced_shots":
        return reorder_balanced_shots(examples=args["examples"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Few-Shot Format Consistency & Bias QA CLI")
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
