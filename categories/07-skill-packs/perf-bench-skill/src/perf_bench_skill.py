"""Offline micro-benchmark and load-testing methodology review toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-perf-bench-skill"

_VALID_GENERATORS = {"open_loop", "closed_loop"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_benchmark_design",
        "description": "Audit warm-up, generator loop mode, coordinated omission, traffic mix, and isolation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "warmup_discarded": {"type": "boolean"},
                "generator_mode": {"type": "string"},
                "coordinated_omission_fixed": {"type": "boolean"},
                "realistic_traffic_mix": {"type": "boolean"},
                "env_isolated": {"type": "boolean"},
                "repeat_runs": {"type": "integer"},
                "duration_sec": {"type": "integer"},
                "for_sla_validation": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "analyze_latency_variance",
        "description": "Compute median, mean, p95, p99, IQR, CV%, and outlier count from numeric samples.",
        "input_schema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "number"}},
                "max_cv_pct": {"type": "number"},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "evaluate_regression_gate",
        "description": "Compare baseline vs candidate latency/throughput deltas against gate limits.",
        "input_schema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "candidate": {"type": "object"},
                "max_p95_regress_pct": {"type": "number"},
                "max_p99_regress_pct": {"type": "number"},
                "max_throughput_drop_pct": {"type": "number"},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "build_load_test_checklist",
        "description": "Generate a tailored micro-benchmark or service load-testing checklist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_bench_review",
        "description": "Render a Markdown benchmark & load-testing methodology review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "suite_name": {"type": "string"},
                "design": {"type": "object"},
                "samples": {"type": "array", "items": {"type": "number"}},
                "regression": {"type": "object"},
            },
            "required": ["suite_name"],
        },
    },
]


def _percentile(ordered: list[float], pct: float) -> float:
    if not ordered:
        return 0.0
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    frac = rank - lo
    return ordered[lo] + frac * (ordered[hi] - ordered[lo])


def _audit_benchmark_design(args: dict[str, Any]) -> dict[str, Any]:
    warmup = bool(args.get("warmup_discarded", False))
    gen_mode = str(args.get("generator_mode", "closed_loop")).strip().lower()
    if gen_mode not in _VALID_GENERATORS:
        raise ValueError(f"generator_mode must be one of {sorted(_VALID_GENERATORS)}")
    co_fixed = bool(args.get("coordinated_omission_fixed", False))
    real_mix = bool(args.get("realistic_traffic_mix", False))
    isolated = bool(args.get("env_isolated", False))
    repeats = int(args.get("repeat_runs", 1))
    duration = int(args.get("duration_sec", 60))
    for_sla = bool(args.get("for_sla_validation", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if not warmup:
        blockers.append("Warm-up phase must be executed and discarded before collecting metrics.")
    if for_sla and gen_mode == "closed_loop" and not co_fixed:
        blockers.append("Closed-loop generator without coordinated-omission correction underreports tail latency.")
    if not real_mix:
        warnings.append("Use production-like payload sizes, cache hit ratios, and read/write mixes.")
    if not isolated:
        warnings.append("Isolate load generator and target hosts to prevent noisy-neighbor contention.")
    if repeats < 3:
        warnings.append(f"Run at least 3 repetitions (configured: {repeats}) to quantify variance.")
    if duration < 30:
        warnings.append(f"Short run duration ({duration}s) may miss GC pauses or buffer-pool churn.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "generator_mode": gen_mode,
        "repeat_runs": repeats,
        "duration_sec": duration,
        "blockers": blockers,
        "warnings": warnings,
    }


def _analyze_latency_variance(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("samples")
    if not isinstance(raw, list) or len(raw) < 3:
        raise ValueError("samples must contain at least 3 numeric values")
    max_cv = float(args.get("max_cv_pct", 25.0))
    vals = [float(v) for v in raw]
    if any(v < 0 for v in vals):
        raise ValueError("latency samples must be non-negative")

    ordered = sorted(vals)
    n = len(ordered)
    mean = sum(ordered) / n
    var = sum((x - mean) ** 2 for x in ordered) / (n - 1)
    stdev = math.sqrt(var)
    cv_pct = (stdev / mean) * 100.0 if mean > 0 else 0.0

    q1 = _percentile(ordered, 25.0)
    median = _percentile(ordered, 50.0)
    q3 = _percentile(ordered, 75.0)
    iqr = q3 - q1
    p95 = _percentile(ordered, 95.0)
    p99 = _percentile(ordered, 99.0)
    upper_fence = q3 + 1.5 * iqr
    outliers = [x for x in ordered if x > upper_fence or x < (q1 - 1.5 * iqr)]
    outlier_pct = round((len(outliers) / n) * 100.0, 2)

    warnings: list[str] = []
    if cv_pct > max_cv:
        warnings.append(f"High variance: CV={round(cv_pct, 2)}% exceeds threshold ({max_cv}%).")
    if outlier_pct > 10.0:
        warnings.append(f"Outlier rate ({outlier_pct}%) > 10%; inspect GC, CPU throttling, or I/O stalls.")

    status = "CONDITIONAL" if warnings else "READY"
    return {
        "status": status,
        "count": n,
        "mean": round(mean, 3),
        "median": round(median, 3),
        "p95": round(p95, 3),
        "p99": round(p99, 3),
        "stdev": round(stdev, 3),
        "cv_pct": round(cv_pct, 2),
        "iqr": round(iqr, 3),
        "outlier_count": len(outliers),
        "outlier_pct": outlier_pct,
        "warnings": warnings,
    }


def _pct_delta(base: float, cand: float) -> float:
    if base <= 0:
        return 0.0
    return round(((cand - base) / base) * 100.0, 2)


def _evaluate_regression_gate(args: dict[str, Any]) -> dict[str, Any]:
    base = args.get("baseline")
    cand = args.get("candidate")
    if not isinstance(base, dict) or not isinstance(cand, dict):
        raise ValueError("baseline and candidate must be objects")
    max_p95 = float(args.get("max_p95_regress_pct", 10.0))
    max_p99 = float(args.get("max_p99_regress_pct", 15.0))
    max_tp_drop = float(args.get("max_throughput_drop_pct", 5.0))

    deltas: dict[str, float] = {}
    blockers: list[str] = []

    for metric in ("p50_ms", "p95_ms", "p99_ms"):
        if metric in base and metric in cand:
            d = _pct_delta(float(base[metric]), float(cand[metric]))
            deltas[f"{metric}_delta_pct"] = d
            if metric == "p95_ms" and d > max_p95:
                blockers.append(f"p95 latency regressed by +{d}% (limit: +{max_p95}%).")
            if metric == "p99_ms" and d > max_p99:
                blockers.append(f"p99 latency regressed by +{d}% (limit: +{max_p99}%).")

    if "throughput_rps" in base and "throughput_rps" in cand:
        tp_delta = _pct_delta(float(base["throughput_rps"]), float(cand["throughput_rps"]))
        deltas["throughput_rps_delta_pct"] = tp_delta
        if tp_delta < -max_tp_drop:
            blockers.append(f"Throughput dropped by {tp_delta}% (limit: -{max_tp_drop}%).")

    status = "BLOCKED" if blockers else "READY"
    return {
        "status": status,
        "deltas": deltas,
        "blockers": blockers,
    }


def _build_load_test_checklist(args: dict[str, Any]) -> dict[str, Any]:
    kind = str(args.get("kind", "service_load_test")).strip().lower()
    items = [
        {"id": "B1", "item": "Run and discard warm-up phase before measuring."},
        {"id": "B2", "item": "Record median, p95, p99, and CV% across >= 3 runs."},
        {"id": "B3", "item": "Pin CPU/memory resources and eliminate noisy-neighbor load."},
    ]
    if kind == "service_load_test":
        items.append({"id": "B4", "item": "Use open-loop arrival rates or coordinated-omission correction."})
        items.append({"id": "B5", "item": "Match production read/write ratio, payload sizes, and cache cold/hot mix."})
    else:
        items.append({"id": "B4", "item": "Prevent dead-code elimination by consuming return values."})
    return {"kind": kind, "total_items": len(items), "items": items}


def _render_bench_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("suite_name", "")).strip()
    if not name:
        raise ValueError("suite_name is required")

    sections: list[str] = [f"# Performance Benchmark Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("design"), dict):
        r = _audit_benchmark_design(args["design"])
        statuses.append(r["status"])
        sections.extend(["## 1. Methodology Design", f"- Status: **{r['status']}** (mode `{r['generator_mode']}`, runs `{r['repeat_runs']}`)", ""])
    if args.get("samples"):
        r = _analyze_latency_variance({"samples": args["samples"]})
        statuses.append(r["status"])
        sections.extend(["## 2. Latency Variance", f"- Status: **{r['status']}** (median `{r['median']}`, p95 `{r['p95']}`, p99 `{r['p99']}`, CV `{r['cv_pct']}%`)", ""])
    if isinstance(args.get("regression"), dict):
        r = _evaluate_regression_gate(args["regression"])
        statuses.append(r["status"])
        sections.extend(["## 3. Regression Gate", f"- Status: **{r['status']}** (`{r['deltas']}`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "suite_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_benchmark_design": _audit_benchmark_design,
    "analyze_latency_variance": _analyze_latency_variance,
    "evaluate_regression_gate": _evaluate_regression_gate,
    "build_load_test_checklist": _build_load_test_checklist,
    "render_bench_review": _render_bench_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="perf-bench-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
