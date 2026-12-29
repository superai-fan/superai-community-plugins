"""Pure-stdlib plugin adoption, retention matrix, funnel, and churn-risk analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-usage-cohort"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_retention_matrix",
        "description": "Compute D1/D7/D30 (or custom period) retention percentages and weighted averages across cohorts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohorts": {"type": "array", "items": {"type": "object"}},
                "periods": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["cohorts"],
        },
    },
    {
        "name": "compute_stickiness",
        "description": "Compute DAU/MAU and WAU/MAU stickiness ratios and classify engagement health.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dau": {"type": "number"},
                "mau": {"type": "number"},
                "wau": {"type": "number"},
                "prev_dau_mau": {"type": "number"},
            },
            "required": ["dau", "mau"],
        },
    },
    {
        "name": "analyze_activation_funnel",
        "description": "Compute conversion rates, drop-off counts, and the largest leak step in a funnel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "rank_churn_risk",
        "description": "Rank plugins by churn risk using retention decay, inactivity, error, and uninstall rates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["plugins"],
        },
    },
    {
        "name": "summarize_cohort_report",
        "description": "Generate a combined JSON and Markdown retention, stickiness, and churn summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohorts": {"type": "array", "items": {"type": "object"}},
                "dau": {"type": "number"},
                "mau": {"type": "number"},
                "plugins": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["cohorts", "dau", "mau"],
        },
    },
]


def _nonneg_num(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 0:
        raise ValueError(f"Field '{name}' must be a non-negative number")
    return float(val)


def compute_retention_matrix(
    cohorts: list[dict[str, Any]],
    periods: list[str] | None = None,
) -> dict[str, Any]:
    """Compute per-cohort retention matrix and weighted averages."""
    if not isinstance(cohorts, list) or not cohorts:
        raise ValueError("cohorts must be a non-empty list of cohort objects")
    period_list = [str(p) for p in (periods or ["d1", "d7", "d30"])]

    rows: list[dict[str, Any]] = []
    num_acc = {p: 0.0 for p in period_list}
    den_acc = {p: 0.0 for p in period_list}

    for entry in cohorts:
        if not isinstance(entry, dict):
            raise ValueError("Each cohort must be an object")
        label = str(entry.get("cohort", "unnamed"))
        size = _nonneg_num(entry.get("size", 0), "size")
        retained = entry.get("retained") or {}
        if not isinstance(retained, dict):
            raise ValueError("retained must be an object")
        rates: dict[str, float | None] = {}
        for p in period_list:
            if p not in retained or retained[p] is None:
                rates[p] = None
                continue
            r_val = _nonneg_num(retained[p], f"retained.{p}")
            if size > 0:
                pct = round(min(100.0, (r_val / size) * 100.0), 2)
                rates[p] = pct
                num_acc[p] += min(r_val, size)
                den_acc[p] += size
            else:
                rates[p] = 0.0
        rows.append({"cohort": label, "size": int(size), "retention_pct": rates})

    weighted = {
        p: (round((num_acc[p] / den_acc[p]) * 100.0, 2) if den_acc[p] > 0 else None)
        for p in period_list
    }
    return {
        "cohort_count": len(rows),
        "periods": period_list,
        "weighted_averages": weighted,
        "matrix": rows,
    }


def compute_stickiness(
    dau: float,
    mau: float,
    wau: float | None = None,
    prev_dau_mau: float | None = None,
) -> dict[str, Any]:
    """Compute DAU/MAU and optional WAU/MAU stickiness."""
    dau_v = _nonneg_num(dau, "dau")
    mau_v = _nonneg_num(mau, "mau")
    if mau_v <= 0:
        raise ValueError("mau must be > 0")
    if dau_v > mau_v:
        raise ValueError("dau cannot exceed mau")

    ratio = dau_v / mau_v
    wau_mau = None
    if wau is not None:
        wau_v = _nonneg_num(wau, "wau")
        if wau_v > mau_v:
            raise ValueError("wau cannot exceed mau")
        wau_mau = round(wau_v / mau_v, 4)

    if ratio >= 0.30:
        health = "strong"
    elif ratio >= 0.15:
        health = "healthy"
    else:
        health = "weak"

    delta = round(ratio - float(prev_dau_mau), 4) if prev_dau_mau is not None else None
    return {
        "dau": dau_v,
        "mau": mau_v,
        "dau_mau": round(ratio, 4),
        "dau_mau_pct": round(ratio * 100.0, 2),
        "wau_mau": wau_mau,
        "delta_dau_mau": delta,
        "health": health,
    }


def analyze_activation_funnel(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze conversion and drop-off across ordered activation steps."""
    if not isinstance(steps, list) or len(steps) < 2:
        raise ValueError("steps must contain at least 2 step objects")
    start_users = _nonneg_num(steps[0].get("count", 0), "count")
    out_steps: list[dict[str, Any]] = []
    worst_drop_step = None
    worst_drop_pct = -1.0

    prev_count = start_users
    for idx, step in enumerate(steps):
        name = str(step.get("step", f"step-{idx}"))
        cnt = _nonneg_num(step.get("count", 0), "count")
        overall_pct = round((cnt / start_users) * 100.0, 2) if start_users > 0 else 0.0
        if idx == 0:
            step_conv = 100.0
            drop_count = 0.0
            drop_pct = 0.0
        else:
            step_conv = round((cnt / prev_count) * 100.0, 2) if prev_count > 0 else 0.0
            drop_count = max(0.0, prev_count - cnt)
            drop_pct = round(max(0.0, 100.0 - step_conv), 2)
            if drop_pct > worst_drop_pct:
                worst_drop_pct = drop_pct
                worst_drop_step = name
        out_steps.append({
            "step": name,
            "count": int(cnt),
            "step_conversion_pct": step_conv,
            "overall_conversion_pct": overall_pct,
            "drop_off_count": int(drop_count),
            "drop_off_pct": drop_pct,
        })
        prev_count = cnt

    end_pct = out_steps[-1]["overall_conversion_pct"]
    return {
        "step_count": len(out_steps),
        "overall_conversion_pct": end_pct,
        "biggest_leak_step": worst_drop_step,
        "biggest_leak_drop_pct": max(0.0, worst_drop_pct),
        "steps": out_steps,
    }


def rank_churn_risk(plugins: list[dict[str, Any]]) -> dict[str, Any]:
    """Score and rank plugins by churn risk (0-100)."""
    if not isinstance(plugins, list) or not plugins:
        raise ValueError("plugins must be a non-empty list of metric objects")
    ranked: list[dict[str, Any]] = []
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}

    for entry in plugins:
        pid = str(entry.get("id", "unknown"))
        d7 = _nonneg_num(entry.get("d7_retention_pct", 50.0), "d7_retention_pct")
        d30 = _nonneg_num(entry.get("d30_retention_pct", 25.0), "d30_retention_pct")
        uninstall_rate = _nonneg_num(entry.get("uninstall_rate_pct", 0.0), "uninstall_rate_pct")
        error_rate = _nonneg_num(entry.get("error_rate_pct", 0.0), "error_rate_pct")

        decay = max(0.0, d7 - d30)
        score = min(
            100.0,
            max(0.0, (40.0 - d30) * 1.1) + decay * 0.6 + uninstall_rate * 2.0 + error_rate * 2.5,
        )
        score_r = round(score, 1)
        if score_r >= 70:
            tier = "critical"
        elif score_r >= 45:
            tier = "high"
        elif score_r >= 20:
            tier = "medium"
        else:
            tier = "low"
        counts[tier] += 1
        ranked.append({
            "plugin_id": pid,
            "churn_score": score_r,
            "risk_tier": tier,
            "retention_decay_pct": round(decay, 2),
        })

    ranked.sort(key=lambda r: (-r["churn_score"], r["plugin_id"]))
    return {"total": len(ranked), "summary": counts, "ranked": ranked}


def summarize_cohort_report(
    cohorts: list[dict[str, Any]],
    dau: float,
    mau: float,
    plugins: list[dict[str, Any]] | None = None,
    title: str = "Plugin Usage Cohort Summary",
) -> dict[str, Any]:
    """Build combined retention, stickiness, and churn Markdown report."""
    ret = compute_retention_matrix(cohorts)
    stick = compute_stickiness(dau, mau)
    churn = rank_churn_risk(plugins) if plugins else None

    lines = [
        f"# {title}",
        "",
        f"- Stickiness (DAU/MAU): **{stick['dau_mau_pct']}%** (`{stick['health']}`)",
        "- Weighted Retention: " + ", ".join(
            f"{p.upper()}={v}%" if v is not None else f"{p.upper()}=n/a"
            for p, v in ret["weighted_averages"].items()
        ),
    ]
    if churn:
        top = churn["ranked"][0]
        lines.append(
            f"- Highest Churn Risk: `{top['plugin_id']}` (score={top['churn_score']}, tier=`{top['risk_tier']}`)"
        )

    return {
        "title": title,
        "retention": ret,
        "stickiness": stick,
        "churn": churn,
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_retention_matrix":
            res = compute_retention_matrix(args["cohorts"], periods=args.get("periods"))
        elif tool_name == "compute_stickiness":
            res = compute_stickiness(
                args["dau"],
                args["mau"],
                wau=args.get("wau"),
                prev_dau_mau=args.get("prev_dau_mau"),
            )
        elif tool_name == "analyze_activation_funnel":
            res = analyze_activation_funnel(args["steps"])
        elif tool_name == "rank_churn_risk":
            res = rank_churn_risk(args["plugins"])
        elif tool_name == "summarize_cohort_report":
            res = summarize_cohort_report(
                args["cohorts"],
                args["dau"],
                args["mau"],
                plugins=args.get("plugins"),
                title=str(args.get("title", "Plugin Usage Cohort Summary")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin usage cohort and retention analyzer")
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
