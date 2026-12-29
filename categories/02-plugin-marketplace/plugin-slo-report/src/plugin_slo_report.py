"""Pure-stdlib marketplace plugin reliability scorecard and SLO/error-budget analyzer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-slo-report"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_availability_sli",
        "description": "Compute availability percentage, nines count, error rate, and timeout rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total": {"type": "integer"},
                "errors": {"type": "integer"},
                "timeouts": {"type": "integer"},
                "target_pct": {"type": "number"},
            },
            "required": ["total", "errors"],
        },
    },
    {
        "name": "compute_error_budget_burn",
        "description": "Compute error-budget consumption, remaining share, and burn-rate alert level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total": {"type": "integer"},
                "errors": {"type": "integer"},
                "target_pct": {"type": "number"},
                "elapsed_fraction": {"type": "number"},
            },
            "required": ["total", "errors"],
        },
    },
    {
        "name": "evaluate_plugin_reliability",
        "description": "Score one plugin's reliability across availability, timeout rate, and p99 latency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "object"},
                "target_pct": {"type": "number"},
                "p99_budget_ms": {"type": "number"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "rank_fleet_reliability",
        "description": "Rank multiple plugins by reliability score and summarize SLA breaches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fleet": {"type": "array", "items": {"type": "object"}},
                "target_pct": {"type": "number"},
                "p99_budget_ms": {"type": "number"},
            },
            "required": ["fleet"],
        },
    },
    {
        "name": "render_slo_scorecard",
        "description": "Render a Markdown reliability scorecard table for a fleet of plugins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fleet": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "target_pct": {"type": "number"},
            },
            "required": ["fleet"],
        },
    },
]


def _nines(availability_pct: float) -> float:
    fail_frac = max(0.0, 1.0 - availability_pct / 100.0)
    if fail_frac == 0.0:
        return 6.0
    return round(max(0.0, -math.log10(fail_frac)), 2)


def compute_availability_sli(
    total: int,
    errors: int,
    timeouts: int = 0,
    target_pct: float = 99.9,
) -> dict[str, Any]:
    """Compute availability SLI percentage, nines, and failure rates."""
    if total <= 0:
        raise ValueError("total must be a positive integer")
    if errors < 0 or timeouts < 0 or errors + timeouts > total:
        raise ValueError("errors and timeouts must be non-negative and sum <= total")
    bad = errors + timeouts
    avail_pct = ((total - bad) / total) * 100.0
    return {
        "total": int(total),
        "errors": int(errors),
        "timeouts": int(timeouts),
        "availability_pct": round(avail_pct, 4),
        "error_rate_pct": round((errors / total) * 100.0, 4),
        "timeout_rate_pct": round((timeouts / total) * 100.0, 4),
        "nines": _nines(avail_pct),
        "target_pct": float(target_pct),
        "meets_target": avail_pct >= float(target_pct),
    }


def compute_error_budget_burn(
    total: int,
    errors: int,
    target_pct: float = 99.9,
    elapsed_fraction: float = 1.0,
) -> dict[str, Any]:
    """Compute error-budget consumption and burn-rate alert status."""
    if total <= 0 or errors < 0 or errors > total:
        raise ValueError("Require total > 0 and 0 <= errors <= total")
    target = float(target_pct)
    if not (50.0 <= target < 100.0):
        raise ValueError("target_pct must be in [50.0, 100.0)")
    frac = max(0.01, min(1.0, float(elapsed_fraction)))

    budget_events = total * ((100.0 - target) / 100.0)
    consumed_ratio = (errors / budget_events) if budget_events > 0 else 0.0
    remaining_pct = round(max(0.0, (1.0 - consumed_ratio) * 100.0), 2)
    burn_rate = round(consumed_ratio / frac, 2)

    if consumed_ratio >= 1.0:
        alert = "exhausted"
    elif burn_rate >= 6.0:
        alert = "fast_burn"
    elif burn_rate >= 2.0:
        alert = "slow_burn"
    else:
        alert = "healthy"

    return {
        "budget_events": round(budget_events, 2),
        "consumed_events": int(errors),
        "consumed_pct": round(min(999.0, consumed_ratio * 100.0), 2),
        "remaining_pct": remaining_pct,
        "burn_rate": burn_rate,
        "alert": alert,
    }


def evaluate_plugin_reliability(
    metrics: dict[str, Any],
    target_pct: float = 99.9,
    p99_budget_ms: float = 500.0,
) -> dict[str, Any]:
    """Evaluate one plugin's reliability score, tier, and badge metadata."""
    if not isinstance(metrics, dict):
        raise ValueError("metrics must be an object")
    pid = str(metrics.get("id", "unknown"))
    total = int(metrics.get("total", 0))
    errors = int(metrics.get("errors", 0))
    timeouts = int(metrics.get("timeouts", 0))
    p99_ms = float(metrics.get("p99_ms", 0.0))

    sli = compute_availability_sli(total, errors, timeouts=timeouts, target_pct=target_pct)
    budget = compute_error_budget_burn(total, errors + timeouts, target_pct=target_pct)

    score = 100.0
    if not sli["meets_target"]:
        gap = max(0.0, target_pct - sli["availability_pct"])
        score -= min(50.0, gap * 12.0 + 10.0)
    if p99_ms > p99_budget_ms:
        over = (p99_ms - p99_budget_ms) / max(1.0, p99_budget_ms)
        score -= min(30.0, over * 20.0 + 5.0)
    if sli["timeout_rate_pct"] > 0.5:
        score -= min(20.0, sli["timeout_rate_pct"] * 4.0)

    final_score = round(max(0.0, min(100.0, score)), 1)
    if final_score >= 95 and sli["meets_target"]:
        tier, badge = "tier_1", "99.9%+ Reliable"
    elif final_score >= 85:
        tier, badge = "tier_2", "Reliable"
    elif final_score >= 70:
        tier, badge = "tier_3", "Standard"
    else:
        tier, badge = "at_risk", "Needs Attention"

    return {
        "plugin_id": pid,
        "reliability_score": final_score,
        "tier": tier,
        "badge": badge,
        "p99_ms": p99_ms,
        "p99_within_budget": p99_ms <= p99_budget_ms,
        "sli": sli,
        "error_budget": budget,
    }


def rank_fleet_reliability(
    fleet: list[dict[str, Any]],
    target_pct: float = 99.9,
    p99_budget_ms: float = 500.0,
) -> dict[str, Any]:
    """Rank plugins by reliability score across a fleet."""
    if not isinstance(fleet, list) or not fleet:
        raise ValueError("fleet must be a non-empty list of metric objects")
    reports = [
        evaluate_plugin_reliability(m, target_pct=target_pct, p99_budget_ms=p99_budget_ms)
        for m in fleet
    ]
    reports.sort(key=lambda r: (-r["reliability_score"], r["plugin_id"]))
    breaches = sum(1 for r in reports if not r["sli"]["meets_target"])
    tier_counts = {"tier_1": 0, "tier_2": 0, "tier_3": 0, "at_risk": 0}
    for r in reports:
        tier_counts[r["tier"]] += 1
    return {
        "fleet_size": len(reports),
        "sla_breaches": breaches,
        "tier_counts": tier_counts,
        "ranked": reports,
    }


def render_slo_scorecard(
    fleet: list[dict[str, Any]],
    title: str = "Plugin Reliability Scorecard",
    target_pct: float = 99.9,
) -> dict[str, Any]:
    """Render Markdown SLO reliability scorecard."""
    ranked = rank_fleet_reliability(fleet, target_pct=target_pct)
    lines = [
        f"# {title}",
        "",
        f"- Fleet Size: {ranked['fleet_size']} | Target SLA: {target_pct}% | SLA Breaches: {ranked['sla_breaches']}",
        "",
        "| Plugin | Score | Tier | Availability | Nines | p99 (ms) | Budget Alert |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in ranked["ranked"]:
        lines.append(
            f"| `{r['plugin_id']}` | {r['reliability_score']} | `{r['tier']}` | "
            f"{r['sli']['availability_pct']}% | {r['sli']['nines']} | {r['p99_ms']} | `{r['error_budget']['alert']}` |"
        )
    return {
        "title": title,
        "fleet_size": ranked["fleet_size"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_availability_sli":
            res = compute_availability_sli(
                int(args["total"]),
                int(args["errors"]),
                timeouts=int(args.get("timeouts", 0)),
                target_pct=float(args.get("target_pct", 99.9)),
            )
        elif tool_name == "compute_error_budget_burn":
            res = compute_error_budget_burn(
                int(args["total"]),
                int(args["errors"]),
                target_pct=float(args.get("target_pct", 99.9)),
                elapsed_fraction=float(args.get("elapsed_fraction", 1.0)),
            )
        elif tool_name == "evaluate_plugin_reliability":
            res = evaluate_plugin_reliability(
                args["metrics"],
                target_pct=float(args.get("target_pct", 99.9)),
                p99_budget_ms=float(args.get("p99_budget_ms", 500.0)),
            )
        elif tool_name == "rank_fleet_reliability":
            res = rank_fleet_reliability(
                args["fleet"],
                target_pct=float(args.get("target_pct", 99.9)),
                p99_budget_ms=float(args.get("p99_budget_ms", 500.0)),
            )
        elif tool_name == "render_slo_scorecard":
            res = render_slo_scorecard(
                args["fleet"],
                title=str(args.get("title", "Plugin Reliability Scorecard")),
                target_pct=float(args.get("target_pct", 99.9)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin reliability and SLO scorecard")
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
