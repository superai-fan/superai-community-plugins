"""Survey Likert Calc: top-2-box, Cronbach's alpha, group deltas, and straightlining bias detector."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-survey-likert-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "summarize_likert_items",
        "description": "Compute mean, std dev, median, top-2-box %, and bottom-2-box % across Likert-scale items.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "List of response dicts mapping item_id -> numeric rating."},
                "scale_max": {"type": "integer", "description": "Likert scale max (5 or 7, default 5)."},
                "reverse_items": {"type": "array", "description": "Optional item keys to reverse-score."},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "compute_cronbach_alpha",
        "description": "Calculate Cronbach's alpha internal consistency and alpha-if-item-deleted diagnostics.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "List of response dicts."},
                "items": {"type": "array", "description": "Optional explicit item keys to include."},
                "scale_max": {"type": "integer", "description": "Scale maximum (default 5)."},
                "reverse_items": {"type": "array", "description": "Optional keys to reverse-score."},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "compare_likert_groups",
        "description": "Compare item means, top-2-box deltas, and Cohen's d between two survey cohorts.",
        "parameters": {
            "type": "object",
            "properties": {
                "group_left": {"type": "array", "description": "First cohort response dicts."},
                "group_right": {"type": "array", "description": "Second cohort response dicts."},
                "scale_max": {"type": "integer", "description": "Scale maximum (default 5)."},
                "left_label": {"type": "string", "description": "Label for first group."},
                "right_label": {"type": "string", "description": "Label for second group."},
            },
            "required": ["group_left", "group_right"],
        },
    },
    {
        "name": "detect_straightlining",
        "description": "Flag respondents who gave identical ratings across items (straightlining bias) or excessive missingness.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "List of response dicts."},
                "min_items": {"type": "integer", "description": "Minimum answered items to evaluate (default 3)."},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "render_likert_report",
        "description": "Render combined Markdown or JSON Likert survey summary, alpha, and bias report.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "Response dicts."},
                "scale_max": {"type": "integer", "description": "Scale maximum (default 5)."},
                "reverse_items": {"type": "array", "description": "Optional reverse-scored keys."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["responses"],
        },
    },
]


def _validate_scale(scale_max: int) -> int:
    smax = int(scale_max)
    if smax not in {5, 7, 10}:
        raise ValueError("scale_max must be 5, 7, or 10.")
    return smax


def _numeric_value(val: Any, smax: int) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    f = float(val)
    if not math.isfinite(f) or f < 1.0 or f > float(smax):
        return None
    return f


def _extract_matrix(
    responses: list[dict[str, Any]],
    smax: int,
    reverse_items: list[str] | None = None,
    explicit_items: list[str] | None = None,
) -> tuple[list[str], list[dict[str, float | None]]]:
    if not isinstance(responses, list) or not responses:
        raise ValueError("responses must be a non-empty list of objects.")
    rev = set(str(k) for k in (reverse_items or []))
    if explicit_items:
        keys = [str(k) for k in explicit_items]
    else:
        seen: list[str] = []
        for row in responses:
            if not isinstance(row, dict):
                raise ValueError("Each response must be an object.")
            for k, v in row.items():
                if k == "id" or k == "respondent_id":
                    continue
                if _numeric_value(v, smax) is not None and str(k) not in seen:
                    seen.append(str(k))
        keys = seen
    if not keys:
        raise ValueError("No valid numeric Likert items found in responses.")

    cleaned: list[dict[str, float | None]] = []
    for row in responses:
        if not isinstance(row, dict):
            continue
        item_map: dict[str, float | None] = {}
        for k in keys:
            num = _numeric_value(row.get(k), smax)
            if num is not None and k in rev:
                num = float(smax + 1) - num
            item_map[k] = num
        cleaned.append(item_map)
    return keys, cleaned


def _sample_var(vals: list[float]) -> float:
    n = len(vals)
    if n < 2:
        return 0.0
    mean = sum(vals) / n
    return sum((x - mean) ** 2 for x in vals) / (n - 1)


def _median(vals: list[float]) -> float:
    s = sorted(vals)
    n = len(s)
    mid = n // 2
    return (s[mid - 1] + s[mid]) / 2.0 if n % 2 == 0 else s[mid]


def summarize_likert_items(
    responses: list[dict[str, Any]],
    scale_max: int = 5,
    reverse_items: list[str] | None = None,
) -> dict[str, Any]:
    smax = _validate_scale(scale_max)
    keys, matrix = _extract_matrix(responses, smax, reverse_items=reverse_items)
    top_cut = float(smax - 1)
    bot_cut = 2.0
    summaries: list[dict[str, Any]] = []

    for k in keys:
        vals = [row[k] for row in matrix if row[k] is not None]
        if not vals:
            continue
        n = len(vals)
        mean = sum(vals) / n
        sd = math.sqrt(_sample_var(vals))
        top2 = (sum(1 for v in vals if v >= top_cut) / n) * 100.0
        bot2 = (sum(1 for v in vals if v <= bot_cut) / n) * 100.0
        summaries.append({
            "item": k,
            "n": n,
            "mean": round(mean, 3),
            "std": round(sd, 3),
            "median": round(_median(vals), 2),
            "top_2_box_pct": round(top2, 1),
            "bottom_2_box_pct": round(bot2, 1),
            "net_box_pct": round(top2 - bot2, 1),
            "reversed": k in set(reverse_items or []),
        })
    overall_mean = round(sum(s["mean"] for s in summaries) / max(1, len(summaries)), 3)
    return {
        "scale_max": smax,
        "respondent_count": len(matrix),
        "item_count": len(summaries),
        "overall_mean": overall_mean,
        "items": summaries,
    }


def _alpha_for_keys(keys: list[str], complete_rows: list[dict[str, float]]) -> float:
    k = len(keys)
    if k < 2 or len(complete_rows) < 2:
        return 0.0
    sum_item_var = sum(_sample_var([r[key] for r in complete_rows]) for key in keys)
    totals = [sum(r[key] for key in keys) for r in complete_rows]
    total_var = _sample_var(totals)
    if total_var <= 0.0:
        return 0.0
    return (k / (k - 1.0)) * (1.0 - (sum_item_var / total_var))


def compute_cronbach_alpha(
    responses: list[dict[str, Any]],
    items: list[str] | None = None,
    scale_max: int = 5,
    reverse_items: list[str] | None = None,
) -> dict[str, Any]:
    smax = _validate_scale(scale_max)
    keys, matrix = _extract_matrix(responses, smax, reverse_items=reverse_items, explicit_items=items)
    if len(keys) < 2:
        raise ValueError("Cronbach's alpha requires at least 2 items.")
    complete: list[dict[str, float]] = [
        {k: float(row[k]) for k in keys}
        for row in matrix
        if all(row[k] is not None for k in keys)
    ]
    if len(complete) < 2:
        raise ValueError("At least 2 complete responses are required for Cronbach's alpha.")

    alpha = _alpha_for_keys(keys, complete)
    if alpha >= 0.9:
        tier = "excellent"
    elif alpha >= 0.8:
        tier = "good"
    elif alpha >= 0.7:
        tier = "acceptable"
    elif alpha >= 0.6:
        tier = "questionable"
    else:
        tier = "poor"

    if_deleted: dict[str, float] = {}
    if len(keys) >= 3:
        for drop in keys:
            sub = [k for k in keys if k != drop]
            if_deleted[drop] = round(_alpha_for_keys(sub, complete), 4)
    return {
        "complete_cases": len(complete),
        "item_count": len(keys),
        "alpha": round(alpha, 4),
        "reliability_tier": tier,
        "alpha_if_deleted": if_deleted,
    }


def compare_likert_groups(
    group_left: list[dict[str, Any]],
    group_right: list[dict[str, Any]],
    scale_max: int = 5,
    left_label: str = "group_left",
    right_label: str = "group_right",
) -> dict[str, Any]:
    smax = _validate_scale(scale_max)
    kl, ml = _extract_matrix(group_left, smax)
    kr, mr = _extract_matrix(group_right, smax)
    common = [k for k in kl if k in kr]
    if not common:
        raise ValueError("No overlapping Likert items between the two groups.")

    comparisons: list[dict[str, Any]] = []
    for k in common:
        vl = [r[k] for r in ml if r[k] is not None]
        vr = [r[k] for r in mr if r[k] is not None]
        if not vl or not vr:
            continue
        mean_l = sum(vl) / len(vl)
        mean_r = sum(vr) / len(vr)
        var_l = _sample_var(vl)
        var_r = _sample_var(vr)
        pooled = math.sqrt((var_l + var_r) * 0.5)
        cohen_d = (mean_r - mean_l) / pooled if pooled > 0 else 0.0
        top_cut = float(smax - 1)
        t2_l = (sum(1 for x in vl if x >= top_cut) / len(vl)) * 100.0
        t2_r = (sum(1 for x in vr if x >= top_cut) / len(vr)) * 100.0
        comparisons.append({
            "item": k,
            "left_mean": round(mean_l, 3),
            "right_mean": round(mean_r, 3),
            "mean_delta": round(mean_r - mean_l, 3),
            "top_2_box_delta_pct": round(t2_r - t2_l, 1),
            "cohen_d": round(cohen_d, 3),
        })
    comparisons.sort(key=lambda c: -abs(c["mean_delta"]))
    return {
        "labels": {"left": left_label, "right": right_label},
        "item_count": len(comparisons),
        "largest_shift_item": comparisons[0]["item"] if comparisons else None,
        "comparisons": comparisons,
    }


def detect_straightlining(responses: list[dict[str, Any]], min_items: int = 3) -> dict[str, Any]:
    if not isinstance(responses, list) or not responses:
        raise ValueError("responses must be a non-empty list.")
    flagged: list[dict[str, Any]] = []
    min_k = max(2, int(min_items))
    for idx, row in enumerate(responses):
        if not isinstance(row, dict):
            continue
        vals = [float(v) for k, v in row.items() if k not in {"id", "respondent_id"} and not isinstance(v, bool) and isinstance(v, (int, float))]
        if len(vals) < min_k:
            continue
        if len(set(vals)) == 1:
            flagged.append({
                "index": idx,
                "respondent_id": row.get("id") or row.get("respondent_id") or f"R-{idx + 1}",
                "constant_value": vals[0],
                "answered_count": len(vals),
            })
    n = len(responses)
    return {
        "respondent_count": n,
        "flagged_count": len(flagged),
        "straightlining_rate": round(len(flagged) / n, 4),
        "bias_warning": (len(flagged) / n) >= 0.15,
        "flagged": flagged,
    }


def render_likert_report(
    responses: list[dict[str, Any]],
    scale_max: int = 5,
    reverse_items: list[str] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    summ = summarize_likert_items(responses, scale_max=scale_max, reverse_items=reverse_items)
    alpha = compute_cronbach_alpha(responses, scale_max=scale_max, reverse_items=reverse_items) if summ["item_count"] >= 2 else None
    bias = detect_straightlining(responses)
    payload = {"summary": summ, "reliability": alpha, "straightlining": bias}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Likert Survey Psychometric Report",
        "",
        f"- **Scale**: 1–{summ['scale_max']} ({summ['respondent_count']} respondents)",
        f"- **Overall Mean**: {summ['overall_mean']}",
        f"- **Straightlining Rate**: {round(bias['straightlining_rate'] * 100, 1)}% ({bias['flagged_count']} flagged)",
    ]
    if alpha:
        lines.append(f"- **Cronbach's Alpha**: {alpha['alpha']} (`{alpha['reliability_tier']}`)")
    lines.extend(["", "| Item | Mean | Std | Top-2-Box | Bottom-2-Box |", "| --- | --- | --- | --- | --- |"])
    for it in summ["items"]:
        lines.append(f"| {it['item']} | {it['mean']} | {it['std']} | {it['top_2_box_pct']}% | {it['bottom_2_box_pct']}% |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "summarize_likert_items":
            res = summarize_likert_items(params.get("responses", []), int(params.get("scale_max", 5)), params.get("reverse_items"))
        elif name == "compute_cronbach_alpha":
            res = compute_cronbach_alpha(params.get("responses", []), params.get("items"), int(params.get("scale_max", 5)), params.get("reverse_items"))
        elif name == "compare_likert_groups":
            res = compare_likert_groups(
                params.get("group_left", []), params.get("group_right", []),
                int(params.get("scale_max", 5)), params.get("left_label", "group_left"), params.get("right_label", "group_right"),
            )
        elif name == "detect_straightlining":
            res = detect_straightlining(params.get("responses", []), int(params.get("min_items", 3)))
        elif name == "render_likert_report":
            res = render_likert_report(params.get("responses", []), int(params.get("scale_max", 5)), params.get("reverse_items"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Survey Likert Calc CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
