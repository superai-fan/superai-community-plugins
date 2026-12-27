"""Pure-stdlib visualization data-integrity and chart-misuse auditor."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-chart-data-sanity"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_chart_spec",
        "description": "Audit a chart spec for pie sums, truncated bar baselines, dual-axis distortion, missing units, uneven bins, and outlier masking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chart_type": {"type": "string"},
                "values": {"type": "array", "items": {"type": "number"}},
                "labels": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "y_min": {"type": "number"},
                "y_max": {"type": "number"},
                "units": {"type": "string"},
                "title": {"type": "string"},
                "dual_axis": {"type": "boolean"},
                "expects_percent": {"type": "boolean"},
                "bin_edges": {"type": "array", "items": {"type": "number"}},
                "is_3d": {"type": "boolean"},
            },
            "required": ["chart_type"],
        },
    },
    {
        "name": "check_pie_integrity",
        "description": "Validate pie/donut chart values for negatives, sum-to-100%, zero total, and slice clutter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "labels": {"type": "array", "items": {"type": "string"}},
                "expects_percent": {"type": "boolean"},
                "max_slices": {"type": "integer"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "check_bar_baseline",
        "description": "Detect truncated bar chart baselines and calculate visual distortion factor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "y_min": {"type": "number"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "detect_outliers",
        "description": "Detect extreme outliers using IQR and modified Z-score with masking warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["values"],
        },
    },
    {
        "name": "recommend_chart_type",
        "description": "Recommend appropriate accessible chart types from a structured data profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "intent": {"type": "string", "enum": ["comparison", "trend", "part_to_whole", "distribution", "correlation", "ranking"]},
                "categories": {"type": "integer"},
                "series_count": {"type": "integer"},
                "has_negative": {"type": "boolean"},
                "has_outliers": {"type": "boolean"},
            },
            "required": ["intent"],
        },
    },
]


def _to_floats(values: list[Any], name: str = "values") -> list[float]:
    if not isinstance(values, list) or not values:
        raise ValueError(f"{name} must be a non-empty list")
    out: list[float] = []
    for idx, v in enumerate(values):
        if isinstance(v, bool):
            raise ValueError(f"{name}[{idx}] must be numeric")
        num = float(v)
        if not math.isfinite(num):
            raise ValueError(f"{name}[{idx}] must be finite")
        out.append(num)
    return out


def _quantile(sorted_vals: list[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def check_pie_integrity(
    values: list[float],
    labels: list[str] | None = None,
    expects_percent: bool = True,
    max_slices: int = 7,
) -> dict[str, Any]:
    """Check pie/donut chart values for common semantic and perceptual flaws."""
    nums = _to_floats(values, "values")
    issues: list[dict[str, Any]] = []
    if any(v < 0 for v in nums):
        issues.append({"severity": "high", "code": "negative_pie_value", "message": "Pie/donut charts cannot represent negative values; use a diverging bar chart."})
    total = sum(nums)
    if math.isclose(total, 0.0, abs_tol=1e-9):
        issues.append({"severity": "high", "code": "zero_total", "message": "Sum of pie slices is zero; chart cannot be rendered meaningfully."})
    elif expects_percent and abs(total - 100.0) > 1.5:
        issues.append({
            "severity": "high",
            "code": "percent_sum_mismatch",
            "message": f"Percentage slices sum to {total:.2f}% instead of 100%.",
            "actual_sum": round(total, 4),
        })
    if len(nums) > max_slices:
        issues.append({
            "severity": "medium",
            "code": "too_many_slices",
            "message": f"{len(nums)} slices exceed recommended maximum ({max_slices}); group tail into 'Other' or use horizontal bar chart.",
        })
    if total > 0:
        shares = [v / total for v in nums if v > 0]
        tiny = sum(1 for s in shares if s < 0.02)
        if tiny >= 2:
            issues.append({"severity": "low", "code": "tiny_unreadable_slices", "message": f"{tiny} slices are smaller than 2% and hard to read as angles."})
        if len(shares) >= 3 and (max(shares) - min(shares)) < 0.04:
            issues.append({"severity": "low", "code": "near_equal_slices", "message": "Slice sizes are nearly identical; bar chart makes subtle differences clearer."})
    return {
        "valid": not any(i["severity"] == "high" for i in issues),
        "slice_count": len(nums),
        "total": round(total, 4),
        "issues": issues,
    }


def check_bar_baseline(values: list[float], y_min: float | None = None) -> dict[str, Any]:
    """Detect truncated bar-chart baselines and compute visual distortion factor."""
    nums = _to_floats(values, "values")
    issues: list[dict[str, Any]] = []
    min_v, max_v = min(nums), max(nums)
    base = 0.0 if y_min is None else float(y_min)
    distortion = 1.0
    truncated = False

    if min_v >= 0 and base > 0:
        truncated = True
        if max_v > base and min_v > base:
            true_ratio = max_v / max(min_v, 1e-9)
            vis_ratio = (max_v - base) / max(min_v - base, 1e-9)
            distortion = round(vis_ratio / max(true_ratio, 1e-9), 2)
        issues.append({
            "severity": "high",
            "code": "truncated_bar_baseline",
            "message": f"Bar baseline starts at {base:g} instead of 0, distorting bar-length comparisons (~{distortion:.2f}x).",
            "distortion_factor": distortion,
        })
    elif max_v <= 0 and base < 0:
        truncated = True
        issues.append({
            "severity": "high",
            "code": "truncated_negative_baseline",
            "message": f"Negative bar chart baseline starts at {base:g} instead of 0.",
        })
    return {
        "truncated": truncated,
        "y_min": base,
        "data_min": min_v,
        "data_max": max_v,
        "distortion_factor": distortion,
        "issues": issues,
    }


def detect_outliers(values: list[float], labels: list[str] | None = None) -> dict[str, Any]:
    """Detect outliers via IQR and modified Z-score and flag masking risk."""
    nums = _to_floats(values, "values")
    svals = sorted(nums)
    q1 = _quantile(svals, 0.25)
    med = _quantile(svals, 0.50)
    q3 = _quantile(svals, 0.75)
    iqr = q3 - q1
    lo_fence = q1 - 1.5 * iqr
    hi_fence = q3 + 1.5 * iqr
    abs_devs = [abs(v - med) for v in nums]
    mad = statistics.median(abs_devs)

    outliers: list[dict[str, Any]] = []
    for idx, v in enumerate(nums):
        mod_z = (0.6745 * (v - med) / mad) if mad > 1e-12 else 0.0
        iqr_flag = (iqr > 0) and (v < lo_fence or v > hi_fence)
        z_flag = abs(mod_z) > 3.5
        if iqr_flag or z_flag:
            outliers.append({
                "index": idx,
                "label": labels[idx] if labels and idx < len(labels) else f"#{idx}",
                "value": v,
                "modified_z": round(mod_z, 3),
                "methods": [m for m, ok in (("iqr", iqr_flag), ("mod_z", z_flag)) if ok],
            })

    # Masking warning if extreme value dwarfs median/majority range.
    pos_vals = [abs(v) for v in nums if abs(v) > 0]
    med_abs = abs(med) if abs(med) > 1e-9 else (min(pos_vals) if pos_vals else 1.0)
    span_ratio = (max(abs(v) for v in nums) / med_abs) if nums else 1.0
    masking = bool(outliers) and span_ratio >= 10.0
    return {
        "count": len(nums),
        "q1": round(q1, 4),
        "median": round(med, 4),
        "q3": round(q3, 4),
        "iqr": round(iqr, 4),
        "lower_fence": round(lo_fence, 4),
        "upper_fence": round(hi_fence, 4),
        "outlier_count": len(outliers),
        "outliers": outliers,
        "masking_risk": masking,
        "span_to_median_ratio": round(span_ratio, 2),
        "recommendation": "Use a log scale, broken-axis callout, or separate inset plot." if masking else "Linear scale is acceptable.",
    }


def recommend_chart_type(
    intent: str,
    categories: int = 5,
    series_count: int = 1,
    has_negative: bool = False,
    has_outliers: bool = False,
) -> dict[str, Any]:
    """Recommend accessible chart types based on analytical intent and data traits."""
    intent_key = intent.strip().lower()
    if intent_key == "comparison":
        primary = "horizontal_bar" if categories > 6 else ("grouped_bar" if series_count > 1 else "bar")
        avoid = ["pie", "3d_bar"]
        note = "Use a zero baseline for bar charts; switch to dot plot if baseline cannot start at zero."
    elif intent_key == "trend":
        primary = "line"
        avoid = ["pie", "bar" if categories > 24 else "donut"]
        note = "Keep series <= 4 for legibility; highlight key change points directly."
    elif intent_key == "part_to_whole":
        if has_negative:
            primary = "diverging_bar"
            avoid = ["pie", "donut"]
            note = "Negative parts cannot be encoded as slices."
        elif categories <= 5:
            primary = "donut"
            avoid = ["3d_pie"]
            note = "Ensure slices sum to 100% and label percentages directly."
        else:
            primary = "horizontal_bar"
            avoid = ["pie", "donut"]
            note = "Too many parts for accurate angle comparison."
    elif intent_key == "distribution":
        primary = "box_plot" if has_outliers else "histogram"
        avoid = ["pie", "line"]
        note = "Use equal-width bins for histograms and consider log scale when skewed."
    elif intent_key == "correlation":
        primary = "scatter"
        avoid = ["dual_axis_line", "bar"]
        note = "Avoid dual-axis overlays that can imply spurious correlation."
    elif intent_key == "ranking":
        primary = "lollipop" if has_outliers else "horizontal_bar"
        avoid = ["pie", "radar"]
        note = "Sort descending so top and bottom ranks scan immediately."
    else:
        raise ValueError(f"Unsupported intent: {intent!r}")

    return {
        "intent": intent_key,
        "recommended": primary,
        "avoid": avoid,
        "guidance": note,
    }


def audit_chart_spec(
    chart_type: str,
    values: list[float] | None = None,
    labels: list[str] | None = None,
    series: list[dict[str, Any]] | None = None,
    y_min: float | None = None,
    y_max: float | None = None,
    units: str = "",
    title: str = "",
    dual_axis: bool = False,
    expects_percent: bool = True,
    bin_edges: list[float] | None = None,
    is_3d: bool = False,
) -> dict[str, Any]:
    """Run a comprehensive data-integrity and visual-misuse audit."""
    ctype = chart_type.strip().lower()
    issues: list[dict[str, Any]] = []
    recs: list[str] = []

    flat_vals: list[float] = []
    if values:
        flat_vals.extend(_to_floats(values, "values"))
    if series:
        for idx, ser in enumerate(series):
            if isinstance(ser, dict) and ser.get("values"):
                flat_vals.extend(_to_floats(ser["values"], f"series[{idx}].values"))

    if is_3d:
        issues.append({"severity": "high", "code": "perspective_3d_distortion", "message": "3D chart perspective distorts perceived lengths, areas, and angles; use flat 2D encoding."})
    if dual_axis:
        issues.append({"severity": "medium", "code": "dual_axis_distortion", "message": "Dual Y-axes can create misleading apparent correlations; prefer small multiples or indexed % change."})
    if not units or not units.strip():
        issues.append({"severity": "low", "code": "missing_units", "message": "Axis/value units are missing; annotate units explicitly."})
    if not title or not title.strip():
        issues.append({"severity": "low", "code": "missing_title", "message": "Chart title is missing; add a concise takeaway title."})

    if ctype in ("pie", "donut") and values:
        pie_res = check_pie_integrity(values, labels=labels, expects_percent=expects_percent)
        issues.extend(pie_res["issues"])
    if ctype in ("bar", "horizontal_bar", "column", "grouped_bar") and flat_vals:
        bar_res = check_bar_baseline(flat_vals, y_min=y_min)
        issues.extend(bar_res["issues"])

    if bin_edges:
        edges = _to_floats(bin_edges, "bin_edges")
        if len(edges) >= 3:
            widths = [round(edges[i + 1] - edges[i], 6) for i in range(len(edges) - 1)]
            if any(w <= 0 for w in widths):
                issues.append({"severity": "high", "code": "non_monotonic_bins", "message": "Histogram bin_edges must be strictly increasing."})
            elif (max(widths) / min(widths)) > 1.05:
                issues.append({
                    "severity": "medium",
                    "code": "unequal_bin_widths",
                    "message": f"Histogram bin widths vary from {min(widths):g} to {max(widths):g}; plot density instead of raw count.",
                })

    if len(flat_vals) >= 4:
        out_res = detect_outliers(flat_vals, labels=labels if values else None)
        if out_res["masking_risk"]:
            issues.append({
                "severity": "medium",
                "code": "outlier_masking",
                "message": f"Extreme outlier skews scale ({out_res['span_to_median_ratio']}x median) and compresses typical values.",
            })
            recs.append(out_res["recommendation"])

    if y_min is not None and y_max is not None and y_max <= y_min:
        issues.append({"severity": "high", "code": "invalid_axis_range", "message": "y_max must be strictly greater than y_min."})

    if any(i["code"] == "truncated_bar_baseline" for i in issues):
        recs.append("Reset bar chart baseline to 0 or switch to a dot/slope plot.")
    if any(i["code"] == "percent_sum_mismatch" for i in issues):
        recs.append("Normalize values to sum to 100% or switch to a bar chart with absolute counts.")

    penalty = sum(25 if i["severity"] == "high" else 12 if i["severity"] == "medium" else 4 for i in issues)
    score = max(0, 100 - penalty)
    verdict = "block" if any(i["severity"] == "high" for i in issues) else ("warn" if issues else "pass")
    return {
        "chart_type": ctype,
        "integrity_score": score,
        "verdict": verdict,
        "issue_count": len(issues),
        "issues": issues,
        "recommendations": recs,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_chart_spec":
            res = audit_chart_spec(
                str(payload["chart_type"]),
                values=payload.get("values"),
                labels=payload.get("labels"),
                series=payload.get("series"),
                y_min=payload.get("y_min"),
                y_max=payload.get("y_max"),
                units=str(payload.get("units", "")),
                title=str(payload.get("title", "")),
                dual_axis=bool(payload.get("dual_axis", False)),
                expects_percent=bool(payload.get("expects_percent", True)),
                bin_edges=payload.get("bin_edges"),
                is_3d=bool(payload.get("is_3d", False)),
            )
        elif name == "check_pie_integrity":
            res = check_pie_integrity(
                payload["values"],
                labels=payload.get("labels"),
                expects_percent=bool(payload.get("expects_percent", True)),
                max_slices=int(payload.get("max_slices", 7)),
            )
        elif name == "check_bar_baseline":
            res = check_bar_baseline(payload["values"], y_min=payload.get("y_min"))
        elif name == "detect_outliers":
            res = detect_outliers(payload["values"], labels=payload.get("labels"))
        elif name == "recommend_chart_type":
            res = recommend_chart_type(
                str(payload["intent"]),
                categories=int(payload.get("categories", 5)),
                series_count=int(payload.get("series_count", 1)),
                has_negative=bool(payload.get("has_negative", False)),
                has_outliers=bool(payload.get("has_outliers", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Chart data integrity and misuse auditor")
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
