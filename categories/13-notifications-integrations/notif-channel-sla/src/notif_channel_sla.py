"""Multi-Channel Delivery SLA & Fallback Map Planner (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from typing import Any

PLUGIN_ID = "superai-notif-channel-sla"


def _normalize_channels(chain: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(chain, list) or not chain:
        raise ValueError("chain must be a non-empty list of channels.")
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, entry in enumerate(chain):
        if not isinstance(entry, dict):
            raise ValueError(f"Channel entry {idx} must be an object.")
        name = str(entry.get("name", f"channel-{idx + 1}")).strip()
        if not name:
            raise ValueError(f"Channel entry {idx} missing name.")
        if name in seen:
            raise ValueError(f"Duplicate channel in chain: {name}")
        seen.add(name)
        rate = float(entry.get("success_rate", 0.99))
        if not (0.0 <= rate <= 1.0):
            raise ValueError(f"Channel '{name}' success_rate must be in [0.0, 1.0].")
        p95_sec = float(entry.get("p95_seconds", 5.0))
        timeout_sec = float(entry.get("timeout_seconds", p95_sec))
        cost_usd = float(entry.get("cost_usd", 0.0))
        if p95_sec < 0 or timeout_sec < 0 or cost_usd < 0:
            raise ValueError(f"Channel '{name}' latency and cost must be non-negative.")
        result.append(
            {
                "name": name,
                "success_rate": rate,
                "p95_seconds": p95_sec,
                "timeout_seconds": timeout_sec,
                "cost_usd": cost_usd,
                "fallback_to": str(entry.get("fallback_to", "")).strip(),
            }
        )
    return result


def evaluate_fallback_chain(
    chain: list[dict[str, Any]],
    target_sla: float = 0.999,
) -> dict[str, Any]:
    """Compute composite reliability, latency, and expected cost of a fallback chain."""
    if not (0.0 < target_sla <= 1.0):
        raise ValueError("target_sla must be in (0.0, 1.0].")
    channels = _normalize_channels(chain)

    fail_prob = 1.0
    expected_latency = 0.0
    expected_cost = 0.0
    worst_case_latency = 0.0
    cumulative_wait = 0.0
    steps: list[dict[str, Any]] = []

    for idx, ch in enumerate(channels):
        reach_prob = fail_prob
        success_here = reach_prob * ch["success_rate"]
        expected_cost += reach_prob * ch["cost_usd"]
        expected_latency += success_here * (cumulative_wait + ch["p95_seconds"])
        if idx < len(channels) - 1:
            cumulative_wait += ch["timeout_seconds"]
            worst_case_latency += ch["timeout_seconds"]
        else:
            worst_case_latency += ch["p95_seconds"]
        fail_prob *= (1.0 - ch["success_rate"])
        steps.append(
            {
                "step": idx + 1,
                "channel": ch["name"],
                "reach_probability": round(reach_prob, 6),
                "cumulative_delivery_rate": round(1.0 - fail_prob, 6),
                "p95_seconds": ch["p95_seconds"],
                "cost_usd": ch["cost_usd"],
            }
        )

    expected_latency += fail_prob * worst_case_latency
    composite_rate = round(1.0 - fail_prob, 6)
    return {
        "channel_count": len(channels),
        "target_sla": target_sla,
        "composite_delivery_rate": composite_rate,
        "composite_delivery_pct": round(composite_rate * 100.0, 4),
        "residual_drop_pct": round(fail_prob * 100.0, 4),
        "sla_met": composite_rate >= target_sla,
        "expected_latency_seconds": round(expected_latency, 3),
        "worst_case_latency_seconds": round(worst_case_latency, 3),
        "expected_cost_usd": round(expected_cost, 6),
        "steps": steps,
    }


def detect_failover_loops(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect circular fallback references and unknown target channels in a routing map."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list.")
    graph: dict[str, str] = {}
    for idx, entry in enumerate(routes):
        name = str(entry.get("name", f"ch-{idx + 1}")).strip()
        if not name:
            raise ValueError(f"Route entry {idx} missing name.")
        if name in graph:
            raise ValueError(f"Duplicate channel definition: {name}")
        graph[name] = str(entry.get("fallback_to", "")).strip()

    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    dangling: list[dict[str, str]] = []

    for start in sorted(graph):
        path: list[str] = []
        visited_in_path: dict[str, int] = {}
        cur = start
        while cur:
            if cur in visited_in_path:
                cycle = path[visited_in_path[cur]:] + [cur]
                canon = tuple(cycle)
                if canon not in seen_cycles:
                    seen_cycles.add(canon)
                    cycles.append(cycle)
                break
            if cur not in graph:
                dangling.append({"from_channel": path[-1], "missing_channel": cur})
                break
            visited_in_path[cur] = len(path)
            path.append(cur)
            cur = graph[cur]

    return {
        "channel_count": len(graph),
        "has_loops": len(cycles) > 0,
        "cycles": cycles,
        "dangling_targets": dangling,
    }


def recommend_channel_order(
    channels: list[dict[str, Any]],
    target_sla: float = 0.999,
    max_worst_latency_seconds: float | None = None,
) -> dict[str, Any]:
    """Evaluate channel permutations to minimize expected cost and latency while meeting SLA."""
    normalized = _normalize_channels(channels)
    if len(normalized) > 6:
        raise ValueError("recommend_channel_order supports at most 6 channels for exact search.")

    ranked: list[dict[str, Any]] = []
    for perm in itertools.permutations(normalized):
        metrics = evaluate_fallback_chain(list(perm), target_sla=target_sla)
        within_latency = (
            max_worst_latency_seconds is None
            or metrics["worst_case_latency_seconds"] <= max_worst_latency_seconds
        )
        ranked.append(
            {
                "order": [c["name"] for c in perm],
                "composite_delivery_rate": metrics["composite_delivery_rate"],
                "expected_latency_seconds": metrics["expected_latency_seconds"],
                "worst_case_latency_seconds": metrics["worst_case_latency_seconds"],
                "expected_cost_usd": metrics["expected_cost_usd"],
                "sla_met": metrics["sla_met"],
                "within_latency_budget": within_latency,
            }
        )

    ranked.sort(
        key=lambda r: (
            0 if r["sla_met"] else 1,
            0 if r["within_latency_budget"] else 1,
            r["expected_cost_usd"],
            r["expected_latency_seconds"],
            r["order"],
        )
    )
    return {
        "permutations_evaluated": len(ranked),
        "recommended": ranked[0],
        "top_options": ranked[:5],
    }


def render_fallback_map_md(
    chain: list[dict[str, Any]],
    title: str = "Notification Fallback SLA Map",
    target_sla: float = 0.999,
) -> dict[str, Any]:
    """Render a Markdown table and arrow chain summary for a notification fallback plan."""
    metrics = evaluate_fallback_chain(chain, target_sla=target_sla)
    arrow = " -> ".join(s["channel"] for s in metrics["steps"])
    status = "PASS" if metrics["sla_met"] else "FAIL"
    lines = [
        f"# {title}",
        "",
        f"- **Chain**: `{arrow}`",
        f"- **Composite Delivery**: {metrics['composite_delivery_pct']:.4f}% (target {target_sla * 100:.3f}% — **{status}**)",
        f"- **Expected Latency**: {metrics['expected_latency_seconds']}s | **Worst Case**: {metrics['worst_case_latency_seconds']}s",
        f"- **Expected Cost / Alert**: ${metrics['expected_cost_usd']:.6f}",
        "",
        "| Step | Channel | Reach Prob | Cumulative SLA | p95 Latency (s) | Cost ($) |",
        "| ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    for s in metrics["steps"]:
        lines.append(
            f"| {s['step']} | {s['channel']} | {s['reach_probability']:.4f} | {s['cumulative_delivery_rate'] * 100:.3f}% | {s['p95_seconds']} | {s['cost_usd']:.4f} |"
        )
    return {
        "title": title,
        "sla_met": metrics["sla_met"],
        "composite_delivery_pct": metrics["composite_delivery_pct"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_fallback_chain",
        "description": "Compute composite delivery reliability, expected/worst latency, and cost of a fallback chain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {"type": "array", "items": {"type": "object"}},
                "target_sla": {"type": "number", "default": 0.999},
            },
            "required": ["chain"],
        },
    },
    {
        "name": "detect_failover_loops",
        "description": "Check channel fallback routing definitions for circular loops and dangling targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "recommend_channel_order",
        "description": "Find the lowest-cost, lowest-latency ordering of notification channels meeting SLA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channels": {"type": "array", "items": {"type": "object"}},
                "target_sla": {"type": "number", "default": 0.999},
                "max_worst_latency_seconds": {"type": "number"},
            },
            "required": ["channels"],
        },
    },
    {
        "name": "render_fallback_map_md",
        "description": "Render a Markdown fallback chain diagram and SLA metrics table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Notification Fallback SLA Map"},
                "target_sla": {"type": "number", "default": 0.999},
            },
            "required": ["chain"],
        },
    },
]

TOOL_HANDLERS = {
    "evaluate_fallback_chain": evaluate_fallback_chain,
    "detect_failover_loops": detect_failover_loops,
    "recommend_channel_order": recommend_channel_order,
    "render_fallback_map_md": render_fallback_map_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Channel Delivery SLA & Fallback Map CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
