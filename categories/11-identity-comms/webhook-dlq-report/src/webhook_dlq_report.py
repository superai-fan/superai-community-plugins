"""Pure-stdlib webhook delivery reliability and HTTP status scorecard engine."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-dlq-report"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "aggregate_endpoint_outcomes",
        "description": "Aggregate 2xx/3xx/4xx/5xx/timeout/TLS outcomes, p95 latency, and SLO nines per endpoint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deliveries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["deliveries"],
        },
    },
    {
        "name": "rank_flaky_endpoints",
        "description": "Rank flaky endpoints by SLO deficit and flag circuit-breaker candidates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deliveries": {"type": "array", "items": {"type": "object"}},
                "min_attempts": {"type": "integer"},
                "slo_target_pct": {"type": "number"},
            },
            "required": ["deliveries"],
        },
    },
    {
        "name": "recommend_retry_adjustments",
        "description": "Recommend retry, throttle, auth, or TLS fixes per endpoint failure pattern.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deliveries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["deliveries"],
        },
    },
    {
        "name": "compute_delivery_slo_report",
        "description": "Compute fleet-wide delivery SLO compliance, nines, and error-budget burn.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deliveries": {"type": "array", "items": {"type": "object"}},
                "target_slo_pct": {"type": "number"},
            },
            "required": ["deliveries"],
        },
    },
    {
        "name": "render_scorecard_markdown",
        "description": "Render a clean Markdown webhook delivery reliability scorecard table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deliveries": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "target_slo_pct": {"type": "number"},
            },
            "required": ["deliveries"],
        },
    },
]


def _classify_outcome(item: dict[str, Any]) -> tuple[str, int | None]:
    raw_status = item.get("status")
    if isinstance(raw_status, int) and not isinstance(raw_status, bool):
        if 200 <= raw_status < 300:
            return "2xx", raw_status
        if 300 <= raw_status < 400:
            return "3xx", raw_status
        if 400 <= raw_status < 500:
            return "4xx", raw_status
        if 500 <= raw_status < 600:
            return "5xx", raw_status
    text = str(raw_status or item.get("error", "")).strip().lower()
    if text.isdigit():
        return _classify_outcome({"status": int(text)})
    if "tls" in text or "ssl" in text or "cert" in text:
        return "tls_error", None
    if "timeout" in text or "timed out" in text:
        return "timeout", None
    return "5xx", None


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(math.ceil((pct / 100.0) * len(ordered))) - 1))
    return round(ordered[idx], 2)


def _nines(success_rate_frac: float) -> float:
    fail_frac = max(0.0, 1.0 - success_rate_frac)
    if fail_frac == 0.0:
        return 5.0
    return round(min(5.0, -math.log10(fail_frac)), 2)


def aggregate_endpoint_outcomes(deliveries: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate HTTP status, timeout, TLS, attempt, and latency metrics per endpoint."""
    if not isinstance(deliveries, list):
        raise ValueError("deliveries must be a list of delivery objects")
    buckets: dict[str, dict[str, Any]] = {}

    for row in deliveries:
        if not isinstance(row, dict):
            continue
        ep = str(row.get("endpoint", "unknown")).strip() or "unknown"
        bucket, code = _classify_outcome(row)
        entry = buckets.setdefault(ep, {
            "endpoint": ep,
            "total": 0,
            "outcomes": {"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0, "timeout": 0, "tls_error": 0},
            "status_codes": {},
            "attempts_sum": 0,
            "latencies": [],
        })
        entry["total"] += 1
        entry["outcomes"][bucket] += 1
        if code is not None:
            key = str(code)
            entry["status_codes"][key] = entry["status_codes"].get(key, 0) + 1
        entry["attempts_sum"] += max(1, int(row.get("attempts", 1)))
        if row.get("latency_ms") is not None:
            entry["latencies"].append(float(row["latency_ms"]))

    endpoints: list[dict[str, Any]] = []
    for ep in sorted(buckets):
        e = buckets[ep]
        tot = e["total"]
        ok_cnt = e["outcomes"]["2xx"] + e["outcomes"]["3xx"]
        succ_frac = ok_cnt / tot if tot > 0 else 0.0
        endpoints.append({
            "endpoint": ep,
            "total": tot,
            "succeeded": ok_cnt,
            "failed": tot - ok_cnt,
            "success_rate_pct": round(succ_frac * 100.0, 2),
            "slo_nines": _nines(succ_frac),
            "avg_attempts": round(e["attempts_sum"] / tot, 2),
            "p95_latency_ms": _percentile(e["latencies"], 95.0),
            "outcomes": e["outcomes"],
            "status_codes": e["status_codes"],
        })

    return {"endpoint_count": len(endpoints), "endpoints": endpoints}


def rank_flaky_endpoints(
    deliveries: list[dict[str, Any]],
    min_attempts: int = 5,
    slo_target_pct: float = 99.0,
) -> dict[str, Any]:
    """Rank endpoints by SLO deficit and flag circuit-breaker candidates."""
    if int(min_attempts) < 1:
        raise ValueError("min_attempts must be >= 1")
    if not (0.0 < float(slo_target_pct) <= 100.0):
        raise ValueError("slo_target_pct must be in (0, 100]")

    agg = aggregate_endpoint_outcomes(deliveries)["endpoints"]
    ranked: list[dict[str, Any]] = []
    for ep in agg:
        if ep["total"] < int(min_attempts):
            continue
        deficit = round(max(0.0, float(slo_target_pct) - ep["success_rate_pct"]), 2)
        fail_rate = 100.0 - ep["success_rate_pct"]
        circuit = fail_rate >= 25.0 or (ep["outcomes"]["5xx"] + ep["outcomes"]["timeout"]) / ep["total"] >= 0.3
        ranked.append({
            "endpoint": ep["endpoint"],
            "total": ep["total"],
            "success_rate_pct": ep["success_rate_pct"],
            "slo_deficit_pct": deficit,
            "slo_met": ep["success_rate_pct"] >= float(slo_target_pct),
            "circuit_recommended": circuit,
            "p95_latency_ms": ep["p95_latency_ms"],
        })
    ranked.sort(key=lambda x: (-x["slo_deficit_pct"], x["success_rate_pct"], -x["total"]))
    return {"slo_target_pct": float(slo_target_pct), "min_attempts": int(min_attempts), "ranked": ranked}


def recommend_retry_adjustments(deliveries: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate targeted operational recommendations per endpoint failure profile."""
    agg = aggregate_endpoint_outcomes(deliveries)["endpoints"]
    recs: list[dict[str, Any]] = []
    for ep in agg:
        out = ep["outcomes"]
        codes = ep["status_codes"]
        actions: list[str] = []
        if out["tls_error"] > 0:
            actions.append("Inspect TLS certificate expiry, hostname match, and trust chain.")
        if codes.get("410", 0) > 0 or codes.get("404", 0) > 0:
            actions.append("Pause retries for 404/410 and confirm endpoint URL ownership.")
        if codes.get("401", 0) > 0 or codes.get("403", 0) > 0:
            actions.append("Verify signing key rotation and authorization headers.")
        if codes.get("429", 0) > 0:
            actions.append("Respect Retry-After header and lower per-endpoint concurrency.")
        if out["5xx"] > 0 or out["timeout"] > 0:
            actions.append("Enable jittered exponential backoff and open circuit breaker on burst failures.")
        if ep["success_rate_pct"] == 100.0:
            actions.append("Healthy endpoint; maintain current retry budget.")
        recs.append({"endpoint": ep["endpoint"], "success_rate_pct": ep["success_rate_pct"], "recommendations": actions})
    return {"endpoint_count": len(recs), "adjustments": recs}


def compute_delivery_slo_report(deliveries: list[dict[str, Any]], target_slo_pct: float = 99.9) -> dict[str, Any]:
    """Compute fleet-wide delivery SLO compliance and error-budget consumption."""
    if not (0.0 < float(target_slo_pct) < 100.0):
        raise ValueError("target_slo_pct must be strictly between 0 and 100")
    agg = aggregate_endpoint_outcomes(deliveries)["endpoints"]
    total = sum(e["total"] for e in agg)
    succeeded = sum(e["succeeded"] for e in agg)
    failed = total - succeeded
    fleet_frac = succeeded / total if total > 0 else 1.0
    totals = {"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0, "timeout": 0, "tls_error": 0}
    for ep in agg:
        for k, v in ep["outcomes"].items():
            totals[k] += v

    budget_total = total * (1.0 - float(target_slo_pct) / 100.0)
    burn = round((failed / budget_total) * 100.0, 2) if budget_total > 0 else 0.0
    return {
        "total_deliveries": total,
        "succeeded": succeeded,
        "failed": failed,
        "fleet_success_pct": round(fleet_frac * 100.0, 3),
        "fleet_nines": _nines(fleet_frac),
        "target_slo_pct": float(target_slo_pct),
        "slo_met": (fleet_frac * 100.0) >= float(target_slo_pct),
        "error_budget_consumed_pct": burn,
        "outcome_totals": totals,
    }


def render_scorecard_markdown(
    deliveries: list[dict[str, Any]],
    title: str = "Webhook Delivery Scorecard",
    target_slo_pct: float = 99.5,
) -> dict[str, Any]:
    """Render a clean Markdown webhook reliability scorecard."""
    slo = compute_delivery_slo_report(deliveries, target_slo_pct=target_slo_pct)
    agg = aggregate_endpoint_outcomes(deliveries)["endpoints"]
    lines = [
        f"# {title}",
        "",
        f"- Fleet Success: **{slo['fleet_success_pct']}%** ({slo['fleet_nines']} nines) | Target: `{target_slo_pct}%` | Met: `{slo['slo_met']}`",
        f"- Total: {slo['total_deliveries']} | Failed: {slo['failed']} | Error Budget Burn: `{slo['error_budget_consumed_pct']}%`",
        "",
        "| Endpoint | Total | Success % | Nines | p95 ms | 5xx | Timeout | TLS |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for ep in agg:
        o = ep["outcomes"]
        lines.append(
            f"| {ep['endpoint']} | {ep['total']} | {ep['success_rate_pct']}% | {ep['slo_nines']} | "
            f"{ep['p95_latency_ms']} | {o['5xx']} | {o['timeout']} | {o['tls_error']} |"
        )
    return {"format": "markdown", "endpoint_count": len(agg), "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "aggregate_endpoint_outcomes":
            res = aggregate_endpoint_outcomes(args["deliveries"])
        elif tool_name == "rank_flaky_endpoints":
            res = rank_flaky_endpoints(
                args["deliveries"],
                int(args.get("min_attempts", 5)),
                float(args.get("slo_target_pct", 99.0)),
            )
        elif tool_name == "recommend_retry_adjustments":
            res = recommend_retry_adjustments(args["deliveries"])
        elif tool_name == "compute_delivery_slo_report":
            res = compute_delivery_slo_report(args["deliveries"], float(args.get("target_slo_pct", 99.9)))
        elif tool_name == "render_scorecard_markdown":
            res = render_scorecard_markdown(
                args["deliveries"],
                str(args.get("title", "Webhook Delivery Scorecard")),
                float(args.get("target_slo_pct", 99.5)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Webhook delivery reliability scorecard")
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
