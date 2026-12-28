"""Golden evaluation dataset version differ, label-drift TVD auditor, and comparability scorer."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-eval-golden-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_golden_sets",
        "description": "Diff v1 vs v2 golden evaluation datasets tracking added, removed, relabeled, and edited items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dataset_v1": {"type": "array", "items": {"type": "object"}},
                "dataset_v2": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["dataset_v1", "dataset_v2"],
        },
    },
    {
        "name": "measure_label_drift",
        "description": "Measure label/category distribution shift using Total Variation Distance (TVD).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dataset_v1": {"type": "array", "items": {"type": "object"}},
                "dataset_v2": {"type": "array", "items": {"type": "object"}},
                "field": {"type": "string", "default": "expected"},
            },
            "required": ["dataset_v1", "dataset_v2"],
        },
    },
    {
        "name": "score_comparability",
        "description": "Score whether benchmark results on v1 and v2 remain directly comparable.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dataset_v1": {"type": "array", "items": {"type": "object"}},
                "dataset_v2": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["dataset_v1", "dataset_v2"],
        },
    },
    {
        "name": "render_changelog_md",
        "description": "Render a structured Markdown dataset changelog summarizing v1-to-v2 changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dataset_v1": {"type": "array", "items": {"type": "object"}},
                "dataset_v2": {"type": "array", "items": {"type": "object"}},
                "version_v1": {"type": "string", "default": "v1"},
                "version_v2": {"type": "string", "default": "v2"},
            },
            "required": ["dataset_v1", "dataset_v2"],
        },
    },
]


def _index_dataset(rows: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{label} must be a non-empty list")
    indexed: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(rows):
        if not isinstance(raw, dict):
            raise ValueError(f"{label}[{idx}] must be an object")
        item_id = str(raw.get("id", "")).strip()
        if not item_id:
            raise ValueError(f"{label}[{idx}] missing non-empty 'id'")
        if item_id in indexed:
            raise ValueError(f"duplicate id '{item_id}' in {label}")
        indexed[item_id] = raw
    return indexed


def diff_golden_sets(
    dataset_v1: list[dict[str, Any]],
    dataset_v2: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare v1 and v2 golden datasets item-by-item."""
    m1 = _index_dataset(dataset_v1, "dataset_v1")
    m2 = _index_dataset(dataset_v2, "dataset_v2")
    k1 = set(m1.keys())
    k2 = set(m2.keys())

    added = sorted(k2 - k1)
    removed = sorted(k1 - k2)
    relabeled: list[dict[str, Any]] = []
    prompt_edited: list[str] = []
    unchanged = 0

    for item_id in sorted(k1 & k2):
        a, b = m1[item_id], m2[item_id]
        exp_changed = a.get("expected") != b.get("expected")
        inp_changed = a.get("input", a.get("prompt")) != b.get("input", b.get("prompt"))
        if exp_changed:
            relabeled.append({"id": item_id, "v1_expected": a.get("expected"), "v2_expected": b.get("expected")})
        if inp_changed:
            prompt_edited.append(item_id)
        if not exp_changed and not inp_changed:
            unchanged += 1

    return {
        "plugin_id": PLUGIN_ID,
        "v1_count": len(m1),
        "v2_count": len(m2),
        "added_count": len(added),
        "removed_count": len(removed),
        "relabeled_count": len(relabeled),
        "prompt_edited_count": len(prompt_edited),
        "unchanged_count": unchanged,
        "added_ids": added,
        "removed_ids": removed,
        "relabeled": relabeled,
        "prompt_edited_ids": prompt_edited,
    }


def measure_label_drift(
    dataset_v1: list[dict[str, Any]],
    dataset_v2: list[dict[str, Any]],
    field: str = "expected",
) -> dict[str, Any]:
    """Compute Total Variation Distance (TVD) between v1 and v2 label distributions."""
    m1 = _index_dataset(dataset_v1, "dataset_v1")
    m2 = _index_dataset(dataset_v2, "dataset_v2")
    c1 = Counter(str(r.get(field, "missing")) for r in m1.values())
    c2 = Counter(str(r.get(field, "missing")) for r in m2.values())
    n1 = len(m1)
    n2 = len(m2)
    labels = sorted(set(c1) | set(c2))

    rows: list[dict[str, Any]] = []
    abs_sum = 0.0
    for lbl in labels:
        p1 = c1[lbl] / n1
        p2 = c2[lbl] / n2
        abs_sum += abs(p2 - p1)
        rows.append({
            "label": lbl,
            "v1_ratio": round(p1, 4),
            "v2_ratio": round(p2, 4),
            "delta": round(p2 - p1, 4),
        })
    tvd = 0.5 * abs_sum
    band = "stable" if tvd < 0.08 else ("moderate_drift" if tvd < 0.20 else "severe_drift")
    return {
        "plugin_id": PLUGIN_ID,
        "field": field,
        "tvd": round(tvd, 4),
        "drift_band": band,
        "distribution": rows,
    }


def score_comparability(
    dataset_v1: list[dict[str, Any]],
    dataset_v2: list[dict[str, Any]],
) -> dict[str, Any]:
    """Rate whether v1 and v2 evaluation scores can be compared directly."""
    diff = diff_golden_sets(dataset_v1, dataset_v2)
    drift = measure_label_drift(dataset_v1, dataset_v2, field="expected")
    union_n = max(1, diff["v1_count"] + diff["added_count"])
    shared_n = diff["v1_count"] - diff["removed_count"]
    churn_ratio = (diff["added_count"] + diff["removed_count"]) / union_n
    relabel_ratio = diff["relabeled_count"] / max(1, shared_n)
    edit_ratio = diff["prompt_edited_count"] / max(1, shared_n)

    score = 100.0
    score -= min(40.0, churn_ratio * 80.0)
    score -= min(35.0, relabel_ratio * 100.0)
    score -= min(15.0, edit_ratio * 40.0)
    score -= min(20.0, drift["tvd"] * 50.0)
    final = round(max(0.0, score), 1)
    verdict = "directly_comparable" if final >= 85.0 else ("compare_on_shared_subset" if final >= 60.0 else "rerun_baseline_required")
    return {
        "plugin_id": PLUGIN_ID,
        "comparability_score": final,
        "verdict": verdict,
        "churn_ratio": round(churn_ratio, 4),
        "relabel_ratio": round(relabel_ratio, 4),
        "label_tvd": drift["tvd"],
    }


def render_changelog_md(
    dataset_v1: list[dict[str, Any]],
    dataset_v2: list[dict[str, Any]],
    version_v1: str = "v1",
    version_v2: str = "v2",
) -> dict[str, Any]:
    """Render Markdown summary of golden dataset changes and comparability verdict."""
    diff = diff_golden_sets(dataset_v1, dataset_v2)
    comp = score_comparability(dataset_v1, dataset_v2)
    lines = [
        f"## Golden Dataset Changelog ({version_v1} -> {version_v2})",
        "",
        f"- Comparability: **{comp['verdict']}** (score {comp['comparability_score']}/100)",
        f"- Size: {diff['v1_count']} -> {diff['v2_count']} (+{diff['added_count']} / -{diff['removed_count']})",
        f"- Relabeled: {diff['relabeled_count']} | Prompt edited: {diff['prompt_edited_count']}",
    ]
    if diff["relabeled"]:
        lines.append("")
        lines.append("### Relabeled Cases")
        for r in diff["relabeled"][:10]:
            lines.append(f"- `{r['id']}`: `{r['v1_expected']}` -> `{r['v2_expected']}`")
    return {
        "plugin_id": PLUGIN_ID,
        "verdict": comp["verdict"],
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "diff_golden_sets":
        return diff_golden_sets(dataset_v1=args["dataset_v1"], dataset_v2=args["dataset_v2"])
    if name == "measure_label_drift":
        return measure_label_drift(
            dataset_v1=args["dataset_v1"],
            dataset_v2=args["dataset_v2"],
            field=str(args.get("field", "expected")),
        )
    if name == "score_comparability":
        return score_comparability(dataset_v1=args["dataset_v1"], dataset_v2=args["dataset_v2"])
    if name == "render_changelog_md":
        return render_changelog_md(
            dataset_v1=args["dataset_v1"],
            dataset_v2=args["dataset_v2"],
            version_v1=str(args.get("version_v1", "v1")),
            version_v2=str(args.get("version_v2", "v2")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Golden Reference Version Diff & Drift QA CLI")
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
