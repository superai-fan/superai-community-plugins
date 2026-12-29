"""Pure-stdlib team chat-channel notification digest and noise-budget optimizer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-slack-digest-opt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_channel_noise",
        "description": "Profile notification volume by source, severity, quiet-hour arrivals, and bot share.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "quiet_start": {"type": "integer"},
                "quiet_end": {"type": "integer"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "optimize_digest_batching",
        "description": "Assign delivery modes per source to fit inside a daily interruption budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "daily_ping_budget": {"type": "integer", "minimum": 1},
            },
            "required": ["events"],
        },
    },
    {
        "name": "estimate_rollup_savings",
        "description": "Quantify ping reduction from collapsing repeated group_key events into threads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "score_alert_fatigue",
        "description": "Compute a 0-100 channel alert fatigue score and risk tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "daily_ping_budget": {"type": "integer", "minimum": 1},
                "quiet_start": {"type": "integer"},
                "quiet_end": {"type": "integer"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "render_noise_markdown",
        "description": "Export a concise Markdown channel noise-budget and digest optimization report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "daily_ping_budget": {"type": "integer", "minimum": 1},
                "title": {"type": "string"},
            },
            "required": ["events"],
        },
    },
]


def _is_quiet(hour_local: int, quiet_start: int, quiet_end: int) -> bool:
    h, qs, qe = hour_local % 24, quiet_start % 24, quiet_end % 24
    if qs == qe:
        return False
    return (qs <= h < qe) if qs < qe else (h >= qs or h < qe)


def _normalize_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object")
        out.append({
            "source": str(ev.get("source", "unknown")).strip().lower() or "unknown",
            "severity": str(ev.get("severity", "info")).strip().lower() or "info",
            "hour_local": int(ev.get("hour_local", 12)) % 24,
            "group_key": str(ev.get("group_key", f"g-{idx}")).strip() or f"g-{idx}",
            "is_bot": bool(ev.get("is_bot", True)),
        })
    return out


def analyze_channel_noise(
    events: list[dict[str, Any]],
    quiet_start: int = 22,
    quiet_end: int = 8,
) -> dict[str, Any]:
    """Profile notification volume by source, severity, bot share, and quiet hours."""
    norm = _normalize_events(events)
    by_source: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    quiet_pings = 0
    bot_pings = 0
    low_signal = 0

    for ev in norm:
        by_source[ev["source"]] = by_source.get(ev["source"], 0) + 1
        by_severity[ev["severity"]] = by_severity.get(ev["severity"], 0) + 1
        if _is_quiet(ev["hour_local"], quiet_start, quiet_end):
            quiet_pings += 1
        if ev["is_bot"]:
            bot_pings += 1
        if ev["severity"] in {"info", "debug", "low"}:
            low_signal += 1

    ranked_sources = sorted(by_source.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "total_events": len(norm),
        "bot_share_pct": round((bot_pings / len(norm)) * 100.0, 2),
        "low_signal_pct": round((low_signal / len(norm)) * 100.0, 2),
        "quiet_hour_pings": quiet_pings,
        "by_severity": dict(sorted(by_severity.items())),
        "top_sources": [{"source": k, "count": v} for k, v in ranked_sources],
    }


def estimate_rollup_savings(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute interruption savings from collapsing duplicate group_key items into threads."""
    norm = _normalize_events(events)
    groups: dict[str, int] = {}
    for ev in norm:
        key = f"{ev['source']}::{ev['group_key']}"
        groups[key] = groups.get(key, 0) + 1
    thread_count = len(groups)
    saved = len(norm) - thread_count
    savings_pct = round((saved / len(norm)) * 100.0, 2)
    return {
        "raw_notifications": len(norm),
        "threaded_notifications": thread_count,
        "pings_saved": saved,
        "savings_pct": savings_pct,
        "largest_group": max(groups.values()),
    }


def optimize_digest_batching(
    events: list[dict[str, Any]],
    daily_ping_budget: int = 12,
) -> dict[str, Any]:
    """Assign delivery policies per source to fit within a daily interruption budget."""
    budget = int(daily_ping_budget)
    if budget <= 0:
        raise ValueError("daily_ping_budget must be positive")
    norm = _normalize_events(events)
    source_stats: dict[str, dict[str, Any]] = {}
    for ev in norm:
        st = source_stats.setdefault(ev["source"], {"count": 0, "critical": 0, "groups": set()})
        st["count"] += 1
        st["groups"].add(ev["group_key"])
        if ev["severity"] in {"critical", "sev1", "page"}:
            st["critical"] += 1

    policies: list[dict[str, Any]] = []
    projected_pings = 0
    for src in sorted(source_stats):
        st = source_stats[src]
        if st["critical"] > 0:
            mode = "realtime"
            est_pings = st["count"]
        elif st["count"] >= 8:
            mode = "daily_digest"
            est_pings = 1
        elif len(st["groups"]) < st["count"]:
            mode = "thread_rollup"
            est_pings = len(st["groups"])
        elif st["count"] >= 4:
            mode = "hourly_digest"
            est_pings = 2
        else:
            mode = "realtime"
            est_pings = st["count"]
        projected_pings += est_pings
        policies.append({
            "source": src,
            "raw_count": st["count"],
            "recommended_mode": mode,
            "estimated_pings": est_pings,
            "pings_saved": st["count"] - est_pings,
        })

    # If still over budget, promote non-critical realtime/thread sources to daily_digest
    if projected_pings > budget:
        for pol in sorted(policies, key=lambda p: (-p["estimated_pings"], p["source"])):
            if projected_pings <= budget:
                break
            if pol["recommended_mode"] != "daily_digest" and source_stats[pol["source"]]["critical"] == 0:
                projected_pings -= (pol["estimated_pings"] - 1)
                pol["recommended_mode"] = "daily_digest"
                pol["estimated_pings"] = 1
                pol["pings_saved"] = pol["raw_count"] - 1

    return {
        "daily_ping_budget": budget,
        "raw_pings": len(norm),
        "projected_pings": projected_pings,
        "reduction_pct": round(((len(norm) - projected_pings) / len(norm)) * 100.0, 2),
        "within_budget": projected_pings <= budget,
        "policies": policies,
    }


def score_alert_fatigue(
    events: list[dict[str, Any]],
    daily_ping_budget: int = 12,
    quiet_start: int = 22,
    quiet_end: int = 8,
) -> dict[str, Any]:
    """Compute a 0-100 channel alert fatigue score and risk tier."""
    noise = analyze_channel_noise(events, quiet_start=quiet_start, quiet_end=quiet_end)
    vol_pts = min(40.0, (noise["total_events"] / max(1, daily_ping_budget)) * 25.0)
    quiet_pts = min(30.0, (noise["quiet_hour_pings"] / max(1, noise["total_events"])) * 40.0)
    low_pts = (noise["low_signal_pct"] / 100.0) * 30.0
    score = round(min(100.0, vol_pts + quiet_pts + low_pts), 1)
    tier = "high" if score >= 70.0 else ("medium" if score >= 40.0 else "low")
    return {
        "fatigue_score": score,
        "risk_tier": tier,
        "total_events": noise["total_events"],
        "quiet_hour_pings": noise["quiet_hour_pings"],
        "low_signal_pct": noise["low_signal_pct"],
    }


def render_noise_markdown(
    events: list[dict[str, Any]],
    daily_ping_budget: int = 12,
    title: str = "Channel Noise Optimization",
) -> dict[str, Any]:
    """Export a concise Markdown channel noise-budget and digest optimization report."""
    opt = optimize_digest_batching(events, daily_ping_budget=daily_ping_budget)
    fat = score_alert_fatigue(events, daily_ping_budget=daily_ping_budget)
    lines = [
        f"# {title}",
        "",
        f"- Raw: {opt['raw_pings']} | Projected: {opt['projected_pings']} ({opt['reduction_pct']}% reduction) | Fatigue: {fat['fatigue_score']} ({fat['risk_tier']})",
        "",
        "| Source | Raw | Mode | Est Pings | Saved |",
        "| --- | ---: | --- | ---: | ---: |",
    ]
    for p in opt["policies"]:
        lines.append(
            f"| `{p['source']}` | {p['raw_count']} | `{p['recommended_mode']}` | {p['estimated_pings']} | {p['pings_saved']} |"
        )
    return {"format": "markdown", "content": "\n".join(lines), "reduction_pct": opt["reduction_pct"]}


_HANDLERS = {
    "analyze_channel_noise": analyze_channel_noise,
    "optimize_digest_batching": optimize_digest_batching,
    "estimate_rollup_savings": estimate_rollup_savings,
    "score_alert_fatigue": score_alert_fatigue,
    "render_noise_markdown": render_noise_markdown,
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
    parser = argparse.ArgumentParser(description="Team chat-channel digest and noise-budget optimizer")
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
