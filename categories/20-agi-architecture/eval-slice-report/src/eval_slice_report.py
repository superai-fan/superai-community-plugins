"""Stratified subgroup benchmark breakdown with Wilson CIs, worst-group gaps, and Simpson's paradox checks."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-eval-slice-report"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "slice_metrics",
        "description": "Slice benchmark records by a chosen attribute computing pass rate, Wilson CI, and gap vs overall.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "slice_by": {"type": "string", "default": "category"},
                "z_score": {"type": "number", "default": 1.96},
            },
            "required": ["records"],
        },
    },
    {
        "name": "find_worst_groups",
        "description": "Return lowest-performing subgroups across one or more slice dimensions above a min sample size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "min_samples": {"type": "integer", "default": 2},
                "top_k": {"type": "integer", "default": 5},
            },
            "required": ["records"],
        },
    },
    {
        "name": "compare_runs_sliced",
        "description": "Compare baseline and candidate benchmark runs per slice to expose hidden subgroup regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_records": {"type": "array", "items": {"type": "object"}},
                "candidate_records": {"type": "array", "items": {"type": "object"}},
                "slice_by": {"type": "string", "default": "category"},
                "regression_threshold": {"type": "number", "default": -0.05},
            },
            "required": ["baseline_records", "candidate_records"],
        },
    },
    {
        "name": "detect_simpson_paradox",
        "description": "Detect when overall pass-rate winner reverses inside a majority or all stratified subgroups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_records": {"type": "array", "items": {"type": "object"}},
                "candidate_records": {"type": "array", "items": {"type": "object"}},
                "slice_by": {"type": "string", "default": "category"},
            },
            "required": ["baseline_records", "candidate_records"],
        },
    },
]


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total <= 0:
        return (0.0, 0.0)
    p = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def _record_passed(rec: dict[str, Any]) -> bool:
    if "passed" in rec:
        return bool(rec["passed"])
    if "score" in rec:
        return float(rec["score"]) >= 0.5
    raise ValueError("each record must contain 'passed' or 'score'")


def _normalize_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(records, list) or not records:
        raise ValueError("records must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(records):
        if not isinstance(raw, dict):
            raise ValueError(f"record at index {idx} must be an object")
        copied = dict(raw)
        copied["_passed"] = _record_passed(raw)
        out.append(copied)
    return out


def slice_metrics(
    records: list[dict[str, Any]],
    slice_by: str = "category",
    z_score: float = 1.96,
) -> dict[str, Any]:
    """Group benchmark records by slice_by and compute pass rates and Wilson intervals."""
    norm = _normalize_records(records)
    total_ok = sum(1 for r in norm if r["_passed"])
    overall_rate = total_ok / len(norm)
    overall_ci = _wilson_ci(total_ok, len(norm), z=float(z_score))

    buckets: dict[str, list[bool]] = defaultdict(list)
    for rec in norm:
        key = str(rec.get(slice_by, "unknown"))
        buckets[key].append(rec["_passed"])

    slices: list[dict[str, Any]] = []
    for key in sorted(buckets):
        vals = buckets[key]
        n = len(vals)
        ok = sum(1 for v in vals if v)
        rate = ok / n
        lo, hi = _wilson_ci(ok, n, z=float(z_score))
        slices.append({
            "slice_value": key,
            "count": n,
            "passed": ok,
            "failed": n - ok,
            "pass_rate": round(rate, 4),
            "ci_low": lo,
            "ci_high": hi,
            "gap_vs_overall": round(rate - overall_rate, 4),
        })

    worst = min(slices, key=lambda s: (s["pass_rate"], -s["count"]))
    best = max(slices, key=lambda s: (s["pass_rate"], s["count"]))
    return {
        "plugin_id": PLUGIN_ID,
        "slice_by": slice_by,
        "total_records": len(norm),
        "overall_pass_rate": round(overall_rate, 4),
        "overall_ci": [overall_ci[0], overall_ci[1]],
        "equity_spread": round(best["pass_rate"] - worst["pass_rate"], 4),
        "worst_slice": worst["slice_value"],
        "slices": slices,
    }


def find_worst_groups(
    records: list[dict[str, Any]],
    dimensions: list[str] | None = None,
    min_samples: int = 2,
    top_k: int = 5,
) -> dict[str, Any]:
    """Identify lowest-scoring subgroups across one or more metadata dimensions."""
    dims = dimensions or ["category", "language", "difficulty"]
    min_n = max(1, int(min_samples))
    candidates: list[dict[str, Any]] = []

    for dim in dims:
        report = slice_metrics(records, slice_by=str(dim))
        for sl in report["slices"]:
            if sl["slice_value"] == "unknown":
                continue
            if sl["count"] >= min_n:
                candidates.append({
                    "dimension": str(dim),
                    "group": sl["slice_value"],
                    "count": sl["count"],
                    "pass_rate": sl["pass_rate"],
                    "ci_high": sl["ci_high"],
                    "gap_vs_overall": sl["gap_vs_overall"],
                })

    candidates.sort(key=lambda g: (g["pass_rate"], g["gap_vs_overall"], -g["count"], g["dimension"], g["group"]))
    return {
        "plugin_id": PLUGIN_ID,
        "min_samples": min_n,
        "evaluated_groups": len(candidates),
        "worst_groups": candidates[: max(1, int(top_k))],
    }


def compare_runs_sliced(
    baseline_records: list[dict[str, Any]],
    candidate_records: list[dict[str, Any]],
    slice_by: str = "category",
    regression_threshold: float = -0.05,
) -> dict[str, Any]:
    """Diff pass rates per slice between baseline and candidate benchmark runs."""
    base = slice_metrics(baseline_records, slice_by=slice_by)
    cand = slice_metrics(candidate_records, slice_by=slice_by)
    base_map = {s["slice_value"]: s for s in base["slices"]}
    cand_map = {s["slice_value"]: s for s in cand["slices"]}
    all_keys = sorted(set(base_map) | set(cand_map))

    diffs: list[dict[str, Any]] = []
    regressions: list[str] = []
    for key in all_keys:
        b = base_map.get(key)
        c = cand_map.get(key)
        b_rate = b["pass_rate"] if b else None
        c_rate = c["pass_rate"] if c else None
        delta = round(c_rate - b_rate, 4) if (b_rate is not None and c_rate is not None) else None
        regressed = (delta is not None) and (delta <= float(regression_threshold))
        if regressed:
            regressions.append(key)
        diffs.append({
            "slice_value": key,
            "baseline_rate": b_rate,
            "candidate_rate": c_rate,
            "delta": delta,
            "baseline_count": b["count"] if b else 0,
            "candidate_count": c["count"] if c else 0,
            "regressed": regressed,
        })

    overall_delta = round(cand["overall_pass_rate"] - base["overall_pass_rate"], 4)
    return {
        "plugin_id": PLUGIN_ID,
        "slice_by": slice_by,
        "overall_baseline": base["overall_pass_rate"],
        "overall_candidate": cand["overall_pass_rate"],
        "overall_delta": overall_delta,
        "regression_count": len(regressions),
        "regressed_slices": regressions,
        "slice_diffs": diffs,
    }


def detect_simpson_paradox(
    baseline_records: list[dict[str, Any]],
    candidate_records: list[dict[str, Any]],
    slice_by: str = "category",
) -> dict[str, Any]:
    """Detect whether aggregate winner reverses within stratified subgroups."""
    comp = compare_runs_sliced(baseline_records, candidate_records, slice_by=slice_by, regression_threshold=-1e-9)
    overall_delta = comp["overall_delta"]
    shared = [d for d in comp["slice_diffs"] if d["delta"] is not None]
    if not shared or abs(overall_delta) <= 1e-9:
        return {
            "plugin_id": PLUGIN_ID,
            "slice_by": slice_by,
            "overall_delta": overall_delta,
            "paradox_detected": False,
            "reversed_slices": [],
            "shared_slice_count": len(shared),
        }

    overall_sign = 1 if overall_delta > 0 else -1
    reversed_slices = [
        d["slice_value"]
        for d in shared
        if (d["delta"] > 0 and overall_sign < 0) or (d["delta"] < 0 and overall_sign > 0)
    ]
    all_reversed = len(reversed_slices) == len(shared)
    majority_reversed = len(reversed_slices) > len(shared) / 2.0
    return {
        "plugin_id": PLUGIN_ID,
        "slice_by": slice_by,
        "overall_delta": overall_delta,
        "overall_winner": "candidate" if overall_delta > 0 else "baseline",
        "shared_slice_count": len(shared),
        "reversed_slices": reversed_slices,
        "all_slices_reversed": all_reversed,
        "paradox_detected": majority_reversed,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "slice_metrics":
        return slice_metrics(
            records=args["records"],
            slice_by=str(args.get("slice_by", "category")),
            z_score=float(args.get("z_score", 1.96)),
        )
    if name == "find_worst_groups":
        return find_worst_groups(
            records=args["records"],
            dimensions=args.get("dimensions"),
            min_samples=int(args.get("min_samples", 2)),
            top_k=int(args.get("top_k", 5)),
        )
    if name == "compare_runs_sliced":
        return compare_runs_sliced(
            baseline_records=args["baseline_records"],
            candidate_records=args["candidate_records"],
            slice_by=str(args.get("slice_by", "category")),
            regression_threshold=float(args.get("regression_threshold", -0.05)),
        )
    if name == "detect_simpson_paradox":
        return detect_simpson_paradox(
            baseline_records=args["baseline_records"],
            candidate_records=args["candidate_records"],
            slice_by=str(args.get("slice_by", "category")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Subgroup & Stratified Eval Breakdown Lab CLI")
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
