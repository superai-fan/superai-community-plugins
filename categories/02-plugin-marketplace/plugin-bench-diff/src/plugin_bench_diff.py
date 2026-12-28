"""Compare two plugin latency/memory benchmark snapshots across releases.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-bench-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "welch_t_compare",
        "description": "Compute Welch's t-test, degrees of freedom, approximate p-value, and Cohen's d.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline", "candidate"],
            "properties": {
                "baseline": {"type": "array"},
                "candidate": {"type": "array"},
                "alpha": {"type": "number"},
            },
        },
    },
    {
        "name": "compare_percentiles",
        "description": "Compare p50, p90, p95, p99, mean, and stdev deltas across two benchmark runs.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline", "candidate"],
            "properties": {
                "baseline": {"type": "array"},
                "candidate": {"type": "array"},
            },
        },
    },
    {
        "name": "evaluate_regression_gate",
        "description": "Evaluate a suite of named benchmarks against regression % and significance thresholds.",
        "inputSchema": {
            "type": "object",
            "required": ["benchmarks"],
            "properties": {
                "benchmarks": {"type": "array"},
                "max_regression_pct": {"type": "number"},
                "alpha": {"type": "number"},
                "higher_is_better": {"type": "boolean"},
            },
        },
    },
    {
        "name": "detect_outlier_samples",
        "description": "Detect Tukey IQR outliers and high coefficient-of-variation noise in benchmark samples.",
        "inputSchema": {
            "type": "object",
            "required": ["samples"],
            "properties": {
                "samples": {"type": "array"},
                "iqr_factor": {"type": "number"},
                "max_cv_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "render_bench_diff_report",
        "description": "Render a Markdown release benchmark diff table and regression-gate verdict.",
        "inputSchema": {
            "type": "object",
            "required": ["benchmarks"],
            "properties": {
                "benchmarks": {"type": "array"},
                "max_regression_pct": {"type": "number"},
                "alpha": {"type": "number"},
                "title": {"type": "string"},
            },
        },
    },
]


def _clean_samples(raw: Any, label: str, min_len: int = 2) -> list[float]:
    if not isinstance(raw, list):
        raise ValueError(f"'{label}' must be a list of numbers.")
    vals: list[float] = []
    for item in raw:
        num = float(item)
        if not math.isfinite(num):
            raise ValueError(f"Non-finite value in '{label}'.")
        vals.append(num)
    if len(vals) < min_len:
        raise ValueError(f"'{label}' requires at least {min_len} samples.")
    return vals


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return sorted_vals[lo]
    frac = rank - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def _welch_stats(base: list[float], cand: list[float], alpha: float = 0.05) -> dict[str, Any]:
    n1, n2 = len(base), len(cand)
    m1, m2 = statistics.fmean(base), statistics.fmean(cand)
    v1 = statistics.variance(base)
    v2 = statistics.variance(cand)
    se_sq = (v1 / n1) + (v2 / n2)
    diff = m2 - m1
    pct_change = (100.0 * diff / m1) if abs(m1) > 1e-12 else 0.0

    if se_sq <= 1e-18:
        t_stat = 0.0 if abs(diff) <= 1e-12 else (999.0 if diff > 0 else -999.0)
        df = float(n1 + n2 - 2)
        p_val = 1.0 if abs(diff) <= 1e-12 else 0.0
    else:
        se = math.sqrt(se_sq)
        t_stat = diff / se
        denom = ((v1 / n1) ** 2) / max(1, n1 - 1) + ((v2 / n2) ** 2) / max(1, n2 - 1)
        df = (se_sq ** 2) / denom if denom > 0 else float(n1 + n2 - 2)
        # Normal-tail approximation with mild finite-df adjustment
        z_eff = abs(t_stat) * math.sqrt(df / (df + 2.0)) if df > 0 else abs(t_stat)
        p_val = math.erfc(z_eff / math.sqrt(2.0))

    pooled_var = (((n1 - 1) * v1) + ((n2 - 1) * v2)) / max(1, n1 + n2 - 2)
    cohens_d = (diff / math.sqrt(pooled_var)) if pooled_var > 1e-18 else 0.0
    return {
        "baseline_mean": round(m1, 4),
        "candidate_mean": round(m2, 4),
        "baseline_stdev": round(math.sqrt(v1), 4),
        "candidate_stdev": round(math.sqrt(v2), 4),
        "delta": round(diff, 4),
        "pct_change": round(pct_change, 2),
        "t_stat": round(t_stat, 4),
        "degrees_of_freedom": round(df, 2),
        "p_value_approx": round(p_val, 6),
        "cohens_d": round(cohens_d, 4),
        "alpha": alpha,
        "significant": p_val < alpha,
    }


def _tool_welch_t_compare(args: dict[str, Any]) -> dict[str, Any]:
    base = _clean_samples(args.get("baseline"), "baseline", min_len=2)
    cand = _clean_samples(args.get("candidate"), "candidate", min_len=2)
    alpha = float(args.get("alpha", 0.05))
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must be strictly between 0 and 1.")
    return _welch_stats(base, cand, alpha=alpha)


def _tool_compare_percentiles(args: dict[str, Any]) -> dict[str, Any]:
    base = sorted(_clean_samples(args.get("baseline"), "baseline", min_len=1))
    cand = sorted(_clean_samples(args.get("candidate"), "candidate", min_len=1))
    metrics: dict[str, Any] = {}
    for pct in (50, 90, 95, 99):
        b_val = _percentile(base, pct)
        c_val = _percentile(cand, pct)
        delta_pct = (100.0 * (c_val - b_val) / b_val) if abs(b_val) > 1e-12 else 0.0
        metrics[f"p{pct}"] = {
            "baseline": round(b_val, 4),
            "candidate": round(c_val, 4),
            "delta": round(c_val - b_val, 4),
            "delta_pct": round(delta_pct, 2),
        }
    b_mean = statistics.fmean(base)
    c_mean = statistics.fmean(cand)
    mean_pct = (100.0 * (c_mean - b_mean) / b_mean) if abs(b_mean) > 1e-12 else 0.0
    metrics["mean"] = {
        "baseline": round(b_mean, 4),
        "candidate": round(c_mean, 4),
        "delta": round(c_mean - b_mean, 4),
        "delta_pct": round(mean_pct, 2),
    }
    return {"percentiles": metrics, "baseline_n": len(base), "candidate_n": len(cand)}


def _tool_evaluate_regression_gate(args: dict[str, Any]) -> dict[str, Any]:
    benches = args.get("benchmarks")
    if not isinstance(benches, list):
        raise ValueError("'benchmarks' must be a list.")
    max_reg = float(args.get("max_regression_pct", 5.0))
    alpha = float(args.get("alpha", 0.05))
    default_higher = bool(args.get("higher_is_better", False))

    results: list[dict[str, Any]] = []
    for idx, bench in enumerate(benches):
        if not isinstance(bench, dict):
            raise ValueError(f"Benchmark #{idx} must be an object.")
        name = str(bench.get("name") or f"bench-{idx + 1}").strip()
        base = _clean_samples(bench.get("baseline"), f"{name}.baseline", min_len=2)
        cand = _clean_samples(bench.get("candidate"), f"{name}.candidate", min_len=2)
        higher = bool(bench.get("higher_is_better", default_higher))
        stat = _welch_stats(base, cand, alpha=alpha)
        reg_pct = -stat["pct_change"] if higher else stat["pct_change"]
        if stat["significant"] and reg_pct > max_reg:
            verdict = "fail"
        elif stat["significant"] and reg_pct > 0:
            verdict = "warn"
        elif stat["significant"] and reg_pct < -max_reg:
            verdict = "improved"
        else:
            verdict = "pass"
        results.append(
            {
                "name": name,
                "verdict": verdict,
                "baseline_mean": stat["baseline_mean"],
                "candidate_mean": stat["candidate_mean"],
                "pct_change": stat["pct_change"],
                "regression_pct": round(reg_pct, 2),
                "p_value_approx": stat["p_value_approx"],
                "significant": stat["significant"],
            }
        )

    fails = sum(1 for r in results if r["verdict"] == "fail")
    warns = sum(1 for r in results if r["verdict"] == "warn")
    improved = sum(1 for r in results if r["verdict"] == "improved")
    gate_passed = fails == 0
    return {
        "gate_passed": gate_passed,
        "max_regression_pct": max_reg,
        "alpha": alpha,
        "results": results,
        "summary": {
            "total": len(results),
            "fail": fails,
            "warn": warns,
            "improved": improved,
            "pass": len(results) - fails - warns - improved,
        },
    }


def _tool_detect_outlier_samples(args: dict[str, Any]) -> dict[str, Any]:
    samples = _clean_samples(args.get("samples"), "samples", min_len=4)
    iqr_factor = float(args.get("iqr_factor", 1.5))
    max_cv = float(args.get("max_cv_pct", 15.0))
    ordered = sorted(samples)
    q1 = _percentile(ordered, 25)
    q3 = _percentile(ordered, 75)
    iqr = q3 - q1
    lo = q1 - iqr_factor * iqr
    hi = q3 + iqr_factor * iqr
    outliers = [x for x in samples if x < lo or x > hi]
    mean = statistics.fmean(samples)
    stdev = statistics.stdev(samples)
    cv_pct = (100.0 * stdev / abs(mean)) if abs(mean) > 1e-12 else 0.0
    return {
        "sample_count": len(samples),
        "q1": round(q1, 4),
        "q3": round(q3, 4),
        "iqr": round(iqr, 4),
        "lower_fence": round(lo, 4),
        "upper_fence": round(hi, 4),
        "outliers": [round(x, 4) for x in outliers],
        "outlier_count": len(outliers),
        "cv_pct": round(cv_pct, 2),
        "noisy": cv_pct > max_cv,
    }


def _tool_render_bench_diff_report(args: dict[str, Any]) -> dict[str, Any]:
    gate = _tool_evaluate_regression_gate(args)
    title = str(args.get("title") or "Plugin Benchmark Diff Report").strip()
    sm = gate["summary"]
    lines = [
        f"# {title}",
        "",
        f"- Gate verdict: **{'PASS' if gate['gate_passed'] else 'FAIL'}** "
        f"(fail: `{sm['fail']}`, warn: `{sm['warn']}`, improved: `{sm['improved']}`, pass: `{sm['pass']}`)",
        f"- Threshold: `{gate['max_regression_pct']}%` at alpha `{gate['alpha']}`",
        "",
        "| Benchmark | Baseline Mean | Candidate Mean | Delta % | p-value | Verdict |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in gate["results"]:
        lines.append(
            f"| `{r['name']}` | {r['baseline_mean']} | {r['candidate_mean']} | "
            f"{r['pct_change']:+.2f}% | {r['p_value_approx']:.4f} | `{r['verdict']}` |"
        )
    return {"markdown": "\n".join(lines) + "\n", "gate_passed": gate["gate_passed"], "summary": sm}


_DISPATCH = {
    "welch_t_compare": _tool_welch_t_compare,
    "compare_percentiles": _tool_compare_percentiles,
    "evaluate_regression_gate": _tool_evaluate_regression_gate,
    "detect_outlier_samples": _tool_detect_outlier_samples,
    "render_bench_diff_report": _tool_render_bench_diff_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-bench-diff")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
