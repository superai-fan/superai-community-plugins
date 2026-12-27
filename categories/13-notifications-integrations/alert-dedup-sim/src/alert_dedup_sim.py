"""Alert Storm Aggregation & Cooldown Simulator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-alert-dedup-sim"


def _normalize_alerts(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(alerts, list) or not alerts:
        raise ValueError("alerts must be a non-empty list.")
    normalized: list[dict[str, Any]] = []
    for idx, entry in enumerate(alerts):
        if not isinstance(entry, dict):
            raise ValueError(f"Alert entry {idx} must be an object.")
        aid = str(entry.get("id", f"a-{idx + 1}")).strip()
        group = str(entry.get("group", "default")).strip() or "default"
        ts = float(entry.get("ts_seconds", idx * 10))
        sev = str(entry.get("severity", "warn")).strip().lower()
        normalized.append({"id": aid, "group": group, "ts_seconds": ts, "severity": sev})
    normalized.sort(key=lambda a: (a["ts_seconds"], a["group"], a["id"]))
    return normalized


def simulate_dedup_policy(
    alerts: list[dict[str, Any]],
    group_wait_seconds: float = 30.0,
    cooldown_seconds: float = 300.0,
    repeat_interval_seconds: float = 1800.0,
    policy_name: str = "default",
) -> dict[str, Any]:
    """Replay alerts through group-wait, cooldown suppression, and repeat-notify rules."""
    if group_wait_seconds < 0 or cooldown_seconds < 0 or repeat_interval_seconds <= 0:
        raise ValueError("Window/cooldown must be >= 0 and repeat_interval_seconds must be > 0.")
    stream = _normalize_alerts(alerts)

    by_group: dict[str, list[dict[str, Any]]] = {}
    for item in stream:
        by_group.setdefault(item["group"], []).append(item)

    emitted_pages: list[dict[str, Any]] = []
    suppressed_count = 0
    delays: list[float] = []

    for group, events in sorted(by_group.items()):
        last_notify_ts: float | None = None
        pending_start: float | None = None
        pending_events: list[dict[str, Any]] = []

        def _flush(emit_ts: float, reason: str) -> None:
            nonlocal last_notify_ts, pending_start, pending_events
            if not pending_events:
                return
            first_ts = pending_events[0]["ts_seconds"]
            delays.append(max(0.0, emit_ts - first_ts))
            emitted_pages.append(
                {
                    "group": group,
                    "emitted_at_seconds": round(emit_ts, 2),
                    "alert_count": len(pending_events),
                    "alert_ids": [e["id"] for e in pending_events],
                    "reason": reason,
                }
            )
            last_notify_ts = emit_ts
            pending_start = None
            pending_events = []

        for ev in events:
            ts = ev["ts_seconds"]
            if pending_start is not None and ts >= pending_start + group_wait_seconds:
                _flush(pending_start + group_wait_seconds, "group_wait_elapsed")

            if last_notify_ts is None:
                if pending_start is None:
                    pending_start = ts
                pending_events.append(ev)
                if group_wait_seconds == 0:
                    _flush(ts, "immediate")
            elif ts < last_notify_ts + cooldown_seconds:
                suppressed_count += 1
            elif ts >= last_notify_ts + repeat_interval_seconds:
                pending_start = ts
                pending_events = [ev]
                _flush(ts, "repeat_notify")
            else:
                if pending_start is None:
                    pending_start = ts
                pending_events.append(ev)
                if ts >= pending_start + group_wait_seconds:
                    _flush(pending_start + group_wait_seconds, "post_cooldown_batch")

        if pending_start is not None and pending_events:
            _flush(pending_start + group_wait_seconds, "final_flush")

    emitted_pages.sort(key=lambda p: (p["emitted_at_seconds"], p["group"]))
    total_alerts = len(stream)
    pages_sent = len(emitted_pages)
    reduction_pct = round(((total_alerts - pages_sent) / total_alerts) * 100.0, 2)
    avg_delay = round(sum(delays) / len(delays), 2) if delays else 0.0
    max_delay = round(max(delays), 2) if delays else 0.0
    return {
        "policy_name": policy_name,
        "input_alert_count": total_alerts,
        "pages_emitted": pages_sent,
        "suppressed_alerts": suppressed_count,
        "page_reduction_pct": reduction_pct,
        "avg_notify_delay_seconds": avg_delay,
        "max_notify_delay_seconds": max_delay,
        "pages": emitted_pages,
    }


def compare_dedup_policies(
    alerts: list[dict[str, Any]],
    policies: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare multiple deduplication and cooldown policies side by side."""
    presets = policies or [
        {"name": "no_dedup", "group_wait_seconds": 0, "cooldown_seconds": 0, "repeat_interval_seconds": 60},
        {"name": "balanced", "group_wait_seconds": 30, "cooldown_seconds": 300, "repeat_interval_seconds": 1800},
        {"name": "aggressive", "group_wait_seconds": 120, "cooldown_seconds": 900, "repeat_interval_seconds": 3600},
    ]
    rows: list[dict[str, Any]] = []
    for idx, p in enumerate(presets):
        name = str(p.get("name", f"policy-{idx + 1}")).strip()
        res = simulate_dedup_policy(
            alerts,
            group_wait_seconds=float(p.get("group_wait_seconds", 30)),
            cooldown_seconds=float(p.get("cooldown_seconds", 300)),
            repeat_interval_seconds=float(p.get("repeat_interval_seconds", 1800)),
            policy_name=name,
        )
        rows.append(
            {
                "policy_name": name,
                "pages_emitted": res["pages_emitted"],
                "suppressed_alerts": res["suppressed_alerts"],
                "page_reduction_pct": res["page_reduction_pct"],
                "avg_notify_delay_seconds": res["avg_notify_delay_seconds"],
            }
        )
    rows.sort(key=lambda r: (-r["page_reduction_pct"], r["avg_notify_delay_seconds"], r["policy_name"]))
    return {
        "policy_count": len(rows),
        "best_noise_reduction": rows[0],
        "comparison": rows,
    }


def detect_alert_storms(
    alerts: list[dict[str, Any]],
    window_seconds: float = 60.0,
    storm_threshold: int = 5,
) -> dict[str, Any]:
    """Detect sliding-window alert burst intervals meeting or exceeding storm_threshold."""
    if window_seconds <= 0 or storm_threshold < 2:
        raise ValueError("window_seconds must be > 0 and storm_threshold must be >= 2.")
    stream = _normalize_alerts(alerts)
    left = 0
    peak_count = 0
    peak_window: dict[str, Any] | None = None
    storms: list[dict[str, Any]] = []

    for right in range(len(stream)):
        while stream[right]["ts_seconds"] - stream[left]["ts_seconds"] > window_seconds:
            left += 1
        count = right - left + 1
        if count > peak_count:
            peak_count = count
            peak_window = {
                "start_seconds": stream[left]["ts_seconds"],
                "end_seconds": stream[right]["ts_seconds"],
                "alert_count": count,
            }
        if count >= storm_threshold:
            start_ts = stream[left]["ts_seconds"]
            end_ts = stream[right]["ts_seconds"]
            if storms and start_ts <= storms[-1]["end_seconds"]:
                storms[-1]["end_seconds"] = max(storms[-1]["end_seconds"], end_ts)
                storms[-1]["peak_in_window"] = max(storms[-1]["peak_in_window"], count)
            else:
                storms.append(
                    {
                        "start_seconds": start_ts,
                        "end_seconds": end_ts,
                        "peak_in_window": count,
                    }
                )

    return {
        "total_alerts": len(stream),
        "window_seconds": window_seconds,
        "storm_threshold": storm_threshold,
        "storm_count": len(storms),
        "peak_count": peak_count,
        "peak_window": peak_window,
        "storms": storms,
    }


def render_dedup_report_md(
    alerts: list[dict[str, Any]],
    policies: list[dict[str, Any]] | None = None,
    title: str = "Alert Storm Dedup Comparison",
) -> dict[str, Any]:
    """Render a Markdown report comparing storm suppression policies."""
    comp = compare_dedup_policies(alerts, policies=policies)
    storms = detect_alert_storms(alerts)
    lines = [
        f"# {title}",
        "",
        f"- **Total Alerts**: {storms['total_alerts']}",
        f"- **Detected Storms**: {storms['storm_count']} (peak {storms['peak_count']} alerts / {storms['window_seconds']}s)",
        f"- **Top Policy**: `{comp['best_noise_reduction']['policy_name']}` ({comp['best_noise_reduction']['page_reduction_pct']}% reduction)",
        "",
        "| Policy | Pages Emitted | Suppressed | Reduction | Avg Delay (s) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in comp["comparison"]:
        lines.append(
            f"| {row['policy_name']} | {row['pages_emitted']} | {row['suppressed_alerts']} | {row['page_reduction_pct']}% | {row['avg_notify_delay_seconds']} |"
        )
    return {
        "title": title,
        "best_policy": comp["best_noise_reduction"]["policy_name"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_dedup_policy",
        "description": "Replay alerts through group-wait, cooldown suppression, and repeat-notify rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "group_wait_seconds": {"type": "number", "default": 30.0},
                "cooldown_seconds": {"type": "number", "default": 300.0},
                "repeat_interval_seconds": {"type": "number", "default": 1800.0},
                "policy_name": {"type": "string", "default": "default"},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "compare_dedup_policies",
        "description": "Benchmark multiple alert aggregation and cooldown policies side by side.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "policies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "detect_alert_storms",
        "description": "Find sliding-window alert burst intervals exceeding a storm threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "window_seconds": {"type": "number", "default": 60.0},
                "storm_threshold": {"type": "integer", "default": 5},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "render_dedup_report_md",
        "description": "Render a Markdown table summarizing alert storm suppression results.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "policies": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Alert Storm Dedup Comparison"},
            },
            "required": ["alerts"],
        },
    },
]

TOOL_HANDLERS = {
    "simulate_dedup_policy": simulate_dedup_policy,
    "compare_dedup_policies": compare_dedup_policies,
    "detect_alert_storms": detect_alert_storms,
    "render_dedup_report_md": render_dedup_report_md,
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
    parser = argparse.ArgumentParser(description="Alert Storm Aggregation & Cooldown Sim CLI")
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
