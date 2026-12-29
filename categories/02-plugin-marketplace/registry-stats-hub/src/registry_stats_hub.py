"""Pure-stdlib marketplace catalog analytics rollup (Gini, entropy, LOC/test distributions)."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-registry-stats-hub"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_category_gini",
        "description": "Compute category counts, shares, and Gini inequality coefficient.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "compute_mode_mix",
        "description": "Compute execution-mode distribution and normalized Shannon entropy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "compute_quality_distributions",
        "description": "Summarize min, median, mean, p90, and max for effective_loc and test_count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "min_loc": {"type": "integer"},
                "min_tests": {"type": "integer"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "find_underserved_categories",
        "description": "Identify categories below target or median counts with exact deficit recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "target_per_category": {"type": "integer"},
                "expected_categories": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "render_registry_stats_report",
        "description": "Render a Markdown marketplace analytics rollup report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "target_per_category": {"type": "integer"},
            },
            "required": ["catalog"],
        },
    },
]


def _gini(values: list[int]) -> float:
    n = len(values)
    total = sum(values)
    if n <= 1 or total == 0:
        return 0.0
    ordered = sorted(values)
    weighted = sum((2 * (i + 1) - n - 1) * v for i, v in enumerate(ordered))
    return round(weighted / (n * total), 4)


def _summary_stats(nums: list[int]) -> dict[str, float | int]:
    if not nums:
        return {"count": 0, "min": 0, "median": 0.0, "mean": 0.0, "p90": 0.0, "max": 0}
    ordered = sorted(nums)
    rank = (len(ordered) - 1) * 0.9
    lo, hi = math.floor(rank), math.ceil(rank)
    p90 = ordered[lo] if lo == hi else ordered[lo] * (1.0 - (rank - lo)) + ordered[hi] * (rank - lo)
    return {
        "count": len(ordered),
        "min": ordered[0],
        "median": round(float(statistics.median(ordered)), 2),
        "mean": round(float(statistics.fmean(ordered)), 2),
        "p90": round(float(p90), 2),
        "max": ordered[-1],
    }


def compute_category_gini(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute category counts, shares, and Gini inequality coefficient."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    counts: dict[str, int] = {}
    for entry in catalog:
        cat = str(entry.get("category") or "uncategorized")
        counts[cat] = counts.get(cat, 0) + 1
    total = len(catalog)
    gini_val = _gini(list(counts.values()))
    shares = {c: round(n / total, 4) for c, n in sorted(counts.items())} if total else {}
    return {
        "total_plugins": total,
        "category_count": len(counts),
        "gini": gini_val,
        "balance_grade": "balanced" if gini_val <= 0.15 else ("moderate" if gini_val <= 0.35 else "skewed"),
        "counts": dict(sorted(counts.items())),
        "shares": shares,
    }


def compute_mode_mix(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute execution-mode distribution and Shannon entropy."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    counts: dict[str, int] = {}
    for entry in catalog:
        mode = str(entry.get("execution_mode") or "unspecified")
        counts[mode] = counts.get(mode, 0) + 1
    total = len(catalog)
    shares = {m: round(n / total, 4) for m, n in sorted(counts.items())} if total else {}
    entropy = 0.0
    if total > 0:
        for n in counts.values():
            p = n / total
            if p > 0:
                entropy -= p * math.log2(p)
    max_entropy = math.log2(len(counts)) if len(counts) > 1 else 1.0
    return {
        "total_plugins": total,
        "mode_count": len(counts),
        "counts": dict(sorted(counts.items())),
        "shares": shares,
        "entropy_bits": round(entropy, 4),
        "normalized_entropy": round(entropy / max_entropy, 4) if len(counts) > 1 else 0.0,
    }


def compute_quality_distributions(
    catalog: list[dict[str, Any]],
    min_loc: int = 220,
    min_tests: int = 8,
) -> dict[str, Any]:
    """Summarize effective_loc and test_count distributions and floor outliers."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    locs: list[int] = []
    tests: list[int] = []
    below_loc: list[str] = []
    below_tests: list[str] = []

    for entry in catalog:
        pid = str(entry.get("id") or entry.get("slug") or "unknown")
        if "effective_loc" in entry and entry["effective_loc"] is not None:
            lv = int(entry["effective_loc"])
            locs.append(lv)
            if lv < min_loc:
                below_loc.append(pid)
        if "test_count" in entry and entry["test_count"] is not None:
            tv = int(entry["test_count"])
            tests.append(tv)
            if tv < min_tests:
                below_tests.append(pid)

    return {
        "effective_loc": _summary_stats(locs),
        "test_count": _summary_stats(tests),
        "total_effective_loc": sum(locs),
        "total_tests": sum(tests),
        "below_loc_floor": sorted(below_loc),
        "below_test_floor": sorted(below_tests),
    }


def find_underserved_categories(
    catalog: list[dict[str, Any]],
    target_per_category: int | None = None,
    expected_categories: list[str] | None = None,
) -> dict[str, Any]:
    """Find categories below target or median plugin counts."""
    cat_stats = compute_category_gini(catalog)
    counts = dict(cat_stats["counts"])
    for c in (expected_categories or []):
        counts.setdefault(str(c), 0)
    if not counts:
        return {"target": 0, "underserved_count": 0, "underserved": []}

    target = int(target_per_category) if target_per_category is not None else int(math.ceil(statistics.median(counts.values())))
    underserved = [
        {"category": cat, "current": cnt, "target": target, "deficit": target - cnt}
        for cat, cnt in sorted(counts.items())
        if cnt < target
    ]
    underserved.sort(key=lambda u: (-u["deficit"], u["category"]))
    return {
        "target": target,
        "underserved_count": len(underserved),
        "total_deficit": sum(u["deficit"] for u in underserved),
        "underserved": underserved,
    }


def render_registry_stats_report(
    catalog: list[dict[str, Any]],
    title: str = "Marketplace Registry Analytics Report",
    target_per_category: int | None = None,
) -> dict[str, Any]:
    """Render Markdown marketplace analytics report."""
    gini = compute_category_gini(catalog)
    modes = compute_mode_mix(catalog)
    qual = compute_quality_distributions(catalog)
    under = find_underserved_categories(catalog, target_per_category=target_per_category)

    lines = [
        f"# {title}",
        "",
        f"- Total Plugins: **{gini['total_plugins']}** | Categories: {gini['category_count']} | Gini: `{gini['gini']}` (`{gini['balance_grade']}`)",
        f"- Execution Modes: {modes['counts']} (normalized entropy: `{modes['normalized_entropy']}`)",
        f"- LOC: median={qual['effective_loc']['median']}, min={qual['effective_loc']['min']}, total={qual['total_effective_loc']}",
        f"- Tests: median={qual['test_count']['median']}, min={qual['test_count']['min']}, total={qual['total_tests']}",
    ]
    if under["underserved"]:
        lines.append("")
        lines.append("## Underserved Categories")
        for u in under["underserved"]:
            lines.append(f"- `{u['category']}`: {u['current']}/{u['target']} (need +{u['deficit']})")

    return {
        "title": title,
        "gini": gini["gini"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_category_gini":
            res = compute_category_gini(args["catalog"])
        elif tool_name == "compute_mode_mix":
            res = compute_mode_mix(args["catalog"])
        elif tool_name == "compute_quality_distributions":
            res = compute_quality_distributions(
                args["catalog"],
                min_loc=int(args.get("min_loc", 220)),
                min_tests=int(args.get("min_tests", 8)),
            )
        elif tool_name == "find_underserved_categories":
            res = find_underserved_categories(
                args["catalog"],
                target_per_category=args.get("target_per_category"),
                expected_categories=args.get("expected_categories"),
            )
        elif tool_name == "render_registry_stats_report":
            res = render_registry_stats_report(
                args["catalog"],
                title=str(args.get("title", "Marketplace Registry Analytics Report")),
                target_per_category=args.get("target_per_category"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Marketplace catalog analytics stats hub")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
