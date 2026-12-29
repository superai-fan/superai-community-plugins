"""Pure-stdlib descriptive statistics, outlier, correlation, and A/B test calculator."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-stats-summary-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "describe_series",
        "description": "Compute descriptive statistics, quartiles, percentiles, skewness, and kurtosis.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "percentiles": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["values"],
        },
    },
    {
        "name": "detect_outliers",
        "description": "Detect numeric outliers using Tukey IQR fences or Modified Z-score (MAD).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "method": {"type": "string", "enum": ["tukey", "mad"]},
                "threshold": {"type": "number"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "correlate_series",
        "description": "Compute Pearson r, Spearman rho, covariance, and OLS regression line.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "array", "items": {"type": "number"}},
                "y": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "ab_test_welch",
        "description": "Run Welch two-sample t-test or two-proportion conversion z-test.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "control": {"type": "array", "items": {"type": "number"}},
                "treatment": {"type": "array", "items": {"type": "number"}},
                "control_conversions": {"type": "integer"},
                "control_total": {"type": "integer"},
                "treatment_conversions": {"type": "integer"},
                "treatment_total": {"type": "integer"},
                "alpha": {"type": "number"},
            },
        },
    },
    {
        "name": "estimate_sample_size",
        "description": "Estimate A/B sample size per variant for proportion or continuous metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metric_type": {"type": "string", "enum": ["proportion", "continuous"]},
                "baseline_rate": {"type": "number"},
                "mde_relative": {"type": "number"},
                "stdev": {"type": "number"},
                "mde_absolute": {"type": "number"},
                "alpha": {"type": "number"},
                "power": {"type": "number"},
            },
            "required": ["metric_type"],
        },
    },
]


def _validate_numbers(values: Any, name: str = "values", min_len: int = 1) -> list[float]:
    if not isinstance(values, list):
        raise ValueError(f"{name} must be a list of numbers")
    out: list[float] = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{name} contains non-numeric entry: {v!r}")
        fv = float(v)
        if not math.isfinite(fv):
            raise ValueError(f"{name} contains non-finite value: {v!r}")
        out.append(fv)
    if len(out) < min_len:
        raise ValueError(f"{name} requires at least {min_len} numeric values")
    return out


def _percentile(sorted_vals: list[float], p: float) -> float:
    if p < 0 or p > 100:
        raise ValueError(f"Percentile must be in [0, 100], got {p}")
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (p / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Acklam-style rational approximation for standard normal inverse CDF."""
    if not (0.0 < p < 1.0):
        raise ValueError("Probability must be strictly between 0 and 1")
    a = (
        -3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
        1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
        6.680131188771972e01, -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
        -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
        3.754408661907416e00,
    )
    plow = 0.02425
    phigh = 1.0 - plow
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)


def describe_series(values: list[float], percentiles: list[float] | None = None) -> dict[str, Any]:
    """Compute descriptive statistics for a numeric series."""
    nums = _validate_numbers(values, "values", min_len=1)
    svals = sorted(nums)
    n = len(nums)
    mean = statistics.fmean(nums)
    median = statistics.median(nums)
    counts = Counter(nums)
    max_freq = max(counts.values())
    modes = sorted(k for k, v in counts.items() if v == max_freq) if max_freq > 1 else []
    pop_var = statistics.pvariance(nums)
    pop_sd = math.sqrt(pop_var)
    samp_var = statistics.variance(nums) if n >= 2 else 0.0
    samp_sd = math.sqrt(samp_var)
    q1 = _percentile(svals, 25)
    q3 = _percentile(svals, 75)
    iqr = q3 - q1

    if pop_sd > 0 and n >= 3:
        m3 = sum((x - mean) ** 3 for x in nums) / n
        skew = round(m3 / (pop_sd ** 3), 6)
    else:
        skew = 0.0
    if pop_sd > 0 and n >= 4:
        m4 = sum((x - mean) ** 4 for x in nums) / n
        kurt = round(m4 / (pop_sd ** 4) - 3.0, 6)
    else:
        kurt = 0.0

    pct_list = percentiles if percentiles is not None else [5, 25, 50, 75, 90, 95, 99]
    pct_out = {f"p{int(p) if float(p).is_integer() else p}": round(_percentile(svals, float(p)), 6) for p in pct_list}

    return {
        "count": n,
        "sum": round(sum(nums), 6),
        "min": round(svals[0], 6),
        "max": round(svals[-1], 6),
        "range": round(svals[-1] - svals[0], 6),
        "mean": round(mean, 6),
        "median": round(median, 6),
        "modes": modes,
        "variance_sample": round(samp_var, 6),
        "stdev_sample": round(samp_sd, 6),
        "variance_population": round(pop_var, 6),
        "stdev_population": round(pop_sd, 6),
        "q1": round(q1, 6),
        "q3": round(q3, 6),
        "iqr": round(iqr, 6),
        "skewness": skew,
        "excess_kurtosis": kurt,
        "percentiles": pct_out,
    }


def detect_outliers(values: list[float], method: str = "tukey", threshold: float | None = None) -> dict[str, Any]:
    """Detect outliers using Tukey IQR fences or Modified Z-score (MAD)."""
    nums = _validate_numbers(values, "values", min_len=3)
    if method == "tukey":
        k = float(threshold if threshold is not None else 1.5)
        if k <= 0:
            raise ValueError("threshold (k) must be > 0")
        svals = sorted(nums)
        q1 = _percentile(svals, 25)
        q3 = _percentile(svals, 75)
        iqr = q3 - q1
        lo = q1 - k * iqr
        hi = q3 + k * iqr
        outliers = [{"index": i, "value": v, "side": "low" if v < lo else "high"} for i, v in enumerate(nums) if v < lo or v > hi]
        return {
            "method": "tukey",
            "threshold": k,
            "lower_fence": round(lo, 6),
            "upper_fence": round(hi, 6),
            "outlier_count": len(outliers),
            "outlier_ratio": round(len(outliers) / len(nums), 4),
            "outliers": outliers,
            "inliers": [v for v in nums if lo <= v <= hi],
        }
    if method == "mad":
        z_limit = float(threshold if threshold is not None else 3.5)
        if z_limit <= 0:
            raise ValueError("threshold must be > 0")
        med = statistics.median(nums)
        abs_devs = [abs(x - med) for x in nums]
        mad = statistics.median(abs_devs)
        if mad == 0:
            return {
                "method": "mad",
                "threshold": z_limit,
                "median": round(med, 6),
                "mad": 0.0,
                "outlier_count": 0,
                "outlier_ratio": 0.0,
                "outliers": [],
                "inliers": list(nums),
            }
        outliers = []
        inliers = []
        for i, v in enumerate(nums):
            mz = 0.6745 * (v - med) / mad
            if abs(mz) > z_limit:
                outliers.append({"index": i, "value": v, "modified_z": round(mz, 4)})
            else:
                inliers.append(v)
        return {
            "method": "mad",
            "threshold": z_limit,
            "median": round(med, 6),
            "mad": round(mad, 6),
            "outlier_count": len(outliers),
            "outlier_ratio": round(len(outliers) / len(nums), 4),
            "outliers": outliers,
            "inliers": inliers,
        }
    raise ValueError("method must be 'tukey' or 'mad'")


def _rank_average_ties(vals: list[float]) -> list[float]:
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    return ranks


def _pearson(x: list[float], y: list[float]) -> float:
    mx = statistics.fmean(x)
    my = statistics.fmean(y)
    num = sum((a - mx) * (b - my) for a, b in zip(x, y))
    dx = math.sqrt(sum((a - mx) ** 2 for a in x))
    dy = math.sqrt(sum((b - my) ** 2 for b in y))
    if dx == 0 or dy == 0:
        return 0.0
    return num / (dx * dy)


def correlate_series(x: list[float], y: list[float]) -> dict[str, Any]:
    """Compute Pearson r, Spearman rho, covariance, and OLS linear fit."""
    xs = _validate_numbers(x, "x", min_len=2)
    ys = _validate_numbers(y, "y", min_len=2)
    if len(xs) != len(ys):
        raise ValueError("x and y must have the same length")
    mx = statistics.fmean(xs)
    my = statistics.fmean(ys)
    cov = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / (len(xs) - 1)
    r = _pearson(xs, ys)
    rho = _pearson(_rank_average_ties(xs), _rank_average_ties(ys))
    var_x = sum((a - mx) ** 2 for a in xs)
    slope = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / var_x if var_x > 0 else 0.0
    intercept = my - slope * mx
    return {
        "count": len(xs),
        "covariance_sample": round(cov, 6),
        "pearson_r": round(r, 6),
        "spearman_rho": round(rho, 6),
        "r_squared": round(r * r, 6),
        "ols_slope": round(slope, 6),
        "ols_intercept": round(intercept, 6),
    }


def ab_test_welch(
    control: list[float] | None = None,
    treatment: list[float] | None = None,
    control_conversions: int | None = None,
    control_total: int | None = None,
    treatment_conversions: int | None = None,
    treatment_total: int | None = None,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Run Welch two-sample t-test (continuous) or two-proportion z-test (conversions)."""
    if not (0.0001 < alpha < 0.5):
        raise ValueError("alpha must be between 0.0001 and 0.5")
    z_crit = _norm_ppf(1.0 - alpha / 2.0)

    if control_conversions is not None and control_total is not None and treatment_conversions is not None and treatment_total is not None:
        if control_total <= 0 or treatment_total <= 0:
            raise ValueError("Total sample counts must be > 0")
        if not (0 <= control_conversions <= control_total) or not (0 <= treatment_conversions <= treatment_total):
            raise ValueError("Conversions must be within [0, total]")
        p1 = control_conversions / control_total
        p2 = treatment_conversions / treatment_total
        diff = p2 - p1
        pooled = (control_conversions + treatment_conversions) / (control_total + treatment_total)
        se_pool = math.sqrt(pooled * (1.0 - pooled) * (1.0 / control_total + 1.0 / treatment_total))
        z_stat = diff / se_pool if se_pool > 0 else 0.0
        p_val = 2.0 * (1.0 - _norm_cdf(abs(z_stat)))
        se_unpool = math.sqrt(p1 * (1.0 - p1) / control_total + p2 * (1.0 - p2) / treatment_total)
        ci = [round(diff - z_crit * se_unpool, 6), round(diff + z_crit * se_unpool, 6)]
        rel_lift = (diff / p1) if p1 > 0 else None
        return {
            "test": "two_proportion_z",
            "alpha": alpha,
            "control_rate": round(p1, 6),
            "treatment_rate": round(p2, 6),
            "absolute_lift": round(diff, 6),
            "relative_lift": round(rel_lift, 4) if rel_lift is not None else None,
            "z_stat": round(z_stat, 6),
            "p_value_approx": round(p_val, 6),
            "ci_diff": ci,
            "significant": p_val < alpha,
        }

    c_vals = _validate_numbers(control, "control", min_len=2)
    t_vals = _validate_numbers(treatment, "treatment", min_len=2)
    n1, n2 = len(c_vals), len(t_vals)
    m1, m2 = statistics.fmean(c_vals), statistics.fmean(t_vals)
    v1, v2 = statistics.variance(c_vals), statistics.variance(t_vals)
    diff = m2 - m1
    se = math.sqrt(v1 / n1 + v2 / n2)
    t_stat = diff / se if se > 0 else 0.0
    denom_df = (v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1)
    df = ((v1 / n1 + v2 / n2) ** 2 / denom_df) if denom_df > 0 else float(n1 + n2 - 2)
    # Normal-tail approximation refined with small-df adjustment factor
    eff_z = abs(t_stat) * (1.0 - 1.0 / (4.0 * max(df, 1.0))) if df < 30 else abs(t_stat)
    p_val = 2.0 * (1.0 - _norm_cdf(eff_z))
    pooled_sd = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2))
    cohen_d = diff / pooled_sd if pooled_sd > 0 else 0.0
    ci = [round(diff - z_crit * se, 6), round(diff + z_crit * se, 6)]
    return {
        "test": "welch_t",
        "alpha": alpha,
        "control_mean": round(m1, 6),
        "treatment_mean": round(m2, 6),
        "difference": round(diff, 6),
        "t_stat": round(t_stat, 6),
        "degrees_of_freedom": round(df, 2),
        "p_value_approx": round(p_val, 6),
        "cohens_d": round(cohen_d, 4),
        "ci_diff": ci,
        "significant": p_val < alpha,
    }


def estimate_sample_size(
    metric_type: str,
    baseline_rate: float | None = None,
    mde_relative: float | None = None,
    stdev: float | None = None,
    mde_absolute: float | None = None,
    alpha: float = 0.05,
    power: float = 0.8,
) -> dict[str, Any]:
    """Estimate required per-variant sample size for two-sided A/B tests."""
    if not (0.0001 < alpha < 0.5):
        raise ValueError("alpha must be between 0.0001 and 0.5")
    if not (0.5 < power < 0.999):
        raise ValueError("power must be between 0.5 and 0.999")
    z_alpha = _norm_ppf(1.0 - alpha / 2.0)
    z_beta = _norm_ppf(power)

    if metric_type == "proportion":
        if baseline_rate is None or mde_relative is None:
            raise ValueError("proportion metric requires baseline_rate and mde_relative")
        p1 = float(baseline_rate)
        rel = float(mde_relative)
        if not (0.0 < p1 < 1.0) or rel <= 0:
            raise ValueError("baseline_rate must be in (0, 1) and mde_relative > 0")
        p2 = min(0.9999, p1 * (1.0 + rel))
        delta = p2 - p1
        var_term = p1 * (1.0 - p1) + p2 * (1.0 - p2)
        n_per = math.ceil(((z_alpha + z_beta) ** 2 * var_term) / (delta ** 2))
        return {
            "metric_type": "proportion",
            "baseline_rate": p1,
            "target_rate": round(p2, 6),
            "absolute_mde": round(delta, 6),
            "alpha": alpha,
            "power": power,
            "sample_size_per_variant": n_per,
            "total_sample_size": n_per * 2,
        }
    if metric_type == "continuous":
        if stdev is None or mde_absolute is None:
            raise ValueError("continuous metric requires stdev and mde_absolute")
        sd = float(stdev)
        delta = float(mde_absolute)
        if sd <= 0 or delta <= 0:
            raise ValueError("stdev and mde_absolute must be > 0")
        n_per = math.ceil(2.0 * ((z_alpha + z_beta) * sd / delta) ** 2)
        return {
            "metric_type": "continuous",
            "stdev": sd,
            "mde_absolute": delta,
            "alpha": alpha,
            "power": power,
            "sample_size_per_variant": n_per,
            "total_sample_size": n_per * 2,
        }
    raise ValueError("metric_type must be 'proportion' or 'continuous'")


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "describe_series":
            res = describe_series(values=args["values"], percentiles=args.get("percentiles"))
        elif tool_name == "detect_outliers":
            res = detect_outliers(
                values=args["values"],
                method=str(args.get("method", "tukey")),
                threshold=args.get("threshold"),
            )
        elif tool_name == "correlate_series":
            res = correlate_series(x=args["x"], y=args["y"])
        elif tool_name == "ab_test_welch":
            res = ab_test_welch(
                control=args.get("control"),
                treatment=args.get("treatment"),
                control_conversions=args.get("control_conversions"),
                control_total=args.get("control_total"),
                treatment_conversions=args.get("treatment_conversions"),
                treatment_total=args.get("treatment_total"),
                alpha=float(args.get("alpha", 0.05)),
            )
        elif tool_name == "estimate_sample_size":
            res = estimate_sample_size(
                metric_type=str(args["metric_type"]),
                baseline_rate=args.get("baseline_rate"),
                mde_relative=args.get("mde_relative"),
                stdev=args.get("stdev"),
                mde_absolute=args.get("mde_absolute"),
                alpha=float(args.get("alpha", 0.05)),
                power=float(args.get("power", 0.8)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Descriptive stats & A/B test calculator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
