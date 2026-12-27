"""Pure-stdlib multi-criteria LLM evaluation rubric scorer and calibration engine."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-eval-rubric-matrix"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_rubric",
        "description": "Validate rubric dimensions, weights, score bounds, and anchor levels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dimensions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["dimensions"],
        },
    },
    {
        "name": "score_candidates",
        "description": "Aggregate weighted rubric scores (single or multi-judge) and rank candidates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dimensions": {"type": "array", "items": {"type": "object"}},
                "evaluations": {"type": "array", "items": {"type": "object"}},
                "aggregation": {"type": "string", "enum": ["mean", "median"]},
            },
            "required": ["dimensions", "evaluations"],
        },
    },
    {
        "name": "inter_rater_agreement",
        "description": "Compute exact agreement, within-1 agreement, MAE, and Cohen's kappa for two judges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ratings_a": {"type": "array", "items": {"type": "number"}},
                "ratings_b": {"type": "array", "items": {"type": "number"}},
                "tolerance": {"type": "number"},
            },
            "required": ["ratings_a", "ratings_b"],
        },
    },
    {
        "name": "detect_judge_bias",
        "description": "Detect judge leniency/severity bias vs panel consensus and emit calibrated scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "evaluations": {"type": "array", "items": {"type": "object"}},
                "bias_threshold": {"type": "number"},
            },
            "required": ["evaluations"],
        },
    },
]


def validate_rubric(dimensions: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate rubric dimension definitions and normalize weights."""
    if not isinstance(dimensions, list) or not dimensions:
        raise ValueError("dimensions must be a non-empty list")
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    normalized: list[dict[str, Any]] = []
    raw_weights: list[float] = []

    for idx, dim in enumerate(dimensions):
        if not isinstance(dim, dict):
            errors.append(f"dimension[{idx}] must be an object")
            continue
        dim_id = str(dim.get("id", "")).strip()
        if not dim_id:
            errors.append(f"dimension[{idx}] missing non-empty 'id'")
            continue
        if dim_id in seen_ids:
            errors.append(f"duplicate dimension id '{dim_id}'")
            continue
        seen_ids.add(dim_id)
        weight = float(dim.get("weight", 1.0))
        if weight <= 0:
            errors.append(f"dimension '{dim_id}' weight must be > 0")
            continue
        min_s = float(dim.get("min_score", 1.0))
        max_s = float(dim.get("max_score", 5.0))
        if max_s <= min_s:
            errors.append(f"dimension '{dim_id}' max_score must exceed min_score")
            continue
        floor = dim.get("hard_floor")
        if floor is not None and not (min_s <= float(floor) <= max_s):
            errors.append(f"dimension '{dim_id}' hard_floor must be within [{min_s}, {max_s}]")
        if not dim.get("anchors"):
            warnings.append(f"dimension '{dim_id}' has no scoring anchors defined")
        raw_weights.append(weight)
        normalized.append({
            "id": dim_id,
            "name": str(dim.get("name", dim_id)),
            "raw_weight": weight,
            "min_score": min_s,
            "max_score": max_s,
            "hard_floor": float(floor) if floor is not None else None,
            "anchors": dim.get("anchors", {}),
        })

    total_w = sum(raw_weights)
    for item in normalized:
        item["weight"] = round(item["raw_weight"] / total_w, 4) if total_w > 0 else 0.0
    if not errors and not math.isclose(total_w, 1.0, abs_tol=0.01):
        warnings.append(f"raw weights sum to {total_w:.4f}; auto-normalized to 1.0")

    return {
        "valid": len(errors) == 0,
        "dimension_count": len(normalized),
        "errors": errors,
        "warnings": warnings,
        "normalized_dimensions": normalized,
    }


def score_candidates(
    dimensions: list[dict[str, Any]],
    evaluations: list[dict[str, Any]],
    aggregation: str = "mean",
) -> dict[str, Any]:
    """Aggregate weighted rubric scores across one or more judges and rank candidates."""
    if aggregation not in ("mean", "median"):
        raise ValueError("aggregation must be 'mean' or 'median'")
    rubric = validate_rubric(dimensions)
    if not rubric["valid"]:
        raise ValueError(f"Invalid rubric: {'; '.join(rubric['errors'])}")
    if not isinstance(evaluations, list) or not evaluations:
        raise ValueError("evaluations must be a non-empty list")

    dim_map = {d["id"]: d for d in rubric["normalized_dimensions"]}
    # Group evaluations by candidate_id -> dim_id -> list[float]
    by_candidate: dict[str, dict[str, list[float]]] = {}
    judge_counts: dict[str, set[str]] = {}

    for idx, ev in enumerate(evaluations):
        if not isinstance(ev, dict):
            raise ValueError(f"evaluation[{idx}] must be an object")
        cand = str(ev.get("candidate_id", "")).strip()
        if not cand:
            raise ValueError(f"evaluation[{idx}] missing candidate_id")
        judge = str(ev.get("judge_id", f"judge-{idx}"))
        scores = ev.get("scores", {})
        if not isinstance(scores, dict):
            raise ValueError(f"evaluation[{idx}].scores must be an object")
        judge_counts.setdefault(cand, set()).add(judge)
        bucket = by_candidate.setdefault(cand, {})
        for dim_id, raw_val in scores.items():
            if dim_id not in dim_map:
                continue
            d = dim_map[dim_id]
            val = float(raw_val)
            clamped = max(d["min_score"], min(d["max_score"], val))
            bucket.setdefault(dim_id, []).append(clamped)

    leaderboard: list[dict[str, Any]] = []
    for cand, dim_vals in by_candidate.items():
        dim_summary: dict[str, dict[str, Any]] = {}
        weighted_norm = 0.0
        covered_weight = 0.0
        failed_floors: list[str] = []

        for dim_id, d in dim_map.items():
            vals = dim_vals.get(dim_id, [])
            if not vals:
                continue
            agg_val = statistics.mean(vals) if aggregation == "mean" else statistics.median(vals)
            spread = (max(vals) - min(vals)) if len(vals) > 1 else 0.0
            norm_01 = (agg_val - d["min_score"]) / (d["max_score"] - d["min_score"])
            weighted_norm += norm_01 * d["raw_weight"]
            covered_weight += d["raw_weight"]
            if d["hard_floor"] is not None and agg_val < d["hard_floor"]:
                failed_floors.append(dim_id)
            dim_summary[dim_id] = {
                "score": round(agg_val, 3),
                "normalized_100": round(norm_01 * 100.0, 2),
                "judge_spread": round(spread, 3),
                "rating_count": len(vals),
            }

        composite_100 = (weighted_norm / covered_weight * 100.0) if covered_weight > 0 else 0.0
        leaderboard.append({
            "candidate_id": cand,
            "judge_count": len(judge_counts.get(cand, set())),
            "composite_score_100": round(composite_100, 2),
            "disqualified": len(failed_floors) > 0,
            "failed_floors": failed_floors,
            "dimensions": dim_summary,
        })

    leaderboard.sort(key=lambda item: (item["disqualified"], -item["composite_score_100"], item["candidate_id"]))
    return {
        "aggregation": aggregation,
        "candidate_count": len(leaderboard),
        "leaderboard": leaderboard,
    }


def inter_rater_agreement(
    ratings_a: list[float],
    ratings_b: list[float],
    tolerance: float = 1.0,
) -> dict[str, Any]:
    """Compute exact agreement, within-tolerance agreement, MAE, and Cohen's kappa."""
    if not isinstance(ratings_a, list) or not isinstance(ratings_b, list):
        raise ValueError("ratings_a and ratings_b must be lists")
    if len(ratings_a) != len(ratings_b) or not ratings_a:
        raise ValueError("ratings_a and ratings_b must be non-empty lists of equal length")
    if tolerance < 0:
        raise ValueError("tolerance must be >= 0")

    a = [float(x) for x in ratings_a]
    b = [float(x) for x in ratings_b]
    n = len(a)
    exact_hits = sum(1 for x, y in zip(a, b) if math.isclose(x, y))
    tol_hits = sum(1 for x, y in zip(a, b) if abs(x - y) <= tolerance + 1e-9)
    mae = sum(abs(x - y) for x, y in zip(a, b)) / n
    po = exact_hits / n

    ca = Counter(round(x, 3) for x in a)
    cb = Counter(round(y, 3) for y in b)
    labels = set(ca.keys()) | set(cb.keys())
    pe = sum((ca[lbl] / n) * (cb[lbl] / n) for lbl in labels)
    if math.isclose(1.0 - pe, 0.0):
        kappa = 1.0 if math.isclose(po, 1.0) else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)

    return {
        "n_items": n,
        "exact_agreement": round(po, 4),
        "within_tolerance_agreement": round(tol_hits / n, 4),
        "tolerance": tolerance,
        "mae": round(mae, 4),
        "cohens_kappa": round(kappa, 4),
        "agreement_band": (
            "almost_perfect" if kappa >= 0.81 else
            "substantial" if kappa >= 0.61 else
            "moderate" if kappa >= 0.41 else
            "fair" if kappa >= 0.21 else
            "slight_or_poor"
        ),
    }


def detect_judge_bias(
    evaluations: list[dict[str, Any]],
    bias_threshold: float = 0.5,
) -> dict[str, Any]:
    """Measure each judge's mean offset vs candidate-dimension consensus."""
    if not isinstance(evaluations, list) or not evaluations:
        raise ValueError("evaluations must be a non-empty list")
    if bias_threshold <= 0:
        raise ValueError("bias_threshold must be > 0")

    consensus_buckets: dict[tuple[str, str], list[float]] = {}
    records: list[tuple[str, str, str, float]] = []

    for idx, ev in enumerate(evaluations):
        if not isinstance(ev, dict):
            raise ValueError(f"evaluation[{idx}] must be an object")
        cand = str(ev.get("candidate_id", "")).strip()
        judge = str(ev.get("judge_id", "")).strip()
        scores = ev.get("scores", {})
        if not cand or not judge or not isinstance(scores, dict):
            continue
        for dim_id, raw_val in scores.items():
            val = float(raw_val)
            key = (cand, str(dim_id))
            consensus_buckets.setdefault(key, []).append(val)
            records.append((judge, cand, str(dim_id), val))

    consensus = {k: statistics.mean(v) for k, v in consensus_buckets.items() if len(v) >= 2}
    judge_offsets: dict[str, list[float]] = {}
    for judge, cand, dim_id, val in records:
        if (cand, dim_id) in consensus:
            judge_offsets.setdefault(judge, []).append(val - consensus[(cand, dim_id)])

    profiles: list[dict[str, Any]] = []
    bias_map: dict[str, float] = {}
    for judge, diffs in sorted(judge_offsets.items()):
        mean_off = statistics.mean(diffs)
        bias_map[judge] = mean_off
        if mean_off >= bias_threshold:
            tendency = "lenient"
        elif mean_off <= -bias_threshold:
            tendency = "harsh"
        else:
            tendency = "calibrated"
        profiles.append({
            "judge_id": judge,
            "shared_ratings": len(diffs),
            "mean_offset": round(mean_off, 4),
            "tendency": tendency,
        })

    calibrated = [
        {"judge_id": j, "candidate_id": c, "dimension": d, "raw": round(v, 3), "calibrated": round(v - bias_map.get(j, 0.0), 3)}
        for j, c, d, v in records
    ]
    return {
        "bias_threshold": bias_threshold,
        "judge_count": len(profiles),
        "judges": profiles,
        "flagged_judges": [p["judge_id"] for p in profiles if p["tendency"] != "calibrated"],
        "calibrated_ratings": calibrated,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_rubric":
            result = validate_rubric(args["dimensions"])
        elif tool_name == "score_candidates":
            result = score_candidates(
                dimensions=args["dimensions"],
                evaluations=args["evaluations"],
                aggregation=str(args.get("aggregation", "mean")),
            )
        elif tool_name == "inter_rater_agreement":
            result = inter_rater_agreement(
                ratings_a=args["ratings_a"],
                ratings_b=args["ratings_b"],
                tolerance=float(args.get("tolerance", 1.0)),
            )
        elif tool_name == "detect_judge_bias":
            result = detect_judge_bias(
                evaluations=args["evaluations"],
                bias_threshold=float(args.get("bias_threshold", 0.5)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-criteria rubric scorer and calibration engine")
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
