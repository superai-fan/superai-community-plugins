"""Pure-stdlib high-volume notification fanout capacity estimator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-notify-fanout-est"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_fanout_capacity",
        "description": "Estimate total notification attempts, queue drain time, bottleneck, and SLA compliance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "workers": {"type": "integer", "minimum": 1},
                "msgs_per_worker_sec": {"type": "number"},
                "provider_rate_limit_sec": {"type": "number"},
                "retry_rate": {"type": "number"},
                "sla_seconds": {"type": "number"},
            },
            "required": ["tiers"],
        },
    },
    {
        "name": "plan_batch_chunks",
        "description": "Split subscriber tiers into priority-ordered chunks honoring count and byte limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "chunk_size": {"type": "integer", "minimum": 1},
                "avg_payload_bytes": {"type": "integer", "minimum": 1},
                "max_chunk_bytes": {"type": "integer", "minimum": 100},
            },
            "required": ["tiers"],
        },
    },
    {
        "name": "model_retry_overhead",
        "description": "Compute expected retry traffic and amplification factor across geometric retry rounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "initial_volume": {"type": "integer", "minimum": 1},
                "failure_rate": {"type": "number"},
                "max_retries": {"type": "integer", "minimum": 0, "maximum": 10},
            },
            "required": ["initial_volume", "failure_rate"],
        },
    },
    {
        "name": "compare_worker_configs",
        "description": "Compare candidate worker counts and rate limits against a target SLA window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "configs": {"type": "array", "items": {"type": "object"}},
                "sla_seconds": {"type": "number"},
                "retry_rate": {"type": "number"},
            },
            "required": ["tiers", "configs"],
        },
    },
    {
        "name": "render_fanout_markdown",
        "description": "Export a concise Markdown fanout capacity and batching plan report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "workers": {"type": "integer", "minimum": 1},
                "sla_seconds": {"type": "number"},
                "title": {"type": "string"},
            },
            "required": ["tiers"],
        },
    },
]


def _normalize_tiers(tiers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(tiers, list) or not tiers:
        raise ValueError("tiers must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, t in enumerate(tiers):
        if not isinstance(t, dict):
            raise ValueError(f"tiers[{idx}] must be an object")
        name = str(t.get("name", f"tier-{idx + 1}")).strip()
        subs = int(t.get("subscribers", 0))
        if subs < 0:
            raise ValueError(f"tiers[{idx}] subscribers cannot be negative")
        prio = int(t.get("priority", idx + 1))
        out.append({"name": name, "subscribers": subs, "priority": prio})
    return sorted(out, key=lambda x: (x["priority"], x["name"]))


def model_retry_overhead(
    initial_volume: int,
    failure_rate: float,
    max_retries: int = 3,
) -> dict[str, Any]:
    """Model expected extra deliveries across geometric retry rounds."""
    vol = int(initial_volume)
    fr = float(failure_rate)
    if vol <= 0:
        raise ValueError("initial_volume must be positive")
    if not (0.0 <= fr <= 1.0):
        raise ValueError("failure_rate must be between 0 and 1")
    rounds: list[dict[str, Any]] = []
    cur = float(vol)
    total_attempts = float(vol)
    for r in range(1, int(max_retries) + 1):
        nxt = cur * fr
        total_attempts += nxt
        rounds.append({"retry_round": r, "expected_attempts": round(nxt, 1)})
        cur = nxt
    amp = round(total_attempts / vol, 4)
    return {
        "initial_volume": vol,
        "failure_rate": fr,
        "extra_retry_attempts": round(total_attempts - vol, 1),
        "total_attempts": math.ceil(total_attempts),
        "amplification_factor": amp,
        "rounds": rounds,
    }


def estimate_fanout_capacity(
    tiers: list[dict[str, Any]],
    workers: int = 8,
    msgs_per_worker_sec: float = 50.0,
    provider_rate_limit_sec: float | None = None,
    retry_rate: float = 0.05,
    sla_seconds: float = 300.0,
) -> dict[str, Any]:
    """Estimate total fanout attempts, drain time, bottleneck, and required workers."""
    norm = _normalize_tiers(tiers)
    if workers <= 0 or msgs_per_worker_sec <= 0 or sla_seconds <= 0:
        raise ValueError("workers, msgs_per_worker_sec, and sla_seconds must be positive")
    base_total = sum(t["subscribers"] for t in norm)
    retries = model_retry_overhead(max(1, base_total), retry_rate, max_retries=3) if base_total > 0 else {"total_attempts": 0, "amplification_factor": 1.0}
    total_attempts = retries["total_attempts"]

    worker_cap_sec = float(workers) * float(msgs_per_worker_sec)
    if provider_rate_limit_sec is not None:
        if provider_rate_limit_sec <= 0:
            raise ValueError("provider_rate_limit_sec must be positive")
        eff_rate = min(worker_cap_sec, float(provider_rate_limit_sec))
        bottleneck = "provider_rate_limit" if provider_rate_limit_sec < worker_cap_sec else "worker_pool"
    else:
        eff_rate = worker_cap_sec
        bottleneck = "worker_pool"

    drain_sec = round(total_attempts / eff_rate, 2) if total_attempts > 0 else 0.0
    needed_rate = total_attempts / float(sla_seconds)
    min_workers = max(1, math.ceil(needed_rate / float(msgs_per_worker_sec))) if total_attempts > 0 else 0

    return {
        "base_subscribers": base_total,
        "total_attempts": total_attempts,
        "amplification_factor": retries["amplification_factor"],
        "effective_rate_per_sec": round(eff_rate, 2),
        "drain_seconds": drain_sec,
        "sla_seconds": float(sla_seconds),
        "meets_sla": drain_sec <= float(sla_seconds),
        "bottleneck": bottleneck,
        "min_workers_for_sla": min_workers,
    }


def plan_batch_chunks(
    tiers: list[dict[str, Any]],
    chunk_size: int = 500,
    avg_payload_bytes: int = 512,
    max_chunk_bytes: int = 524288,
) -> dict[str, Any]:
    """Split subscriber tiers into priority-ordered chunks honoring size and byte caps."""
    norm = _normalize_tiers(tiers)
    if chunk_size <= 0 or avg_payload_bytes <= 0 or max_chunk_bytes < avg_payload_bytes:
        raise ValueError("Invalid chunk sizing parameters")
    by_bytes = max(1, int(max_chunk_bytes) // int(avg_payload_bytes))
    effective_chunk = min(int(chunk_size), by_bytes)

    chunks: list[dict[str, Any]] = []
    cid = 1
    for t in norm:
        rem = t["subscribers"]
        while rem > 0:
            size = min(rem, effective_chunk)
            chunks.append({
                "chunk_id": f"C{cid:04d}",
                "tier": t["name"],
                "priority": t["priority"],
                "count": size,
                "est_bytes": size * int(avg_payload_bytes),
            })
            rem -= size
            cid += 1

    return {
        "effective_chunk_size": effective_chunk,
        "chunk_count": len(chunks),
        "total_subscribers": sum(c["count"] for c in chunks),
        "chunks": chunks[:50],
    }


def compare_worker_configs(
    tiers: list[dict[str, Any]],
    configs: list[dict[str, Any]],
    sla_seconds: float = 300.0,
    retry_rate: float = 0.05,
) -> dict[str, Any]:
    """Compare candidate worker/rate-limit configurations against a target SLA."""
    if not isinstance(configs, list) or not configs:
        raise ValueError("configs must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for idx, cfg in enumerate(configs):
        label = str(cfg.get("label", f"cfg-{idx + 1}"))
        est = estimate_fanout_capacity(
            tiers,
            workers=int(cfg.get("workers", 4)),
            msgs_per_worker_sec=float(cfg.get("msgs_per_worker_sec", 50.0)),
            provider_rate_limit_sec=cfg.get("provider_rate_limit_sec"),
            retry_rate=retry_rate,
            sla_seconds=sla_seconds,
        )
        rows.append({
            "label": label,
            "workers": int(cfg.get("workers", 4)),
            "drain_seconds": est["drain_seconds"],
            "effective_rate_per_sec": est["effective_rate_per_sec"],
            "meets_sla": est["meets_sla"],
            "bottleneck": est["bottleneck"],
        })
    rows.sort(key=lambda r: (r["drain_seconds"], r["workers"], r["label"]))
    return {"sla_seconds": float(sla_seconds), "comparison": rows}


def render_fanout_markdown(
    tiers: list[dict[str, Any]],
    workers: int = 8,
    sla_seconds: float = 300.0,
    title: str = "Notification Fanout Capacity",
) -> dict[str, Any]:
    """Render a concise Markdown capacity estimate and tier breakdown."""
    est = estimate_fanout_capacity(tiers, workers=workers, sla_seconds=sla_seconds)
    chunks = plan_batch_chunks(tiers)
    lines = [
        f"# {title}",
        "",
        f"- Subscribers: {est['base_subscribers']} | Total Attempts: {est['total_attempts']} | Chunks: {chunks['chunk_count']}",
        f"- Drain Time: {est['drain_seconds']}s / {est['sla_seconds']}s SLA | Meets SLA: {est['meets_sla']} | Min Workers: {est['min_workers_for_sla']}",
        "",
        "| Tier | Priority | Subscribers |",
        "| --- | ---: | ---: |",
    ]
    for t in _normalize_tiers(tiers):
        lines.append(f"| `{t['name']}` | {t['priority']} | {t['subscribers']} |")
    return {"format": "markdown", "content": "\n".join(lines), "drain_seconds": est["drain_seconds"]}


_HANDLERS = {
    "estimate_fanout_capacity": estimate_fanout_capacity,
    "plan_batch_chunks": plan_batch_chunks,
    "model_retry_overhead": model_retry_overhead,
    "compare_worker_configs": compare_worker_configs,
    "render_fanout_markdown": render_fanout_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="High-volume notification fanout capacity estimator")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
