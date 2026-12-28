"""Mobile App Size, Cold-Start & Frame Budgeter - stdlib only.

Analyzes module bundle breakdowns, cold-start span traces, and frame timings
against 60Hz/90Hz/120Hz budgets, detecting jank and baseline regressions.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-perf-budget"

FRAME_BUDGETS_MS: dict[int, float] = {
    60: 16.67,
    90: 11.11,
    120: 8.33,
}

DEFAULT_BUNDLE_BUDGET_BYTES = 25 * 1024 * 1024  # 25 MiB
DEFAULT_COLD_START_BUDGET_MS = 1800.0
DEFAULT_MAX_JANK_PCT = 5.0

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_bundle_size",
        "description": "Audit mobile module bundle sizes against total and per-module byte budgets plus optional baseline diffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "array", "description": "List of {name, category, bytes} module dicts."},
                "total_budget_bytes": {"type": "integer", "description": "Total bundle byte limit (default 26214400)."},
                "category_budgets": {"type": "object", "description": "Optional category -> max byte limits."},
                "baseline_modules": {"type": "array", "description": "Optional baseline module list for regression detection."},
                "max_growth_pct": {"type": "number", "description": "Allowed total size growth percent vs baseline (default 5.0)."},
            },
            "required": ["modules"],
        },
    },
    {
        "name": "analyze_cold_start",
        "description": "Analyze cold-start timing spans, main-thread blockers, and total duration against target budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "description": "List of {name, duration_ms, main_thread} startup spans."},
                "budget_ms": {"type": "number", "description": "Target cold-start time in ms (default 1800)."},
                "blocker_threshold_ms": {"type": "number", "description": "Flag main-thread spans above this duration (default 250)."},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "audit_frame_budget",
        "description": "Evaluate frame duration samples (ms) against 60Hz (16.67ms), 90Hz (11.11ms), or 120Hz (8.33ms) budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "frame_times_ms": {"type": "array", "items": {"type": "number"}, "description": "Recorded frame durations in ms."},
                "target_hz": {"type": "integer", "enum": [60, 90, 120], "description": "Display refresh rate target (default 60)."},
                "max_jank_pct": {"type": "number", "description": "Maximum allowed percent of dropped frames (default 5.0)."},
            },
            "required": ["frame_times_ms"],
        },
    },
    {
        "name": "diff_perf_baselines",
        "description": "Compare current vs baseline mobile performance summary metrics and return a pass/block regression gate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object", "description": "Baseline metrics {bundle_bytes, cold_start_ms, p95_frame_ms}."},
                "current": {"type": "object", "description": "Current metrics {bundle_bytes, cold_start_ms, p95_frame_ms}."},
                "thresholds": {"type": "object", "description": "Optional max_growth_pct overrides per metric."},
            },
            "required": ["baseline", "current"],
        },
    },
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(rank))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = rank - lo
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac, 2)


def audit_bundle_size(
    modules: list[dict[str, Any]],
    total_budget_bytes: int = DEFAULT_BUNDLE_BUDGET_BYTES,
    category_budgets: dict[str, int] | None = None,
    baseline_modules: list[dict[str, Any]] | None = None,
    max_growth_pct: float = 5.0,
) -> dict[str, Any]:
    """Analyze mobile bundle size by category and optional baseline deltas."""
    if not isinstance(modules, list) or not modules:
        raise ValueError("modules must be a non-empty list")

    by_category: dict[str, int] = {}
    items: list[dict[str, Any]] = []
    total_bytes = 0
    for idx, m in enumerate(modules):
        if not isinstance(m, dict):
            raise ValueError(f"modules[{idx}] must be an object")
        name = str(m.get("name") or f"module-{idx + 1}").strip()
        cat = str(m.get("category") or "other").strip().lower()
        size = m.get("bytes", 0)
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValueError(f"module '{name}': bytes must be a non-negative integer")
        total_bytes += size
        by_category[cat] = by_category.get(cat, 0) + size
        items.append({"name": name, "category": cat, "bytes": size})

    budget = max(1, int(total_budget_bytes))
    cat_violations: list[dict[str, Any]] = []
    if isinstance(category_budgets, dict):
        for cat, cap in category_budgets.items():
            actual = by_category.get(cat.lower(), 0)
            if isinstance(cap, int) and actual > cap:
                cat_violations.append({"category": cat.lower(), "bytes": actual, "budget_bytes": cap, "excess_bytes": actual - cap})

    items.sort(key=lambda x: x["bytes"], reverse=True)
    for it in items:
        it["share_pct"] = round((it["bytes"] / total_bytes) * 100.0, 2) if total_bytes else 0.0

    growth_pct = 0.0
    regressed_modules: list[dict[str, Any]] = []
    baseline_total = None
    if baseline_modules is not None:
        base_map: dict[str, int] = {}
        for bm in baseline_modules:
            if isinstance(bm, dict) and bm.get("name"):
                base_map[str(bm["name"]).strip()] = int(bm.get("bytes", 0))
        baseline_total = sum(base_map.values())
        if baseline_total > 0:
            growth_pct = round(((total_bytes - baseline_total) / baseline_total) * 100.0, 2)
        for it in items:
            prev = base_map.get(it["name"], 0)
            delta = it["bytes"] - prev
            if delta > 0 and (prev == 0 or (delta / prev) * 100.0 > float(max_growth_pct)):
                regressed_modules.append({"name": it["name"], "baseline_bytes": prev, "current_bytes": it["bytes"], "delta_bytes": delta})

    total_ok = total_bytes <= budget
    growth_ok = baseline_total is None or growth_pct <= float(max_growth_pct)
    return {
        "passed": total_ok and not cat_violations and growth_ok,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 3),
        "budget_bytes": budget,
        "headroom_bytes": budget - total_bytes,
        "baseline_total_bytes": baseline_total,
        "growth_pct": growth_pct,
        "by_category": by_category,
        "category_violations": cat_violations,
        "regressed_modules": regressed_modules,
        "top_modules": items[:5],
    }


def analyze_cold_start(
    spans: list[dict[str, Any]],
    budget_ms: float = DEFAULT_COLD_START_BUDGET_MS,
    blocker_threshold_ms: float = 250.0,
) -> dict[str, Any]:
    """Analyze cold-start spans and identify blocking main-thread stages."""
    if not isinstance(spans, list) or not spans:
        raise ValueError("spans must be a non-empty list")

    main_total = 0.0
    bg_total = 0.0
    blockers: list[dict[str, Any]] = []
    normalized: list[dict[str, Any]] = []

    for idx, sp in enumerate(spans):
        if not isinstance(sp, dict):
            raise ValueError(f"spans[{idx}] must be an object")
        name = str(sp.get("name") or f"span-{idx + 1}").strip()
        dur = float(sp.get("duration_ms", 0.0))
        if dur < 0 or not math.isfinite(dur):
            raise ValueError(f"span '{name}': duration_ms must be non-negative and finite")
        is_main = bool(sp.get("main_thread", True))
        if is_main:
            main_total += dur
            if dur >= float(blocker_threshold_ms):
                blockers.append({"name": name, "duration_ms": round(dur, 2)})
        else:
            bg_total += dur
        normalized.append({"name": name, "duration_ms": round(dur, 2), "main_thread": is_main})

    normalized.sort(key=lambda s: s["duration_ms"], reverse=True)
    blockers.sort(key=lambda s: s["duration_ms"], reverse=True)
    total_ms = round(main_total, 2)
    target = max(1.0, float(budget_ms))
    return {
        "passed": total_ms <= target and not blockers,
        "budget_ms": target,
        "main_thread_total_ms": total_ms,
        "background_total_ms": round(bg_total, 2),
        "headroom_ms": round(target - total_ms, 2),
        "blocker_count": len(blockers),
        "blockers": blockers,
        "slowest_spans": normalized[:5],
    }


def audit_frame_budget(
    frame_times_ms: list[float],
    target_hz: int = 60,
    max_jank_pct: float = DEFAULT_MAX_JANK_PCT,
) -> dict[str, Any]:
    """Audit frame duration samples against 60Hz, 90Hz, or 120Hz frame budgets."""
    hz = int(target_hz)
    if hz not in FRAME_BUDGETS_MS:
        raise ValueError(f"Unsupported target_hz {hz} (expected 60, 90, or 120)")
    if not isinstance(frame_times_ms, list) or not frame_times_ms:
        raise ValueError("frame_times_ms must be a non-empty list")

    vals: list[float] = []
    for raw in frame_times_ms:
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError("frame_times_ms entries must be numeric")
        v = float(raw)
        if v < 0 or not math.isfinite(v):
            raise ValueError("frame_times_ms entries must be non-negative and finite")
        vals.append(v)

    vals.sort()
    budget = FRAME_BUDGETS_MS[hz]
    dropped = sum(1 for v in vals if v > budget)
    severe_jank = sum(1 for v in vals if v > budget * 2.0)
    jank_pct = round((dropped / len(vals)) * 100.0, 2)
    avg_ms = round(sum(vals) / len(vals), 2)
    p50 = _percentile(vals, 50)
    p95 = _percentile(vals, 95)
    p99 = _percentile(vals, 99)

    return {
        "passed": jank_pct <= float(max_jank_pct) and p95 <= budget,
        "target_hz": hz,
        "budget_ms": budget,
        "sample_count": len(vals),
        "dropped_frames": dropped,
        "severe_jank_frames": severe_jank,
        "jank_pct": jank_pct,
        "max_jank_pct": float(max_jank_pct),
        "avg_ms": avg_ms,
        "p50_ms": p50,
        "p95_ms": p95,
        "p99_ms": p99,
        "max_ms": round(vals[-1], 2),
        "p95_headroom_ms": round(budget - p95, 2),
    }


def diff_perf_baselines(
    baseline: dict[str, Any],
    current: dict[str, Any],
    thresholds: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compare current vs baseline performance metrics and flag regressions."""
    if not isinstance(baseline, dict) or not isinstance(current, dict):
        raise ValueError("baseline and current must be JSON objects")

    default_caps = {
        "bundle_bytes": 5.0,
        "cold_start_ms": 10.0,
        "p95_frame_ms": 8.0,
    }
    caps = dict(default_caps)
    if isinstance(thresholds, dict):
        for k, v in thresholds.items():
            if isinstance(v, (int, float)) and v >= 0:
                caps[str(k)] = float(v)

    comparisons: dict[str, dict[str, Any]] = {}
    regressions: list[str] = []

    for metric in sorted(set(baseline) & set(current)):
        b_val = baseline[metric]
        c_val = current[metric]
        if not isinstance(b_val, (int, float)) or not isinstance(c_val, (int, float)):
            continue
        if b_val <= 0:
            pct = 0.0
        else:
            pct = round(((c_val - b_val) / b_val) * 100.0, 2)
        cap = caps.get(metric, 10.0)
        regressed = pct > cap
        if regressed:
            regressions.append(metric)
        comparisons[metric] = {
            "baseline": b_val,
            "current": c_val,
            "delta": round(c_val - b_val, 3),
            "growth_pct": pct,
            "threshold_pct": cap,
            "regressed": regressed,
        }

    return {
        "passed": len(regressions) == 0,
        "gate_decision": "PASS" if not regressions else "BLOCK",
        "regression_count": len(regressions),
        "regressions": regressions,
        "comparisons": comparisons,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_bundle_size":
        return audit_bundle_size(
            modules=args["modules"],
            total_budget_bytes=args.get("total_budget_bytes", DEFAULT_BUNDLE_BUDGET_BYTES),
            category_budgets=args.get("category_budgets"),
            baseline_modules=args.get("baseline_modules"),
            max_growth_pct=args.get("max_growth_pct", 5.0),
        )
    if name == "analyze_cold_start":
        return analyze_cold_start(
            spans=args["spans"],
            budget_ms=args.get("budget_ms", DEFAULT_COLD_START_BUDGET_MS),
            blocker_threshold_ms=args.get("blocker_threshold_ms", 250.0),
        )
    if name == "audit_frame_budget":
        return audit_frame_budget(
            frame_times_ms=args["frame_times_ms"],
            target_hz=args.get("target_hz", 60),
            max_jank_pct=args.get("max_jank_pct", DEFAULT_MAX_JANK_PCT),
        )
    if name == "diff_perf_baselines":
        return diff_perf_baselines(
            baseline=args["baseline"],
            current=args["current"],
            thresholds=args.get("thresholds"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile App Size, Cold-Start & Frame Budgeter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
