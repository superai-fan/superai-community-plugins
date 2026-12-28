"""Pure-stdlib NPS, CSAT, and CES survey rating and verbatim driver analyzer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-feedback-nps-calc"

_DRIVER_THEMES: dict[str, tuple[str, ...]] = {
    "speed": ("fast", "quick", "slow", "latency", "lag", "speed", "instant", "快", "慢", "延迟", "卡顿"),
    "reliability": ("reliable", "stable", "crash", "bug", "error", "outage", "broken", "downtime", "稳定", "崩溃", "报错", "故障"),
    "pricing": ("price", "pricing", "cost", "expensive", "cheap", "value", "billing", "refund", "价格", "贵", "性价比", "账单", "退款"),
    "support": ("support", "agent", "service", "response", "helpful", "staff", "ticket", "客服", "服务", "响应", "态度"),
    "usability": ("easy", "intuitive", "simple", "confusing", "ui", "ux", "hard to use", "navigation", "好用", "易用", "界面", "复杂", "难用"),
    "features": ("feature", "missing", "integration", "api", "export", "report", "workflow", "功能", "缺少", "集成", "导出"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_nps",
        "description": "Compute NPS, promoter/passive/detractor breakdown, and 95% margin of error.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "compute_csat_ces",
        "description": "Calculate CSAT top-box percentage and CES average/effort distribution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csat_scores": {"type": "array", "items": {"type": "number"}},
                "ces_scores": {"type": "array", "items": {"type": "number"}},
                "csat_scale": {"type": "integer"},
                "ces_scale": {"type": "integer"},
            },
        },
    },
    {
        "name": "analyze_driver_deltas",
        "description": "Cluster verbatim comments into driver themes and compute promoter-vs-detractor lifts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "compare_nps_cohorts",
        "description": "Compare baseline vs candidate NPS runs with delta and confidence-overlap check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_responses": {"type": "array", "items": {"type": "object"}},
                "candidate_responses": {"type": "array", "items": {"type": "object"}},
                "baseline_name": {"type": "string"},
                "candidate_name": {"type": "string"},
            },
            "required": ["baseline_responses", "candidate_responses"],
        },
    },
    {
        "name": "render_survey_report",
        "description": "Render an NPS scorecard, driver insight, or cohort comparison as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["payload"],
        },
    },
]


def _extract_nps_scores(responses: Any) -> list[dict[str, Any]]:
    if not isinstance(responses, list) or not responses:
        raise ValueError("responses must be a non-empty list")
    out: list[dict[str, Any]] = []
    for item in responses:
        if isinstance(item, (int, float)):
            score = int(item)
            comment = ""
        elif isinstance(item, dict) and "score" in item:
            score = int(item["score"])
            comment = str(item.get("comment", "")).strip()
        else:
            continue
        if not (0 <= score <= 10):
            raise ValueError(f"NPS score {score} out of range [0, 10]")
        out.append({"score": score, "comment": comment})
    if not out:
        raise ValueError("responses contained no valid NPS scores")
    return out


def compute_nps(responses: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate NPS (-100 to +100), segments, and 95% confidence margin of error."""
    rows = _extract_nps_scores(responses)
    n = len(rows)
    promoters = sum(1 for r in rows if r["score"] >= 9)
    passives = sum(1 for r in rows if 7 <= r["score"] <= 8)
    detractors = sum(1 for r in rows if r["score"] <= 6)

    p_prop = promoters / n
    p_det = detractors / n
    nps = round((p_prop - p_det) * 100.0, 1)

    # Variance of X in {+100, 0, -100}
    mean_x = (p_prop - p_det) * 100.0
    var_x = (
        promoters * (100.0 - mean_x) ** 2
        + passives * (0.0 - mean_x) ** 2
        + detractors * (-100.0 - mean_x) ** 2
    ) / n
    se = math.sqrt(var_x / n)
    moe = round(1.96 * se, 1)
    band = "world_class" if nps >= 70 else "excellent" if nps >= 50 else "good" if nps >= 30 else "needs_work" if nps >= 0 else "critical"
    return {
        "response_count": n,
        "nps": nps,
        "band": band,
        "margin_of_error_95": moe,
        "ci_low": round(max(-100.0, nps - moe), 1),
        "ci_high": round(min(100.0, nps + moe), 1),
        "promoters": promoters,
        "passives": passives,
        "detractors": detractors,
        "promoter_pct": round(p_prop * 100.0, 1),
        "passive_pct": round((passives / n) * 100.0, 1),
        "detractor_pct": round(p_det * 100.0, 1),
    }


def compute_csat_ces(
    csat_scores: list[float] | None = None,
    ces_scores: list[float] | None = None,
    csat_scale: int = 5,
    ces_scale: int = 7,
) -> dict[str, Any]:
    """Compute CSAT top-2-box percentage and CES average/low-effort rate."""
    if csat_scores is None and ces_scores is None:
        raise ValueError("Provide at least one of csat_scores or ces_scores")
    result: dict[str, Any] = {}
    if csat_scores is not None:
        if not isinstance(csat_scores, list) or not csat_scores:
            raise ValueError("csat_scores must be a non-empty list")
        vals = [float(v) for v in csat_scores]
        if any(v < 1 or v > csat_scale for v in vals):
            raise ValueError(f"csat_scores must be within [1, {csat_scale}]")
        top_box_cut = csat_scale - 1
        satisfied = sum(1 for v in vals if v >= top_box_cut)
        result["csat"] = {
            "count": len(vals),
            "scale": csat_scale,
            "mean": round(sum(vals) / len(vals), 2),
            "top_box_pct": round((satisfied / len(vals)) * 100.0, 1),
        }
    if ces_scores is not None:
        if not isinstance(ces_scores, list) or not ces_scores:
            raise ValueError("ces_scores must be a non-empty list")
        vals = [float(v) for v in ces_scores]
        if any(v < 1 or v > ces_scale for v in vals):
            raise ValueError(f"ces_scores must be within [1, {ces_scale}]")
        easy_cut = max(1, ces_scale - 2)
        low_effort = sum(1 for v in vals if v >= easy_cut)
        result["ces"] = {
            "count": len(vals),
            "scale": ces_scale,
            "mean": round(sum(vals) / len(vals), 2),
            "low_effort_pct": round((low_effort / len(vals)) * 100.0, 1),
        }
    return result


def analyze_driver_deltas(responses: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify recurring themes in verbatims and compare promoter vs detractor mentions."""
    rows = _extract_nps_scores(responses)
    prom_rows = [r for r in rows if r["score"] >= 9 and r["comment"]]
    det_rows = [r for r in rows if r["score"] <= 6 and r["comment"]]
    n_prom = max(1, len(prom_rows))
    n_det = max(1, len(det_rows))

    drivers: list[dict[str, Any]] = []
    for theme, kws in _DRIVER_THEMES.items():
        p_hits = sum(1 for r in prom_rows if any(k in r["comment"].lower() or k in r["comment"] for k in kws))
        d_hits = sum(1 for r in det_rows if any(k in r["comment"].lower() or k in r["comment"] for k in kws))
        if p_hits == 0 and d_hits == 0:
            continue
        p_rate = round((p_hits / n_prom) * 100.0, 1) if prom_rows else 0.0
        d_rate = round((d_hits / n_det) * 100.0, 1) if det_rows else 0.0
        delta = round(p_rate - d_rate, 1)
        role = "strength" if delta > 10 else "pain_point" if delta < -10 else "mixed"
        drivers.append({
            "theme": theme,
            "promoter_mentions": p_hits,
            "detractor_mentions": d_hits,
            "promoter_rate_pct": p_rate,
            "detractor_rate_pct": d_rate,
            "delta_pct": delta,
            "classification": role,
        })

    drivers.sort(key=lambda d: (-abs(d["delta_pct"]), -(d["promoter_mentions"] + d["detractor_mentions"])))
    return {
        "promoters_with_comments": len(prom_rows),
        "detractors_with_comments": len(det_rows),
        "top_strengths": [d["theme"] for d in drivers if d["classification"] == "strength"],
        "top_pain_points": [d["theme"] for d in drivers if d["classification"] == "pain_point"],
        "drivers": drivers,
    }


def compare_nps_cohorts(
    baseline_responses: list[dict[str, Any]],
    candidate_responses: list[dict[str, Any]],
    baseline_name: str = "baseline",
    candidate_name: str = "candidate",
) -> dict[str, Any]:
    """Compare baseline vs candidate NPS cohorts and check 95% CI overlap."""
    base = compute_nps(baseline_responses)
    cand = compute_nps(candidate_responses)
    delta = round(cand["nps"] - base["nps"], 1)
    overlap = not (cand["ci_low"] > base["ci_high"] or base["ci_low"] > cand["ci_high"])
    return {
        "baseline_name": baseline_name,
        "candidate_name": candidate_name,
        "baseline_nps": base["nps"],
        "candidate_nps": cand["nps"],
        "nps_delta": delta,
        "ci_overlaps": overlap,
        "significant_change": not overlap,
        "verdict": "improved" if (not overlap and delta > 0) else "regressed" if (not overlap and delta < 0) else "inconclusive",
        "baseline": base,
        "candidate": cand,
    }


def render_survey_report(
    payload: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Survey NPS Report",
) -> dict[str, Any]:
    """Render an NPS, driver, or cohort comparison payload as Markdown or JSON."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **payload}, ensure_ascii=False, indent=2)}

    lines = [f"# {title}", ""]
    if "nps" in payload:
        lines.extend([
            f"- **NPS**: **{payload['nps']:+.1f}** ± {payload.get('margin_of_error_95', 0)} (`{payload.get('band', '')}`)",
            f"- **Responses**: {payload.get('response_count', 0)} (Promoters: {payload.get('promoter_pct', 0)}%, Passives: {payload.get('passive_pct', 0)}%, Detractors: {payload.get('detractor_pct', 0)}%)",
        ])
    elif "drivers" in payload:
        lines.append(f"- **Top Strengths**: {', '.join(payload.get('top_strengths', [])) or 'none'}")
        lines.append(f"- **Top Pain Points**: {', '.join(payload.get('top_pain_points', [])) or 'none'}")
        lines.append("")
        for d in payload["drivers"]:
            lines.append(f"- **{d['theme']}** (`{d['classification']}`): delta {d['delta_pct']:+.1f}% (P={d['promoter_mentions']}, D={d['detractor_mentions']})")
    else:
        lines.append(f"- **Comparison**: `{payload.get('baseline_name')}` ({payload.get('baseline_nps')}) vs `{payload.get('candidate_name')}` ({payload.get('candidate_nps')}) — Delta **{payload.get('nps_delta', 0):+.1f}** (`{payload.get('verdict')}`)")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "compute_nps":
            result = compute_nps(payload["responses"])
        elif name == "compute_csat_ces":
            result = compute_csat_ces(
                payload.get("csat_scores"),
                payload.get("ces_scores"),
                int(payload.get("csat_scale", 5)),
                int(payload.get("ces_scale", 7)),
            )
        elif name == "analyze_driver_deltas":
            result = analyze_driver_deltas(payload["responses"])
        elif name == "compare_nps_cohorts":
            result = compare_nps_cohorts(
                payload["baseline_responses"],
                payload["candidate_responses"],
                str(payload.get("baseline_name", "baseline")),
                str(payload.get("candidate_name", "candidate")),
            )
        elif name == "render_survey_report":
            result = render_survey_report(
                payload["payload"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Survey NPS Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="NPS, CSAT, and CES survey feedback analyzer")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
