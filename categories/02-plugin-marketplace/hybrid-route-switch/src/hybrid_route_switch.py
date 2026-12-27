"""Dynamic cloud_mcp vs local_bridge routing engine with privacy rules, latency thresholds, and circuit breaker."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-hybrid-route-switch"
_PRIVACY_RANK = {"public": 0, "internal": 1, "confidential": 2, "secret": 3}

_DEFAULT_POLICY: dict[str, Any] = {
    "max_cloud_privacy": "internal",
    "max_cloud_latency_ms": 400,
    "max_cloud_payload_kb": 512,
    "latency_margin_ms": 50,
    "prefer_cloud_for_public": True,
    "default_timeout_ms": 5000,
    "recovery_timeout_s": 30,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "decide_route",
        "description": "Select cloud_mcp, local_bridge, or blocked based on privacy, latency, offline, and circuit state.",
        "inputSchema": {
            "type": "object",
            "required": ["plugin_id"],
            "properties": {
                "plugin_id": {"type": "string"},
                "execution_mode": {"type": "string", "enum": ["hybrid", "cloud_mcp", "local_bridge"], "default": "hybrid"},
                "privacy_level": {"type": "string", "enum": ["public", "internal", "confidential", "secret"], "default": "internal"},
                "contains_pii": {"type": "boolean", "default": False},
                "offline": {"type": "boolean", "default": False},
                "estimated_payload_kb": {"type": "number", "default": 1.0},
                "cloud_latency_ms": {"type": "number"},
                "local_latency_ms": {"type": "number"},
                "now_ts": {"type": "number", "default": 0},
                "circuit": {"type": "object"},
                "policy": {"type": "object"},
            },
        },
    },
    {
        "name": "record_outcome",
        "description": "Update a circuit-breaker state object after a call outcome.",
        "inputSchema": {
            "type": "object",
            "required": ["outcome"],
            "properties": {
                "circuit": {"type": "object"},
                "outcome": {"type": "string", "enum": ["success", "failure"]},
                "now_ts": {"type": "number", "default": 0},
                "failure_threshold": {"type": "integer", "minimum": 1, "default": 3},
                "recovery_timeout_s": {"type": "number", "minimum": 0, "default": 30},
                "half_open_successes": {"type": "integer", "minimum": 1, "default": 2},
                "error": {"type": "string"},
            },
        },
    },
    {
        "name": "simulate_routes",
        "description": "Evaluate a batch of request scenarios against shared policy and circuit states.",
        "inputSchema": {
            "type": "object",
            "required": ["requests"],
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "circuits": {"type": "object"},
                "now_ts": {"type": "number", "default": 0},
            },
        },
    },
]


def _effective_circuit_state(circuit: dict[str, Any] | None, now_ts: float, recovery_timeout_s: float) -> str:
    if not circuit:
        return "closed"
    state = str(circuit.get("state") or "closed").lower()
    if state == "open":
        opened_at = float(circuit.get("opened_at") or 0.0)
        if now_ts - opened_at >= recovery_timeout_s:
            return "half_open"
    return state if state in {"closed", "open", "half_open"} else "closed"


def decide_route(
    plugin_id: str,
    execution_mode: str = "hybrid",
    privacy_level: str = "internal",
    contains_pii: bool = False,
    offline: bool = False,
    estimated_payload_kb: float = 1.0,
    cloud_latency_ms: float | None = None,
    local_latency_ms: float | None = None,
    now_ts: float = 0.0,
    circuit: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if execution_mode not in {"hybrid", "cloud_mcp", "local_bridge"}:
        raise ValueError("execution_mode must be hybrid, cloud_mcp, or local_bridge")
    if privacy_level not in _PRIVACY_RANK:
        raise ValueError("privacy_level must be public, internal, confidential, or secret")

    cfg = {**_DEFAULT_POLICY, **(policy or {})}
    max_cloud_rank = _PRIVACY_RANK.get(str(cfg["max_cloud_privacy"]), 1)
    req_rank = _PRIVACY_RANK[privacy_level]
    reasons: list[str] = []

    cloud_allowed = execution_mode in {"hybrid", "cloud_mcp"}
    local_allowed = execution_mode in {"hybrid", "local_bridge"}
    circuit_state = _effective_circuit_state(circuit, float(now_ts), float(cfg["recovery_timeout_s"]))

    if req_rank > max_cloud_rank:
        cloud_allowed = False
        reasons.append(f"privacy_block:{privacy_level}>{cfg['max_cloud_privacy']}")
    if contains_pii:
        cloud_allowed = False
        reasons.append("pii_detected_local_only")
    if offline:
        cloud_allowed = False
        reasons.append("offline_mode")
    if float(estimated_payload_kb) > float(cfg["max_cloud_payload_kb"]):
        cloud_allowed = False
        reasons.append("payload_exceeds_cloud_limit")
    if circuit_state == "open":
        cloud_allowed = False
        reasons.append("cloud_circuit_open")
    elif circuit_state == "half_open":
        reasons.append("cloud_circuit_half_open_probe")

    if execution_mode == "local_bridge":
        reasons.append("mode_local_bridge")
    elif execution_mode == "cloud_mcp" and not cloud_allowed:
        reasons.append("cloud_only_unavailable")

    route: str
    fallback: str | None = None
    if cloud_allowed and not local_allowed:
        route = "cloud_mcp"
    elif local_allowed and not cloud_allowed:
        route = "local_bridge"
    elif not cloud_allowed and not local_allowed:
        route = "blocked"
    else:
        # Both routes are eligible: compare latency and policy preference.
        max_lat = float(cfg["max_cloud_latency_ms"])
        margin = float(cfg["latency_margin_ms"])
        if cloud_latency_ms is not None and float(cloud_latency_ms) > max_lat:
            route = "local_bridge"
            fallback = "cloud_mcp"
            reasons.append("cloud_latency_above_threshold")
        elif (
            cloud_latency_ms is not None
            and local_latency_ms is not None
            and float(local_latency_ms) + margin < float(cloud_latency_ms)
        ):
            route = "local_bridge"
            fallback = "cloud_mcp"
            reasons.append("local_faster_by_margin")
        elif circuit_state == "half_open":
            route = "cloud_mcp"
            fallback = "local_bridge"
        elif cfg.get("prefer_cloud_for_public", True) and req_rank == 0:
            route = "cloud_mcp"
            fallback = "local_bridge"
            reasons.append("prefer_cloud_public")
        elif cloud_latency_ms is not None and local_latency_ms is not None:
            if float(cloud_latency_ms) <= float(local_latency_ms):
                route = "cloud_mcp"
                fallback = "local_bridge"
                reasons.append("cloud_lower_latency")
            else:
                route = "local_bridge"
                fallback = "cloud_mcp"
                reasons.append("local_lower_latency")
        else:
            route = "cloud_mcp"
            fallback = "local_bridge"
            reasons.append("default_cloud")

    timeout_ms = int(cfg["default_timeout_ms"])
    if circuit_state == "half_open" and route == "cloud_mcp":
        timeout_ms = min(timeout_ms, 2000)

    return {
        "plugin_id": plugin_id,
        "route": route,
        "fallback": fallback,
        "circuit_state": circuit_state,
        "timeout_ms": timeout_ms,
        "reasons": reasons,
    }


def record_outcome(
    outcome: str,
    circuit: dict[str, Any] | None = None,
    now_ts: float = 0.0,
    failure_threshold: int = 3,
    recovery_timeout_s: float = 30.0,
    half_open_successes: int = 2,
    error: str | None = None,
) -> dict[str, Any]:
    if outcome not in {"success", "failure"}:
        raise ValueError("outcome must be success or failure")
    if failure_threshold < 1 or half_open_successes < 1:
        raise ValueError("thresholds must be >= 1")

    cur = dict(circuit or {})
    prev_state = _effective_circuit_state(cur, float(now_ts), float(recovery_timeout_s))
    failures = int(cur.get("failure_count") or 0)
    successes = int(cur.get("success_count") or 0)
    opened_at = cur.get("opened_at")
    last_error = cur.get("last_error")

    if outcome == "failure":
        failures += 1
        successes = 0
        last_error = error or "call_failed"
        if prev_state == "half_open" or failures >= failure_threshold:
            new_state = "open"
            opened_at = float(now_ts)
        else:
            new_state = "closed"
    else:
        last_error = None
        if prev_state == "half_open":
            successes += 1
            if successes >= half_open_successes:
                new_state = "closed"
                failures = 0
                successes = 0
                opened_at = None
            else:
                new_state = "half_open"
        else:
            new_state = "closed"
            failures = 0
            successes += 1
            opened_at = None

    return {
        "previous_state": prev_state,
        "state": new_state,
        "failure_count": failures,
        "success_count": successes,
        "opened_at": opened_at,
        "last_error": last_error,
        "transitioned": new_state != prev_state,
    }


def simulate_routes(
    requests: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    circuits: dict[str, dict[str, Any]] | None = None,
    now_ts: float = 0.0,
) -> dict[str, Any]:
    if not isinstance(requests, list):
        raise ValueError("requests must be a list")
    circuit_map = circuits or {}
    counts: Counter[str] = Counter()
    decisions: list[dict[str, Any]] = []
    for req in requests:
        if not isinstance(req, dict) or not req.get("plugin_id"):
            raise ValueError("Each request must include plugin_id")
        pid = str(req["plugin_id"])
        decision = decide_route(
            plugin_id=pid,
            execution_mode=req.get("execution_mode", "hybrid"),
            privacy_level=req.get("privacy_level", "internal"),
            contains_pii=bool(req.get("contains_pii", False)),
            offline=bool(req.get("offline", False)),
            estimated_payload_kb=float(req.get("estimated_payload_kb", 1.0)),
            cloud_latency_ms=req.get("cloud_latency_ms"),
            local_latency_ms=req.get("local_latency_ms"),
            now_ts=float(req.get("now_ts", now_ts)),
            circuit=req.get("circuit") or circuit_map.get(pid),
            policy=req.get("policy") or policy,
        )
        counts[decision["route"]] += 1
        decisions.append(decision)
    return {
        "total": len(decisions),
        "summary": {
            "cloud_mcp": counts["cloud_mcp"],
            "local_bridge": counts["local_bridge"],
            "blocked": counts["blocked"],
        },
        "decisions": decisions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "decide_route":
            return {"ok": True, "result": decide_route(**args)}
        if tool_name == "record_outcome":
            return {"ok": True, "result": record_outcome(**args)}
        if tool_name == "simulate_routes":
            return {"ok": True, "result": simulate_routes(**args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Hybrid cloud_mcp/local_bridge route switch")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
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
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
