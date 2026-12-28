"""Evaluation rubric validator, version differ, weight-parity auditor, and score-shift simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-eval-rubric-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_rubric",
        "description": "Validate grading rubric criteria, unique IDs, weight sum parity, and anchor definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rubric": {"type": "object"},
                "weight_tolerance": {"type": "number", "default": 0.01},
            },
            "required": ["rubric"],
        },
    },
    {
        "name": "diff_rubrics",
        "description": "Diff v1 vs v2 rubrics reporting added/removed criteria, weight deltas, and anchor/scale changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rubric_v1": {"type": "object"},
                "rubric_v2": {"type": "object"},
            },
            "required": ["rubric_v1", "rubric_v2"],
        },
    },
    {
        "name": "simulate_score_shift",
        "description": "Replay sample criterion-level score records under v1 and v2 rubrics to measure total score shift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rubric_v1": {"type": "object"},
                "rubric_v2": {"type": "object"},
                "samples": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rubric_v1", "rubric_v2", "samples"],
        },
    },
    {
        "name": "render_rubric_changelog",
        "description": "Generate a Markdown changelog summarizing rubric revisions and comparability verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rubric_v1": {"type": "object"},
                "rubric_v2": {"type": "object"},
                "label_v1": {"type": "string", "default": "v1"},
                "label_v2": {"type": "string", "default": "v2"},
            },
            "required": ["rubric_v1", "rubric_v2"],
        },
    },
]


def _parse_criteria(rubric: dict[str, Any], label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(rubric, dict):
        raise ValueError(f"{label} must be a JSON object")
    items = rubric.get("criteria")
    if not isinstance(items, list) or not items:
        raise ValueError(f"{label} must contain a non-empty 'criteria' list")
    out: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"{label}.criteria[{idx}] must be an object")
        cid = str(raw.get("id", "")).strip()
        if not cid:
            raise ValueError(f"{label}.criteria[{idx}] missing non-empty 'id'")
        if cid in out:
            raise ValueError(f"duplicate criterion id '{cid}' in {label}")
        out[cid] = {
            "id": cid,
            "weight": float(raw.get("weight", 0.0)),
            "min_score": float(raw.get("min_score", 0.0)),
            "max_score": float(raw.get("max_score", 5.0)),
            "anchors": raw.get("anchors", {}) if isinstance(raw.get("anchors"), dict) else {},
            "description": str(raw.get("description", "")),
        }
    return out


def validate_rubric(rubric: dict[str, Any], weight_tolerance: float = 0.01) -> dict[str, Any]:
    """Validate criterion IDs, score bounds, weight normalization, and anchors."""
    criteria = _parse_criteria(rubric, "rubric")
    issues: list[dict[str, str]] = []
    weight_sum = sum(c["weight"] for c in criteria.values())

    for cid, spec in sorted(criteria.items()):
        if spec["weight"] <= 0.0:
            issues.append({"criterion": cid, "severity": "high", "code": "non_positive_weight"})
        if spec["max_score"] <= spec["min_score"]:
            issues.append({"criterion": cid, "severity": "high", "code": "invalid_score_bounds"})
        if not spec["anchors"]:
            issues.append({"criterion": cid, "severity": "low", "code": "missing_anchors"})

    if abs(weight_sum - 1.0) > max(1e-4, float(weight_tolerance)):
        issues.append({"criterion": "*", "severity": "high", "code": f"weight_sum_drift:{round(weight_sum, 4)}"})

    return {
        "plugin_id": PLUGIN_ID,
        "criterion_count": len(criteria),
        "weight_sum": round(weight_sum, 4),
        "valid": not any(i["severity"] == "high" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def diff_rubrics(rubric_v1: dict[str, Any], rubric_v2: dict[str, Any]) -> dict[str, Any]:
    """Compare two rubric definitions for criteria, weight, scale, and anchor diffs."""
    c1 = _parse_criteria(rubric_v1, "rubric_v1")
    c2 = _parse_criteria(rubric_v2, "rubric_v2")
    added = sorted(set(c2) - set(c1))
    removed = sorted(set(c1) - set(c2))
    weight_changes: list[dict[str, Any]] = []
    scale_changes: list[dict[str, Any]] = []
    anchor_changes: list[str] = []

    for cid in sorted(set(c1) & set(c2)):
        a, b = c1[cid], c2[cid]
        delta_w = round(b["weight"] - a["weight"], 4)
        if abs(delta_w) > 1e-4:
            weight_changes.append({"id": cid, "v1_weight": a["weight"], "v2_weight": b["weight"], "delta": delta_w})
        if (a["min_score"], a["max_score"]) != (b["min_score"], b["max_score"]):
            scale_changes.append({
                "id": cid,
                "v1_scale": [a["min_score"], a["max_score"]],
                "v2_scale": [b["min_score"], b["max_score"]],
            })
        if a["anchors"] != b["anchors"]:
            anchor_changes.append(cid)

    major_change = bool(added or removed or scale_changes)
    if major_change:
        verdict = "major_recalibration_needed"
    elif weight_changes or anchor_changes:
        verdict = "minor_drift_recheck"
    else:
        verdict = "identical"
    return {
        "plugin_id": PLUGIN_ID,
        "verdict": verdict,
        "v1_criteria_count": len(c1),
        "v2_criteria_count": len(c2),
        "added_criteria": added,
        "removed_criteria": removed,
        "weight_changes": weight_changes,
        "scale_changes": scale_changes,
        "anchor_changed_ids": anchor_changes,
    }


def _weighted_normalized_score(criteria: dict[str, dict[str, Any]], scores: dict[str, Any]) -> float:
    w_sum = 0.0
    total = 0.0
    for cid, spec in criteria.items():
        if cid not in scores:
            continue
        raw = float(scores[cid])
        span = spec["max_score"] - spec["min_score"]
        norm = ((raw - spec["min_score"]) / span) if span > 0 else 0.0
        norm = max(0.0, min(1.0, norm))
        total += spec["weight"] * norm
        w_sum += spec["weight"]
    return (total / w_sum) if w_sum > 0 else 0.0


def simulate_score_shift(
    rubric_v1: dict[str, Any],
    rubric_v2: dict[str, Any],
    samples: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute how normalized total scores shift for sample records from v1 to v2."""
    c1 = _parse_criteria(rubric_v1, "rubric_v1")
    c2 = _parse_criteria(rubric_v2, "rubric_v2")
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list")

    rows: list[dict[str, Any]] = []
    deltas: list[float] = []
    for idx, sample in enumerate(samples, start=1):
        sc_map = sample.get("scores", sample) if isinstance(sample, dict) else {}
        s1 = _weighted_normalized_score(c1, sc_map)
        s2 = _weighted_normalized_score(c2, sc_map)
        d = s2 - s1
        deltas.append(d)
        rows.append({
            "id": str(sample.get("id", f"s-{idx}")) if isinstance(sample, dict) else f"s-{idx}",
            "score_v1": round(s1, 4),
            "score_v2": round(s2, 4),
            "delta": round(d, 4),
        })

    mean_shift = sum(deltas) / len(deltas)
    max_abs = max(abs(d) for d in deltas)
    return {
        "plugin_id": PLUGIN_ID,
        "sample_count": len(rows),
        "mean_score_shift": round(mean_shift, 4),
        "max_abs_shift": round(max_abs, 4),
        "shifts": rows,
    }


def render_rubric_changelog(
    rubric_v1: dict[str, Any],
    rubric_v2: dict[str, Any],
    label_v1: str = "v1",
    label_v2: str = "v2",
) -> dict[str, Any]:
    """Render concise Markdown changelog summarizing rubric modifications."""
    diff = diff_rubrics(rubric_v1, rubric_v2)
    lines = [
        f"## Rubric Changelog ({label_v1} -> {label_v2})",
        "",
        f"- Verdict: **{diff['verdict']}**",
        f"- Criteria: {diff['v1_criteria_count']} -> {diff['v2_criteria_count']}",
    ]
    if diff["added_criteria"]:
        lines.append(f"- Added: {', '.join(f'`{x}`' for x in diff['added_criteria'])}")
    if diff["removed_criteria"]:
        lines.append(f"- Removed: {', '.join(f'`{x}`' for x in diff['removed_criteria'])}")
    for wc in diff["weight_changes"]:
        lines.append(f"- Weight `{wc['id']}`: {wc['v1_weight']} -> {wc['v2_weight']} ({wc['delta']:+.4f})")
    return {
        "plugin_id": PLUGIN_ID,
        "verdict": diff["verdict"],
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "validate_rubric":
        return validate_rubric(rubric=args["rubric"], weight_tolerance=float(args.get("weight_tolerance", 0.01)))
    if name == "diff_rubrics":
        return diff_rubrics(rubric_v1=args["rubric_v1"], rubric_v2=args["rubric_v2"])
    if name == "simulate_score_shift":
        return simulate_score_shift(
            rubric_v1=args["rubric_v1"],
            rubric_v2=args["rubric_v2"],
            samples=args["samples"],
        )
    if name == "render_rubric_changelog":
        return render_rubric_changelog(
            rubric_v1=args["rubric_v1"],
            rubric_v2=args["rubric_v2"],
            label_v1=str(args.get("label_v1", "v1")),
            label_v2=str(args.get("label_v2", "v2")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Eval Rubric Version Diff & Weight Parity CLI")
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
